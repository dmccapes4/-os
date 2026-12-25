#!/usr/bin/env python3
"""Customise an owned Kali image file without mounting or touching physical disks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
import tempfile

REPO=Path(__file__).resolve().parents[2]


def run(argv):
    return subprocess.run(argv,check=True,capture_output=True,text=True).stdout


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image',type=Path,required=True)
    p.add_argument('--bundle-stage',type=Path,required=True)
    p.add_argument('--host-key',type=Path,required=True)
    p.add_argument('--operator-key',type=Path,required=True)
    p.add_argument('--adelaine-key',type=Path,help='Existing Gadget maintenance key, retained privately')
    args=p.parse_args();image=args.image.resolve()
    if not image.is_file() or str(image).startswith('/dev/'):
        raise ValueError('Only a regular image file is accepted')
    work=image.parent/'customisation';work.mkdir(exist_ok=False)
    with image.open('rb') as stream:mbr=stream.read(512)
    if mbr[510:]!=b'\x55\xaa':raise ValueError('Expected MBR image')
    parts=[struct.unpack_from('<B3sB3sII',mbr,446+i*16) for i in range(2)]
    boot_offset=parts[0][4]*512;root_offset=parts[1][4]*512;root_bytes=parts[1][5]*512
    if not boot_offset < root_offset or root_bytes == 0 or root_offset+root_bytes > image.stat().st_size:
        raise ValueError('Invalid partition boundaries')
    image.chmod(0o600)
    fat=str(image)+'@@'+str(boot_offset)
    names=run(['mdir','-i',fat,'::'])
    for item in ('bcm2710-rpi-zero-2-w','kernel8'):
        if item not in names:
            # mdir abbreviates long names; explicit FAT lookup is authoritative.
            run(['mdir','-i',fat,'::'+item+('.dtb' if item.startswith('bcm') else '.img')])
    rootfs=work/'rootfs.img'
    with image.open('rb') as src,rootfs.open('wb') as dst:
        src.seek(root_offset);remaining=root_bytes
        while remaining:
            data=src.read(min(16*1024*1024,remaining))
            if not data:raise ValueError('Truncated root partition')
            dst.write(data);remaining-=len(data)
    def dump(remote,local):
        run(['debugfs','-R','dump '+remote+' '+str(local),str(rootfs)])
        if not local.is_file():raise ValueError('Missing image file: '+remote)
    status=work/'dpkg-status';dump('/var/lib/dpkg/status',status)
    packages={}
    for block in status.read_text().split('\n\n'):
        fields=dict(line.split(': ',1) for line in block.splitlines() if ': ' in line and not line.startswith(' '))
        if fields.get('Status')=='install ok installed':packages[fields['Package']]=fields
    if packages.get('libc6',{}).get('Architecture')!='arm64':raise ValueError('Image userspace is not ARM64')
    if not any(name in packages for name in ('kali-linux-default','kali-linux-headless')):
        raise ValueError('Kali security tool metapackage is absent')
    payload=work/'payload';payload.mkdir()
    source=payload/'source'
    for relative in ('gadget/kali','fleet/manager','fleet/blessh'):
        shutil.copytree(REPO/relative,source/relative,symlinks=False,ignore=shutil.ignore_patterns('__pycache__','*.pyc','gadget-pad','gadget-keyboard'))
    native=payload/'blessh-device';native.mkdir()
    with tarfile.open(args.bundle_stage/'gadget.tar.gz') as archive:archive.extractall(native,filter='data')
    (payload/'recovery-bundles').mkdir()
    for peer in ('adelaine','kangaroo-pouch'):
        shutil.copyfile(args.bundle_stage/(peer+'.tar.gz'),payload/'recovery-bundles'/(peer+'.tar.gz'))
    for src,dst in ((args.host_key,'ssh_host_ed25519_key'),(Path(str(args.host_key)+'.pub'),'ssh_host_ed25519_key.pub'),(args.operator_key,'operator.pub')):
        shutil.copyfile(src,payload/dst)
    shutil.copyfile(REPO/'fleet/manager/gadget-image-firstboot.sh',payload/'firstboot.sh')
    if args.adelaine_key:
        shutil.copyfile(args.adelaine_key,payload/'adelaine-maintenance-key')
    unit=work/'gadget-image-setup.service'
    unit.write_text('[Unit]\nDescription=Finish Gadget ARM64 controller and blessh installation\nAfter=cloud-final.service bluetooth.service\nWants=bluetooth.service\nConditionPathExists=!/var/lib/gadget-image/setup-complete\n[Service]\nType=oneshot\nExecStart=/bin/bash /opt/gadget-build/firstboot.sh\nTimeoutStartSec=1800\nRemainAfterExit=yes\n[Install]\nWantedBy=multi-user.target\n')
    commands=[]
    def mkdir(path):
        commands.append('mkdir '+json.dumps(path));commands.append('set_inode_field '+json.dumps(path)+' mode 040755')
    mkdir('/opt/gadget-build')
    for folder,dirs,files in os.walk(payload):
        target='/opt/gadget-build'+('/'+str(Path(folder).relative_to(payload)) if Path(folder)!=payload else '')
        if Path(folder)!=payload:mkdir(target)
        if Path(folder).name in ('recovery-bundles','blessh-device'):
            commands.append('set_inode_field '+json.dumps(target)+' mode 040700')
        for name in files:
            src=Path(folder)/name;dst=target+'/'+name
            commands.append('write '+json.dumps(str(src))+' '+json.dumps(dst))
            private=name in ('identity','ssh_host_ed25519_key','adelaine-maintenance-key') or Path(folder).name=='recovery-bundles'
            mode='0100600' if private else ('0100755' if src.stat().st_mode & 0o111 else '0100644')
            commands.append('set_inode_field '+json.dumps(dst)+' mode '+mode)
    dst='/etc/systemd/system/gadget-image-setup.service'
    commands+=['write '+json.dumps(str(unit))+' '+json.dumps(dst),
               'symlink /etc/systemd/system/multi-user.target.wants/gadget-image-setup.service /etc/systemd/system/gadget-image-setup.service',
               'rm /etc/systemd/system/default.target',
               'symlink /etc/systemd/system/default.target /usr/lib/systemd/system/multi-user.target']
    ssh_policy=work/'sshd-policy.conf'
    ssh_policy.write_text('HostKey /etc/ssh/ssh_host_ed25519_key\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n')
    commands+=['write '+json.dumps(str(ssh_policy))+' /etc/ssh/sshd_config.d/00-gadget-image.conf',
               'rm /etc/ssh/ssh_host_ed25519_key',
               'write '+json.dumps(str(args.host_key))+' /etc/ssh/ssh_host_ed25519_key',
               'set_inode_field /etc/ssh/ssh_host_ed25519_key mode 0100600',
               'rm /etc/ssh/ssh_host_ed25519_key.pub',
               'write '+json.dumps(str(Path(str(args.host_key)+'.pub')))+' /etc/ssh/ssh_host_ed25519_key.pub']
    # Cloud-init creates the Kali account; firstboot installs operator access.
    batch=work/'debugfs.commands';batch.write_text('\n'.join(commands)+'\n')
    result=subprocess.run(['debugfs','-w','-f',str(batch),str(rootfs)],check=True,capture_output=True,text=True)
    (work/'debugfs.log').write_text(result.stdout+result.stderr)
    check=work/'check-firstboot.sh';dump('/opt/gadget-build/firstboot.sh',check)
    if check.read_bytes()!=(payload/'firstboot.sh').read_bytes():raise ValueError('Payload verification failed')
    # Read every injected file back. debugfs can return success after a failed
    # individual command, so its process exit code alone is insufficient.
    roundtrip=work/'roundtrip';roundtrip.mkdir()
    run(['debugfs','-R','rdump /opt/gadget-build '+str(roundtrip),str(rootfs)])
    verified=roundtrip/'gadget-build'
    files=[src for src in payload.rglob('*') if src.is_file()]
    for src in files:
        dst=verified/src.relative_to(payload)
        if not dst.is_file() or hashlib.sha256(src.read_bytes()).digest()!=hashlib.sha256(dst.read_bytes()).digest():
            raise ValueError('Injected file failed roundtrip verification: '+str(src.relative_to(payload)))
    for name in ('ssh_host_ed25519_key','recovery-bundles/adelaine.tar.gz','recovery-bundles/kangaroo-pouch.tar.gz'):
        if (verified/name).stat().st_mode & 0o077:raise ValueError('Private file permissions are too broad: '+name)
    if not (verified/'blessh-device/gadget/vendor/usr/bin/blessh').stat().st_mode & 0o111:
        raise ValueError('Staged blessh executable is not executable')
    for flag in ('-fy','-fn'):
        result=subprocess.run(['e2fsck',flag,str(rootfs)],capture_output=True,text=True)
        (work/('e2fsck'+flag+'.log')).write_text(result.stdout+result.stderr)
        if result.returncode not in ((0,1) if flag=='-fy' else (0,)):raise ValueError('Filesystem verification failed')
    with rootfs.open('rb') as src,image.open('r+b') as dst:
        dst.seek(root_offset);shutil.copyfileobj(src,dst,16*1024*1024);dst.flush();os.fsync(dst.fileno())
    config=work/'config.txt';run(['mcopy','-i',fat,'::config.txt',str(config)])
    data=config.read_text()
    data+='\n# Gadget ARM64 / GPi Case 2W\n[all]\narm_64bit=1\nauto_initramfs=1\ndtoverlay=vc4-kms-v3d,nohdmi\nmax_framebuffers=1\ndisable_fw_kms_setup=1\ndtoverlay=dwc2,dr_mode=host\nenable_tvout=0\ndtoverlay=vc4-kms-dpi-generic,hactive=640,hfp=20,hsync=2,hbp=20\ndtparam=vactive=480,vfp=1,vsync=1,vbp=2,rgb666-padhi\ndtparam=clock-frequency=19200000\ndtparam=width-mm=60,height-mm=45\ndtoverlay=audremap,pins_18_19,swap_lr\ngpio=27=op,dh\ndtoverlay=gpio-shutdown,gpio_pin=26\ndtoverlay=gpio-poweroff,gpiopin=27,active_low=1\n'
    config.write_text(data);run(['mcopy','-o','-i',fat,str(config),'::config.txt'])
    cloud=work/'user-data'
    cloud.write_text('#cloud-config\nhostname: gadget\nmanage_etc_hosts: true\nusers:\n  - default\npackage_upgrade: false\nssh_deletekeys: false\nssh_pwauth: false\nssh_authorized_keys:\n  - '+args.operator_key.read_text().strip()+'\n')
    run(['mcopy','-o','-i',fat,str(cloud),'::user-data'])
    marker=work/'ssh';marker.touch();run(['mcopy','-o','-i',fat,str(marker),'::ssh'])
    evidence={'base':'official Kali 2026.3 Raspberry Pi ARM64','architecture':'arm64','kernel8_and_zero2_dtb_present':True,
              'kali_tool_metapackages':[x for x in ('kali-linux-default','kali-linux-headless') if x in packages],
              'payload_files_roundtrip_verified':len(files),
              'packages':{name:packages.get(name,{}).get('Version') for name in ('gcc','make','dialog','tmux','python3-venv','bluez','openssh-server','nmap','tcpdump','wireshark','kismet')},
              'firstboot':'included; not executed during image customisation','physical_boot_tested':False}
    (image.parent/'BUILD-REPORT.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps(evidence,indent=2))


if __name__=='__main__':main()
