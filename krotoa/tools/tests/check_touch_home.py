# Run with DISPLAY set to a disposable X server, using the approved Pygame venv.
import os,sys,threading,time
from pathlib import Path
os.environ['SDL_RENDER_DRIVER']='software'
os.environ['PYGAME_HIDE_SUPPORT_PROMPT']='1'
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root/'apps'),str(root.parent/'gadget/handheld/pad')]
import pygame
from app_home import Home
from touch_terminal import TerminalWindow
pygame.display.init(); pygame.font.init(); pygame.display.set_mode((720,1600))
t=TerminalWindow(0); home=Home(); out=root/'artifacts/launcher-20261210'; out.mkdir(parents=True,exist_ok=True)
def event(kind,pos): pygame.event.post(pygame.event.Event(kind,{'button':1,'pos':pos}))
def tap(x,y): event(pygame.MOUSEBUTTONDOWN,(x,y)); event(pygame.MOUSEBUTTONUP,(x,y))
def drive():
 time.sleep(.5); pygame.image.save(pygame.display.get_surface(),out/'home-top.png')
 event(pygame.MOUSEBUTTONDOWN,(500,1400)); event(pygame.MOUSEBUTTONUP,(500,1050)); time.sleep(.3)
 pygame.image.save(pygame.display.get_surface(),out/'home-scrolled.png'); tap(400,1100)
threading.Thread(target=drive,daemon=True).start()
assert home.run(pygame,t,720,1600)=='terminal'; assert home.offset==350
print('Home: swipe and terminal selection passed.')
for action, y in [('godot', 1000), ('solar', 1400)]:
 home.offset=home.scroll_limit
 def select():
  time.sleep(.3)
  pygame.image.save(pygame.display.get_surface(),out/'home-workbench.png')
  tap(300,y)
 threading.Thread(target=select,daemon=True).start()
 assert home.run(pygame,t,720,1600)==action
print('Godot and Solar cards: scroll to bottom and selection passed.')
home.offset=0
def camera_drive():
 time.sleep(.3); tap(300,1000); time.sleep(.3)
 pygame.image.save(pygame.display.get_surface(),out/'camera-empty.png')
 tap(300,65); time.sleep(.2); tap(300,300)
threading.Thread(target=camera_drive,daemon=True).start()
assert home.run(pygame,t,720,1600)=='search'; assert home.job is None
print('Camera: opens, returns, no capture/upload without explicit tap.')
pygame.quit()
