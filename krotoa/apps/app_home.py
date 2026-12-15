"""Touch home screen. App entry points are ordinary editable Makefiles."""
import concurrent.futures
import json
import subprocess
from pathlib import Path

APPS = [('search', 'ddgr', 'Search the web and read results'),
        ('peripherals', 'Peripherals', 'Wi-Fi networks and Bluetooth devices'),
        ('camera', 'KrotoaCam', 'Take a photo · review · send'),
        ('terminal', 'KrotoaTerminal', 'Your shell, scripts and Makefiles'),
        ('godot', 'Godot Workbench', 'Edit the Solar System Explorer project'),
        ('solar', 'Solar System Explorer', 'Run the project')]


def run_make(app, target, **variables):
    result = subprocess.run(['make', '--no-print-directory', '-s', '-C', '/mk/' + app,
                             target, *[f'{k}={v}' for k, v in variables.items()]],
                            capture_output=True, text=True, timeout=150)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or 'App command failed')[-500:])
    return json.loads(result.stdout)


class Home:
    def __init__(self):
        self.offset = 0
        self.photo = None
        self.status = 'Photos stay on Krotoa until you tap Send.'
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.job_kind = None
        self.error = ''

    @property
    def scroll_limit(self):
        return max(0, 160+360*len(APPS)-1530)

    def run(self, pygame, terminal, width, height):
        screen = pygame.display.set_mode((width, height), pygame.NOFRAME)
        panel = pygame.display.get_wm_info()['window']
        terminal.keep_panel_unfocused(panel)
        terminal.x.XMoveResizeWindow(terminal.display, panel, 0, 0, width, height)
        terminal.x.XRaiseWindow(terminal.display, panel)
        terminal.x.XFlush(terminal.display)
        fontfile = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
        title = pygame.font.Font(fontfile, 42)
        text = pygame.font.Font(fontfile, 26)
        small = pygame.font.Font(fontfile, 22)
        page = 'home'
        preview = None
        down = None
        clock = pygame.time.Clock()
        while True:
            if self.job and self.job.done():
                try:
                    result = self.job.result()
                    if self.job_kind == 'capture':
                        self.photo = result['path']
                        preview = pygame.image.load(self.photo)
                        self.status = 'Saved on Krotoa. Send this photo?'
                    else:
                        self.status = 'Received by workstation; naming is queued.' if result.get('status') != 'complete' else 'Received and named on workstation.'
                except Exception as error:
                    self.status = str(error)
                self.job = None
            canvas = pygame.Surface((720, 1600))
            canvas.fill('#101b21')
            hits = []
            def button(label, action, rect, subtitle=None):
                box = pygame.Rect(rect)
                pygame.draw.rect(canvas, '#234445', box, border_radius=18)
                canvas.blit(text.render(label, True, '#eff9ef'), (box.x+24, box.y+24))
                if subtitle:
                    canvas.blit(small.render(subtitle, True, '#adc5bc'), (box.x+24, box.y+90))
                hits.append((action, box))
            if page == 'home':
                # Scrollable viewport beneath a fixed heading.
                canvas.set_clip((0, 180, 720, 1350))
                for i, (action, name, hint) in enumerate(APPS):
                    button(name, action, (24, 200+i*360-self.offset, 672, 320), hint)
                canvas.set_clip(None)
                pygame.draw.rect(canvas, '#101b21', (0, 0, 720, 180))
                canvas.blit(title.render('Krotoa', True, '#eff9ef'), (28, 45))
                canvas.blit(small.render('Swipe up or down · tap an app', True, '#adc5bc'), (28, 112))
                pygame.draw.rect(canvas, '#101b21', (0, 1530, 720, 70))
                canvas.blit(small.render((self.error or '/mk · one Makefile per app')[:58], True, '#adc5bc'), (28, 1550))
            else:
                button('‹ Apps', 'back', (24, 20, 672, 90))
                canvas.blit(title.render('KrotoaCam', True, '#eff9ef'), (28, 140))
                if preview:
                    scaled = pygame.transform.smoothscale(preview, self.fit(preview.get_size(), (660, 820)))
                    canvas.blit(scaled, ((720-scaled.get_width())//2, 220))
                elif self.photo:
                    try: preview = pygame.image.load(self.photo)
                    except Exception: self.photo = None
                words = ('Working…' if self.job else self.status).split()
                lines, line = [], ''
                for word in words:
                    if len(line)+len(word)>48: lines.append(line); line=''
                    line += word+' '
                for i, line in enumerate((lines+[line])[:5]):
                    canvas.blit(small.render(line, True, '#dcebe2'), (28, 1080+i*30))
                button('Take photo' if not self.photo else 'Retake', 'capture', (24, 1280, 672, 100))
                if self.photo: button('Send over HTTPS', 'upload', (24, 1400, 672, 100))
            screen.blit(pygame.transform.smoothscale(canvas, (width,height)), (0,0))
            pygame.display.flip()
            for event in pygame.event.get():
                if event.type == pygame.QUIT: return 'terminal'
                if event.type == pygame.MOUSEWHEEL and page == 'home':
                    self.offset = max(0, min(self.scroll_limit, self.offset-event.y*100))
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    down = (event.pos[0]*720/width, event.pos[1]*1600/height)
                if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and down:
                    x,y = event.pos[0]*720/width,event.pos[1]*1600/height
                    if page == 'home' and abs(y-down[1])>35:
                        self.offset=max(0,min(self.scroll_limit,self.offset+down[1]-y))
                    elif abs(y-down[1])<30 and abs(x-down[0])<30:
                        hit=next((action for action,rect in hits if rect.collidepoint(x,y)),None)
                        if page=='home' and not 180<=y<1530: hit=None
                        if hit in ('search','terminal','peripherals','godot','solar'): return hit
                        if hit=='camera': page='camera'
                        if hit=='back': page='home'
                        if hit in ('capture','upload') and not self.job:
                            self.job_kind=hit
                            self.job=self.executor.submit(run_make,'camera',hit,**({'PHOTO':self.photo} if hit=='upload' else {}))
                    down=None
            clock.tick(20)

    @staticmethod
    def fit(size, bounds):
        scale=min(bounds[0]/size[0],bounds[1]/size[1])
        return max(1,int(size[0]*scale)),max(1,int(size[1]*scale))
