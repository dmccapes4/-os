#!/usr/bin/env python3
"""Fleet installer/operations console: pygame-ce, desktop and landscape tablet."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import queue
import sys
import textwrap

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'blessh'))
from backend import ACTIONS, WRITES, Manager, configuration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=Path.home()/'.config/fleet-manager/devices.json')
    parser.add_argument('--bundles', type=Path, default=Path.home()/'.local/share/fleet-manager/bundles')
    parser.add_argument('--profile', choices=['lightbringer','minnakht','gadget'], default='lightbringer')
    parser.add_argument('--fullscreen', action='store_true')
    parser.add_argument('--smoke', type=Path, help='Render a screenshot and exit without contacting any device')
    parser.add_argument('--cli', choices=ACTIONS)
    parser.add_argument('--device', default='adelaine')
    parser.add_argument('--transport', choices=['ble','maintenance'], default='ble')
    parser.add_argument('--execute', action='store_true', help='CLI: execute the displayed plan, including writes')
    args = parser.parse_args()
    config_path = args.config if args.config.exists() else HERE/'devices.example.json'
    manager = Manager(configuration(config_path), args.bundles)
    if args.cli:
        print(json.dumps(manager.plan(args.device,args.cli,args.transport),indent=2))
        if args.execute: manager.run(args.device,args.cli,args.transport)
        return
    import pygame
    if not getattr(pygame, 'IS_CE', False):
        raise SystemExit('Install pygame-ce from requirements.txt in this app venv')
    pygame.display.init(); pygame.font.init()
    size = (1024,600) if args.profile=='minnakht' else (1120,720)
    screen = pygame.display.set_mode(size, pygame.FULLSCREEN if args.fullscreen else pygame.RESIZABLE)
    pygame.display.set_caption('Fleet Workshop — blessh installer')
    font = pygame.font.Font(None,25); small=pygame.font.Font(None,21); title=pygame.font.Font(None,34)
    devices=list(manager.config['devices']); selected=0; action_index=0; transport=args.transport
    logs=['Select a device and connection. Actions never switch transports automatically.',
          'First install: maintenance -> Deliver -> Preflight -> Prepare on both ends.',
          'Then Probe on Pouch -> preview test -> Activate -> test LTE -> Retire legacy.',
          'Gadget 32-bit: use maintenance for recovery; blessh install needs a 64-bit OS.']
    messages=queue.Queue(); pool=ThreadPoolExecutor(max_workers=1); task=None; confirm=None; buttons=[]
    preview=None; preview_path=None; running=True; clock=pygame.time.Clock()
    def start():
        nonlocal task,confirm
        if task and not task.done(): return
        peer,action=devices[selected],ACTIONS[action_index]
        try: manager.plan(peer,action,transport)
        except Exception as error: logs.append(str(error));confirm=None;return
        if action in WRITES and confirm!=(peer,action,transport):
            confirm=(peer,action,transport); return
        confirm=None
        def work():
            try:
                manager.run(peer,action,transport,messages.put)
                messages.put('Completed: '+action)
            except Exception as error: messages.put(type(error).__name__+': '+str(error))
        task=pool.submit(work)
    try:
        while running:
            while not messages.empty(): logs.extend(messages.get().splitlines())
            logs=logs[-160:]
            if getattr(manager,'last_image',None)!=preview_path:
                preview_path=manager.last_image
                try: preview=pygame.image.load(str(preview_path))
                except Exception: preview=None
            for event in pygame.event.get():
                if event.type==pygame.QUIT: running=False
                elif event.type==pygame.KEYDOWN:
                    if event.key==pygame.K_ESCAPE:
                        if confirm: confirm=None
                        elif task and not task.done(): manager.cancelled.set()
                        else: running=False
                    elif event.key==pygame.K_UP: action_index=(action_index-1)%len(ACTIONS);confirm=None
                    elif event.key==pygame.K_DOWN: action_index=(action_index+1)%len(ACTIONS);confirm=None
                    elif event.key==pygame.K_LEFT: selected=(selected-1)%len(devices);confirm=None
                    elif event.key==pygame.K_RIGHT: selected=(selected+1)%len(devices);confirm=None
                    elif event.key==pygame.K_TAB: transport='maintenance' if transport=='ble' else 'ble';confirm=None
                    elif event.key==pygame.K_RETURN: start()
                elif event.type in (pygame.MOUSEBUTTONUP,pygame.FINGERUP):
                    if event.type==pygame.MOUSEBUTTONUP and getattr(event,'touch',False):
                        continue  # Do not count an emulated mouse click as a second confirmation.
                    point=event.pos if event.type==pygame.MOUSEBUTTONUP else (int(event.x*screen.get_width()),int(event.y*screen.get_height()))
                    for rect,kind,index in buttons:
                        if rect.collidepoint(point):
                            if kind=='device': selected=index;confirm=None
                            elif kind=='action': action_index=index;confirm=None
                            elif kind=='transport': transport='maintenance' if transport=='ble' else 'ble';confirm=None
                            elif kind=='run': start()
                            elif kind=='cancel': manager.cancelled.set();confirm=None
                            break
            w,h=screen.get_size();screen.fill('#111923');buttons=[]
            def text(value,x,y,color='#e1e8f0',f=font):screen.blit(f.render(value,True,color),(x,y))
            def button(rect,label,kind,index=0,active=False):
                rect=pygame.Rect(rect);pygame.draw.rect(screen,'#284c5e' if active else '#202e3c',rect,border_radius=5)
                text(label,rect.x+10,rect.y+8);buttons.append((rect,kind,index))
            text('FLEET WORKSHOP',18,14,'#74d2be',title)
            text('Install • recover • operate   /   '+args.profile,300,21,f=small)
            for i,name in enumerate(devices):button((14,65+i*46,205,39),name,'device',i,i==selected)
            text('Connection',18,270,f=small)
            button((14,296,205,44),'BLE / blessh' if transport=='ble' else 'USB / LAN SSH','transport',active=True)
            text('Tab changes connection',18,348,f=small)
            text('No automatic fallback',18,374,'#e5ba70',small)
            busy=task and not task.done()
            button((14,h-114,205,45),'Confirm '+ACTIONS[action_index] if confirm else ('Working…' if busy else 'Run selected'),'run',active=bool(confirm))
            button((14,h-60,205,42),'Cancel / Esc','cancel')
            # Two columns of large touch targets fit the 1024×600 tablet.
            cw=(w-250)//2
            for i,action in enumerate(ACTIONS):
                button((235+(i%2)*cw,65+(i//2)*39,cw-10,33),action,'action',i,i==action_index)
            y=385
            if confirm:
                text('Confirm: '+confirm[1]+' on '+confirm[0]+' via '+confirm[2],235,y,'#ffd080');y+=25
            else:text('Busy' if busy else 'Ready — arrows select, Enter runs',235,y,'#74d2be');y+=25
            lines=[]
            for line in logs[-24:]:lines.extend(textwrap.wrap(line,max(25,(w-(525 if preview else 260))//10)) or [''])
            capacity=max(1,(h-y-18)//23)
            for line in lines[-capacity:]:text(line,235,y,f=small);y+=23
            if preview:
                ratio=min(240/preview.get_width(),max(1,h-430)/preview.get_height())
                image=pygame.transform.smoothscale(preview,(max(1,int(preview.get_width()*ratio)),max(1,int(preview.get_height()*ratio))))
                screen.blit(image,(w-250,425))
            pygame.display.flip()
            if args.smoke:
                pygame.image.save(screen,str(args.smoke));running=False
            clock.tick(25)
    finally:
        manager.cancelled.set();pool.shutdown(wait=False,cancel_futures=True);pygame.quit()


if __name__=='__main__': main()
