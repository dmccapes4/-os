#!/usr/bin/env python3
"""Local-only device console. Python standard library; SSH keys stay on laptop."""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import ipaddress
import os
import re
import secrets
import shlex
import subprocess
import threading
import time
import webbrowser

ROOT=Path(__file__).resolve().parents[2]
HOME=Path.home()
KEYS={name:os.environ.get(name.upper()+'_KEY',str(HOME/'.ssh'/key)) for name,key in
      [('gadget','id_gadget'),('adelaine','id_adelaine'),('krotoa','id_ed25519')]}
HOSTS={'gadget':os.environ.get('GADGET_HOST','dylan@10.0.0.159'),
       'adelaine':os.environ.get('ADELAINE_HOST','root@10.0.0.241'),
       'krotoa':os.environ.get('KROTOA_HOST','root@172.16.43.1')}
TOKEN=secrets.token_urlsafe(24)
POOL=ThreadPoolExecutor(max_workers=6)
CACHE={};JOBS={};LOCK=threading.Lock()
ADELAINE_ADDRESS=None
ANSI=re.compile(r'\x1b\[[0-9;]*[A-Za-z]|[\x01\x02]')

def run(argv,timeout=15):
    p=subprocess.run(argv,capture_output=True,text=True,timeout=timeout)
    output=ANSI.sub('',(p.stdout+'\n'+p.stderr).strip())
    return {'ok':p.returncode==0,'code':p.returncode,'output':output[-24000:]}

def ssh_args(device,proxy=False,address=None):
    args=['ssh','-F','/dev/null','-i',KEYS[device],'-o','IdentitiesOnly=yes',
          '-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=4',
          '-o','ServerAliveInterval=3','-o','ServerAliveCountMax=2']
    if device=='krotoa':
        args+=['-o','UserKnownHostsFile='+str(ROOT/'krotoa/config/krotoa-known-hosts-20261212')]
    if proxy:
        base=ssh_args('gadget' if proxy=='gadget' else 'krotoa')
        phone=base[:-1]+['-W','%h:%p',base[-1]]
        args+=['-o','HostKeyAlias=10.0.0.241','-o','ProxyCommand='+shlex.join(phone),'root@'+address if proxy=='gadget' else 'root@10.42.0.199']
    else:
        if device=='adelaine':args+=['-o','HostKeyAlias=10.0.0.241']
        args.append('root@'+address if address else HOSTS[device])
    return args

def remote(device,command,timeout=18):
    global ADELAINE_ADDRESS
    candidates=[(False,ADELAINE_ADDRESS),(False,None),(True,None)] if device=='adelaine' else [(False,None)]
    if device=='adelaine' and ADELAINE_ADDRESS:candidates.insert(1,('gadget',ADELAINE_ADDRESS))
    errors=[]
    for proxy,address in dict.fromkeys(candidates):
        try:result=run(ssh_args(device,proxy,address)+[command],timeout)
        except subprocess.TimeoutExpired:
            result={'ok':False,'code':255,'output':'SSH timed out'}
        result['via']='SSH through Gadget' if proxy=='gadget' else 'Krotoa USB → hotspot' if proxy else ('root@'+address if address else HOSTS[device])
        if result['code']!=255:return result
        errors.append(result['output'])
    # DHCP addresses can change on any network. Ask the Pi over its BLE service
    # only after known SSH paths fail, then verify the same saved SSH host key.
    if device=='adelaine':
        discovery=ble_adelaine('status')
        match=re.search(r'\bip=(\d+\.\d+\.\d+\.\d+)(?:/|\s|$)',discovery['output'])
        if discovery['ok'] and match:
            address=str(ipaddress.IPv4Address(match[1]))
            if address!=ADELAINE_ADDRESS:
                ADELAINE_ADDRESS=address
                for relay in (False,'gadget'):
                    try:
                        result=run(ssh_args(device,proxy=relay,address=address)+[command],timeout)
                        result['via']=('SSH through Gadget → ' if relay else 'root@')+address+' (address discovered over BLE)'
                        if result['code']!=255:return result
                        errors.append(result['output'])
                    except subprocess.TimeoutExpired:errors.append('Discovered address SSH timed out')
    result['output']='\n'.join(errors)
    return result

STATUS="""printf 'HOST: '; hostname; printf '\\nUPTIME: '; uptime
printf '\\nADDRESSES\\n'; ip -brief address
printf '\\nBLUETOOTH\\n'; bluetoothctl show | grep -E 'Controller |Name:|Powered:|Discoverable:|Pairable:'; bluetoothctl devices Connected
printf '\\nWIFI\\n'
if command -v nmcli >/dev/null; then nmcli device status; else wpa_cli -i wlan0 status | grep -E '^(ssid|wpa_state|ip_address)='; fi
printf '\\nCAMERA / BLE / KEYBOARD\\n'; systemctl is-active adelaine-camera.service adelaine-ble.service adelaine-grafo.timer 2>/dev/null || true
"""
ACTIONS={'status':'status','wifi-scan':'wifi','wifi-saved':'wifi-saved','ble-scan':'ble-scan',
         'ble-saved':'ble-saved','help':'help','usb':'usb','logs':'logs','disk':'disk',
         'camera-start':'camera-start','camera-stop':'camera-stop','grafo':'grafo',
         'screen-on':'screen-on','screen-off':'screen-off','hotspot-on':'hotspot-on','hotspot-off':'hotspot-off'}
FALLBACK={'status':'device-status','camera-start':'camera-start','camera-stop':'camera-stop',
          'grafo':'grafo-connect','screen-on':'screen-on','screen-off':'screen-off','wifi-scan':'scan',
          'hotspot-join':'hotspot'}

def ble_adelaine(command):
    return remote('gadget',shlex.join(['python3','/scripts/adelaine_ble_cmd.py',command,'--timeout','60']),80)

def status(device):
    try:
        result=remote(device,STATUS)
        if device=='adelaine' and result['code']==255:
            fallback=ble_adelaine('device-status')
            if fallback['ok']:
                result=fallback;result['via']='BLE through Gadget (SSH to Adelaine unavailable)'
        result['checked']=time.time()
    except Exception as exc:result={'ok':False,'output':str(exc),'checked':time.time()}
    with LOCK:CACHE[device]=result
    return result

def usb_inventory():
    items=[]
    for path in Path('/sys/bus/usb/devices').glob('*'):
        if not (path/'idVendor').exists():continue
        def value(name):
            try:return (path/name).read_text().strip()
            except OSError:return ''
        items.append({'port':path.name,'vendor':value('idVendor'),'product_id':value('idProduct'),
                      'name':value('product'),'manufacturer':value('manufacturer'),'serial':value('serial')})
    return items

def action(device,name,argument=''):
    if device=='laptop':
        if name=='usb':return {'ok':True,'output':json.dumps(usb_inventory(),indent=2)}
        if name=='ble-scan':
            powered=run(['bluetoothctl','power','on'])
            if not powered['ok']:return powered
            return run(['bluetoothctl','--timeout','10','scan','on'],15)
        raise ValueError('Unsupported laptop action')
    if device not in HOSTS:raise ValueError('Unknown device')
    if name=='ble-connect':
        if not re.fullmatch(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}',argument):raise ValueError('Enter a Bluetooth address from the scan')
        command=f'bluetoothctl --timeout 12 pair {argument}; bluetoothctl --timeout 10 connect {argument}; bluetoothctl info {argument}'
    elif name=='hotspot-join' and device=='adelaine':command='adelaine-net connect hotspot'
    elif name in ACTIONS:
        if name.startswith(('camera-','screen-')) or name=='grafo':
            if device!='adelaine':raise ValueError('This control is for Adelaine')
        if name.startswith('hotspot-') and device!='krotoa':raise ValueError('This control is for Krotoa')
        command=shlex.join(['make','--no-print-directory','-C','/scripts',ACTIONS[name]])
    else:raise ValueError('Unknown action')
    result=remote(device,command,85)
    if device=='adelaine' and result['code']==255 and name in FALLBACK:
        result=ble_adelaine(FALLBACK[name]);result['via']='BLE through Gadget'
    if name=='ble-connect' and 'Connected: yes' not in result['output']:
        result['ok']=False
        result['output']='Bluetooth connection was not established.\n'+result['output']
    return result

class Handler(BaseHTTPRequestHandler):
    def reply(self,code,data,content='application/json'):
        raw=json.dumps(data).encode() if content=='application/json' else data
        self.send_response(code);self.send_header('Content-Type',content)
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)))
        self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.headers.get('Host') not in self.server.allowed_hosts:
            self.reply(403,{'error':'Local access only'});return
        if self.path=='/':
            body=(Path(__file__).with_name('index.html')).read_text().replace('__TOKEN__',TOKEN)
            self.reply(200,body.encode(),'text/html; charset=utf-8')
        elif self.path=='/api/status':
            with LOCK:data=dict(CACHE)
            self.reply(200,{'devices':data,'usb':usb_inventory()})
        elif self.path.startswith('/api/job/'):
            job=JOBS.get(self.path.rsplit('/',1)[1])
            if job is None:self.reply(404,{'error':'Unknown job'})
            elif not job.done():self.reply(200,{'done':False})
            else:
                try:self.reply(200,{'done':True,'result':job.result()})
                except Exception as exc:self.reply(200,{'done':True,'result':{'ok':False,'output':str(exc)}})
        else:self.reply(404,{'error':'Not found'})
    def do_POST(self):
        if self.headers.get('X-Console-Token')!=TOKEN or self.headers.get('Host') not in self.server.allowed_hosts:
            self.reply(403,{'error':'Invalid session'});return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<4096:raise ValueError('Invalid request size')
            data=json.loads(self.rfile.read(size))
            if self.path=='/api/refresh':
                for device in HOSTS:POOL.submit(status,device)
                self.reply(202,{'ok':True});return
            if self.path!='/api/action':self.reply(404,{'error':'Not found'});return
            ident=secrets.token_hex(8)
            JOBS[ident]=POOL.submit(action,data['device'],data['action'],data.get('argument',''))
            self.reply(202,{'job':ident})
        except (ValueError,KeyError) as exc:self.reply(400,{'error':str(exc)})
    def log_message(self,*args):pass

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8769);parser.add_argument('--open',action='store_true');args=parser.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    server.allowed_hosts={f'127.0.0.1:{args.port}',f'localhost:{args.port}'}
    for device in HOSTS:POOL.submit(status,device)
    url=f'http://127.0.0.1:{args.port}/';print(url,flush=True)
    if args.open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();POOL.shutdown(wait=False,cancel_futures=True)
