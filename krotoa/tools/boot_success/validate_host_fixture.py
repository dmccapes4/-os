#!/usr/bin/env python3
"""Exercise the compiled C helper against a sparse regular-file handset fixture."""
import hashlib
import json
import pathlib
import shutil
import struct
import subprocess
import tempfile
import zlib
import sys

HERE = pathlib.Path(sys.argv[1]).resolve()
BIN = HERE/'mark-boot-successful-host'
BASE = HERE/'fixture-validation'
BASE.mkdir(exist_ok=False)
SIZE, S = 989855744, 4096
LBAS = [1, 2, 241659, 241663]
DISK = '82813d66-609a-40aa-8ada-1c340feb73a2'
PART = '4e175751-08ef-3b45-e032-b418170390e3'
prefix = (HERE/'primary.bin').read_bytes()
suffix = (HERE/'backup.bin').read_bytes()
results = []

def create(name):
    p = BASE/name
    with p.open('wb') as f:
        f.truncate(SIZE)
        f.write(prefix)
        f.seek(SIZE-len(suffix)); f.write(suffix)
    return p

def run(p, extra=(), ok=True):
    r = subprocess.run([str(BIN), '--fixture', str(p), *extra], capture_output=True, text=True)
    assert (r.returncode == 0) == ok, (r.args, r.returncode, r.stdout, r.stderr)
    return r

def sectors(p):
    with p.open('rb') as f:
        out=[]
        for l in LBAS:
            f.seek(l*S); out.append(f.read(S))
        return out

def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()

def mark(p, backup):
    return run(p, ['--mark-successful', '--confirm-disk-guid', DISK,
                  '--confirm-partuuid', PART, '--backup-dir', str(backup)])

p=create('fixture.img'); before=sectors(p); h=digest(p)
r=run(p); assert digest(p)==h
results.append({'check':'audit_default_does_not_write','result':'PASS','output':json.loads(r.stdout)})
run(p, ['--mark-successful'], ok=False); assert digest(p)==h
run(p, ['--mark-successful','--confirm-disk-guid','00000000-0000-0000-0000-000000000000',
        '--confirm-partuuid',PART,'--backup-dir',str(BASE/'wrong-guid-backups')], ok=False)
assert digest(p)==h
results.append({'check':'mutation_requires_exact_explicit_identity','result':'PASS'})
backup=BASE/'before-images'
if backup.exists(): shutil.rmtree(backup)
r=mark(p,backup); after=sectors(p)
expected=[bytearray(v) for v in before]
for i in [1,2]: expected[i][15*128+48+6] |= 0x40
for hidx,tidx in [(0,1),(3,2)]:
    struct.pack_into('<I',expected[hidx],88,zlib.crc32(expected[tidx][:25*128]))
    struct.pack_into('<I',expected[hidx],16,0)
    struct.pack_into('<I',expected[hidx],16,zlib.crc32(expected[hidx][:92]))
assert after == expected
assert all((backup/name).read_bytes()==before[i] for i,name in enumerate(
    ['primary_header.bin','primary_table.bin','backup_table.bin','backup_header.bin']))
allowed=set()
for lba,old,new in zip(LBAS,before,after):
    allowed.update(lba*S+i for i,(a,b) in enumerate(zip(old,new)) if a!=b)
with p.open('rb') as f:
    at=0
    while chunk:=f.read(1024*1024):
        original=bytearray(len(chunk))
        lo=max(at,0); hi=min(at+len(chunk),len(prefix))
        if hi>lo: original[lo-at:hi-at]=prefix[lo:hi]
        lo=max(at,SIZE-len(suffix)); hi=min(at+len(chunk),SIZE)
        if hi>lo: original[lo-at:hi-at]=suffix[lo-(SIZE-len(suffix)):hi-(SIZE-len(suffix))]
        if chunk != original:
            for i,(a,b) in enumerate(zip(chunk,original)):
                if a!=b: assert at+i in allowed, at+i
        at+=len(chunk)
results.append({'check':'only_success_bit_and_GPT_CRC_bytes_changed_entire_device_fixture',
                'result':'PASS','changed_byte_offsets':sorted(allowed),'changed_bytes':len(allowed),
                'independent_python_zlib_postimages_match':True,'before_images_exact':True})
h=digest(p);r=mark(p,BASE/'unused-idempotent-backup');assert digest(p)==h
assert not (BASE/'unused-idempotent-backup').exists()
results.append({'check':'already_successful_is_no_write_idempotent','result':'PASS'})
for name,sector,offset in [('header_crc',0,16),('table_crc',1,4),('padding',1,4000)]:
    q=create('bad-'+name+'.img')
    with q.open('r+b') as f:
        f.seek(LBAS[sector]*S+offset); b=f.read(1); f.seek(-1,1); f.write(bytes([b[0]^1]))
    h=digest(q);run(q,ok=False);assert digest(q)==h;q.unlink()
results.append({'check':'corrupt_header_table_or_padding_refused_without_write','result':'PASS'})
for step in range(4):
    state=list(before)
    for idx in [2,3,1,0][:step+1]:state[idx]=after[idx]
    def valid(hidx,tidx):
        hdr=bytearray(state[hidx]); saved=struct.unpack_from('<I',hdr,16)[0]
        struct.pack_into('<I',hdr,16,0)
        return (zlib.crc32(hdr[:92])==saved and
                zlib.crc32(state[tidx][:3200])==struct.unpack_from('<I',hdr,88)[0])
    assert valid(0,1) or valid(3,2)
results.append({'check':'at_least_one_CRC_valid_GPT_copy_after_each_complete_sector_write',
                'result':'PASS','scope':'Does not claim atomicity during a torn physical-sector write.'})
report={'status':'PASS','algorithm':'same compiled C source as static ARM64 helper',
        'fixture_bytes':SIZE,'phone_operations_performed':False,'checks':results}
(HERE/'host_validation.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({'status':'PASS','checks':len(results),'changed_bytes':len(allowed),
                  'report':str(HERE/'host_validation.json'),'fixture':str(p)}))
