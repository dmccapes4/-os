#!/usr/bin/env python3
"""Capture locally, then upload only on an explicit separate command."""
import argparse
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import urllib.parse
import urllib.request
import uuid


def capture_devices():
    found=[]
    for path in sorted(Path('/dev').glob('video*')):
        try:
            with path.open('rb',buffering=0) as f:
                data=bytearray(104); fcntl.ioctl(f.fileno(),0x80685600,data,True)
            driver,card,bus,version,caps,devcaps,reserved=struct.unpack('<16s32s32sIII12s',data)
            caps=devcaps if caps & 0x80000000 else caps
            if caps & (1|0x1000) and not caps & (0x4000|0x8000):
                found.append(str(path))
        except OSError: continue
    return found


def config():
    p=Path.home()/'.config/krotoa/camera.json'
    return json.loads(p.read_text()) if p.exists() else {}


def capture():
    settings=config(); devices=capture_devices()
    device=settings.get('device')
    if device and device not in devices: raise RuntimeError('Configured camera is unavailable or is not a capture device.')
    if not device:
        if not devices: raise RuntimeError('No usable camera is exposed by this Linux build. Camera driver bring-up is needed.')
        if len(devices)>1: raise RuntimeError('Several capture devices found; choose device in ~/.config/krotoa/camera.json.')
        device=devices[0]
    if not shutil.which('ffmpeg'): raise RuntimeError('Capture needs FFmpeg; it is not installed on this device.')
    root=Path.home()/'Pictures/KrotoaCam'; root.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(root).free<128*1024*1024: raise RuntimeError('Not enough space to safely capture a photo.')
    path=root/(dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]+'.jpg')
    part=path.with_suffix('.part.jpg')
    try:
        subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','video4linux2',
                        '-i',device,'-frames:v','1','-q:v','2',str(part)],check=True,timeout=30,capture_output=True)
        if not part.exists() or part.stat().st_size==0: raise RuntimeError('Camera returned no image.')
        with part.open('rb') as f: os.fsync(f.fileno())
        part.rename(path)
    except Exception:
        part.unlink(missing_ok=True); raise
    return {'path':str(path),'uploaded':False}


def upload(path):
    settings=config(); endpoint=settings.get('endpoint','https://krotoa.dylanmccapes.systems/photos')
    url=urllib.parse.urlsplit(endpoint)
    if url.scheme!='https' or url.hostname!='krotoa.dylanmccapes.systems' or url.path!='/photos' or url.username or url.password:
        raise RuntimeError('Photo uploads require the configured Krotoa HTTPS endpoint.')
    token_path=Path(settings.get('token_file',str(Path.home()/'.config/krotoa/photos.token')))
    token=token_path.read_text().strip()
    path=Path(path).expanduser().resolve()
    if path.stat().st_size>16*1024*1024: raise RuntimeError('Photo exceeds 16 MiB upload limit.')
    req=urllib.request.Request(endpoint,data=path.read_bytes(),headers={'Content-Type':'application/octet-stream','Authorization':'Bearer '+token})
    # Do not forward credentials across redirects.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=120) as response: result=json.load(response)
    path.with_suffix(path.suffix+'.upload.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


def main():
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['capture','upload','devices']); p.add_argument('photo',nargs='?')
    args=p.parse_args()
    try:
        result={'devices':capture_devices()} if args.action=='devices' else capture() if args.action=='capture' else upload(args.photo)
        print(json.dumps(result))
    except Exception as error:
        import sys
        print(str(error),file=sys.stderr); return 1
    return 0
if __name__=='__main__': raise SystemExit(main())
