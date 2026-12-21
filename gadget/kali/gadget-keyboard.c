/* Console/uinput keyboard, adapted from fbkeyboard's approach and key layout.
 * Copyright 2017 Julian Winkler <julia.winkler1@web.de>
 * Gadget controller and console-font adaptation: 2026.
 * SPDX-License-Identifier: GPL-3.0-or-later (see fbkeyboard-LICENSE).
 * Blocks on input; redraws only after a key or visibility change. No X server.
 */
#define _GNU_SOURCE
#include <assert.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <linux/kd.h>
#include <linux/uinput.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

static const unsigned alpha[30] = {
 KEY_Q,KEY_W,KEY_E,KEY_R,KEY_T,KEY_Y,KEY_U,KEY_I,KEY_O,KEY_P,
 KEY_A,KEY_S,KEY_D,KEY_F,KEY_G,KEY_H,KEY_J,KEY_K,KEY_L,KEY_SEMICOLON,
 KEY_Z,KEY_X,KEY_C,KEY_V,KEY_B,KEY_N,KEY_M,KEY_COMMA,KEY_DOT,KEY_SLASH};
static const unsigned symbols[30] = {
 KEY_1,KEY_2,KEY_3,KEY_4,KEY_5,KEY_6,KEY_7,KEY_8,KEY_9,KEY_0,
 KEY_MINUS,KEY_EQUAL,KEY_LEFTBRACE,KEY_RIGHTBRACE,KEY_BACKSLASH,
 KEY_SEMICOLON,KEY_APOSTROPHE,KEY_GRAVE,KEY_COMMA,KEY_DOT,
 KEY_GRAVE,KEY_1,KEY_2,KEY_3,KEY_4,KEY_5,KEY_6,KEY_7,KEY_8,KEY_SLASH};
static const char *letters = "qwertyuiopasdfghjkl;zxcvbnm,./";
static const char *capital = "QWERTYUIOPASDFGHJKL:ZXCVBNM<>?";
static const char *punct = "1234567890-=[]\\;'`,.~!@#$%^&*?";
static const char *shifted = "!@#$%^&*()_+{}|:\"~<>~!@#$%^&*?";
static const char *controls[7] = {"Shift","Ctrl","Alt","Tab","Space","Bksp","Enter"};
static const char *bottom[7] = {"123","Esc","Up","Down","Left","Right","Close"};
static const unsigned other[6] = {KEY_ESC,KEY_UP,KEY_DOWN,KEY_LEFT,KEY_RIGHT,0};
static int row=0, col=0, page=0, keyboard=-1, pad=-1, console=-1, fb=-1;
static bool shown, shift, control, alt;
static volatile sig_atomic_t toggle, stop_requested, login_toggle;
static struct winsize original;
static struct fb_var_screeninfo screen;
static struct fb_fix_screeninfo fixed;
static unsigned char *pixels, font[512*128];
static unsigned fw, fh, font_stride;
static int top, cell=24;

static void fail(const char *what) { perror(what); exit(1); }
static void refresh_console(void) {
 /* getty/login hang up old terminal handles. Each toggle needs the current
  * tty1, including after an unsuccessful login or a new shell session. */
 if(console>=0)close(console);
 console=open("/dev/tty1",O_RDWR|O_NOCTTY|O_CLOEXEC);
 if(console<0)fail("open tty1");
}
static void signal_handler(int sig) {
 if (sig==SIGTERM || sig==SIGINT) stop_requested=1;
 else { toggle=1; login_toggle=(sig==SIGUSR2); }
}
static int columns(int r) { return r<3 ? 10 : 7; }
static void move_selection(int dx,int dy) {
 int previous=columns(row);
 if (dy) { row=(row+dy+5)%5; col=col*columns(row)/previous; }
 if (dx) col=(col+dx+columns(row))%columns(row);
}
static uint32_t component(unsigned value,struct fb_bitfield f) {
 return ((value*((1u<<f.length)-1)+127)/255)<<f.offset;
}
static void pixel(int x,int y,uint32_t rgb) {
 if (x<0 || y<0 || x>=(int)screen.xres || y>=(int)screen.yres) return;
 unsigned char *p=pixels+(y+screen.yoffset)*fixed.line_length+(x+screen.xoffset)*(screen.bits_per_pixel/8);
 uint32_t packed=component((rgb>>16)&255,screen.red)|component((rgb>>8)&255,screen.green)|component(rgb&255,screen.blue);
 memcpy(p,&packed,screen.bits_per_pixel/8);
}
static void rectangle(int x,int y,int width,int height,uint32_t rgb) {
 for (int j=y;j<y+height;j++) for (int i=x;i<x+width;i++) pixel(i,j,rgb);
}
static void text(int x,int y,const char *s) {
 for (;*s;s++,x+=(int)fw) {
  const unsigned char *glyph=font+(unsigned char)*s*font_stride;
  for (unsigned j=0;j<fh;j++) for(unsigned i=0;i<fw;i++)
   if(glyph[j*((fw+7)/8)+i/8]&(0x80>>(i%8))) pixel(x+i,y+j,0xffffff);
 }
}
static void event(unsigned type,unsigned code,int value) {
 struct input_event e={.type=type,.code=code,.value=value};
 if(write(keyboard,&e,sizeof(e))!=sizeof(e)) fail("keyboard event");
}
static void send_key(unsigned code,bool with_shift) {
 if(with_shift) event(EV_KEY,KEY_LEFTSHIFT,1);
 if(control) event(EV_KEY,KEY_LEFTCTRL,1);
 if(alt) event(EV_KEY,KEY_LEFTALT,1);
 event(EV_KEY,code,1);event(EV_SYN,SYN_REPORT,0);
 event(EV_KEY,code,0);
 if(with_shift) event(EV_KEY,KEY_LEFTSHIFT,0);
 if(control) event(EV_KEY,KEY_LEFTCTRL,0);
 if(alt) event(EV_KEY,KEY_LEFTALT,0);
 event(EV_SYN,SYN_REPORT,0);control=alt=false;
}
static void draw(void) {
 rectangle(0,top,screen.xres,screen.yres-top,0x17212c);
 text(4,top+2,"D-pad move   START key   SELECT/X close");
 for(int r=0;r<5;r++) for(int c=0;c<columns(r);c++) {
  int x=c*screen.xres/columns(r),end=(c+1)*screen.xres/columns(r);
  int y=top+fh+5+r*cell;
  rectangle(x+1,y+1,end-x-2,cell-2,r==row&&c==col?0x526e8b:0x283744);
  char single[2]={0};const char *label;
  if(r<3) {
   int i=r*10+c; single[0]=page?(shift?shifted[i]:punct[i]):(shift?capital[i]:letters[i]);label=single;
  } else if(r==3) label=controls[c];
  else label=c==0?(page?"ABC":"123"):bottom[c];
  text(x+4,y+(cell-(int)fh)/2,label);
 }
 /* DRM fbdev may keep a shadow mapping. Its write operation reports damage
  * to the real scanout; changing mmap bytes alone is not a panel update. */
 size_t offset=(top+screen.yoffset)*fixed.line_length;
 size_t length=(screen.yres-top)*fixed.line_length;
 if(pwrite(fb,pixels+offset,length,(off_t)offset)!=(ssize_t)length)
  perror("flush keyboard to panel");
}
static void hide(void) {
 if(!shown) return;
 if(ioctl(pad,EVIOCGRAB,0)<0) perror("release controller");
 refresh_console();
 if(ioctl(console,TIOCSWINSZ,&original)<0) perror("restore console size");
 /* Resize asks the real console to redraw; no saved screenshot or emulation. */
 shown=false;shift=control=alt=false;
 fprintf(stderr,"Bottom keyboard closed; terminal restored to %u rows\n",original.ws_row);
}
static void show(bool login) {
 if(shown) {hide();return;}
 refresh_console();
 if(ioctl(console,TIOCGWINSZ,&original)<0) fail("console size");
 struct winsize reduced=original;
 reduced.ws_row=top/fh;
 reduced.ws_ypixel=top;
 if(ioctl(console,TIOCSWINSZ,&reduced)<0) fail("reserve keyboard space");
 if(ioctl(pad,EVIOCGRAB,1)<0) {ioctl(console,TIOCSWINSZ,&original);fail("capture controller for keyboard");}
 shown=true;row=col=page=0;
 if(!login) {control=true;send_key(KEY_L,false);}
 draw();
 fprintf(stderr,"Bottom keyboard opened on tty1; %u terminal rows, panel %ux%u\n",reduced.ws_row,screen.xres,screen.yres);
}
static void choose(void) {
 if(row<3) {int i=row*10+col;send_key(page?symbols[i]:alpha[i],shift||(page&&i>=20));}
 else if(row==3) switch(col) {
  case 0:shift=!shift;break;case 1:control=!control;break;case 2:alt=!alt;break;
  case 3:send_key(KEY_TAB,false);break;case 4:send_key(KEY_SPACE,false);break;
  case 5:send_key(KEY_BACKSPACE,false);break;case 6:send_key(KEY_ENTER,false);break;
 } else if(col==0) page=!page;
 else if(col==6) {hide();return;}
 else send_key(other[col-1],false);
 draw();
}
static void self_test(void) {
 assert(strlen(letters)==30 && strlen(capital)==30 && strlen(punct)==30 && strlen(shifted)==30);
 assert(capital[19]==':' && capital[27]=='<' && capital[29]=='?');
 assert(alpha[27]==KEY_COMMA && symbols[10]==KEY_MINUS);
 for(row=0;row<5;row++) for(col=0;col<columns(row);col++) {
  int save_row=row,save_col=col;move_selection(1,0);move_selection(-1,0);
  assert(row==save_row&&col==save_col);
 }
 row=2;col=9;move_selection(0,1);assert(row==3&&col==6);
 move_selection(0,1);assert(row==4&&col==6);
 puts("PASS: console keyboard characters, comma, modifiers and navigation bounds");
}
int main(int argc,char **argv) {
 if(argc==2 && !strcmp(argv[1],"--self-test")) {self_test();return 0;}
 if(argc!=2) {fprintf(stderr,"Usage: gadget-keyboard INPUT_GAMEPAD\n");return 2;}
 refresh_console();
 struct console_font_op op={.op=KD_FONT_OP_GET,.width=32,.height=32,.charcount=512,.data=font};
 if(ioctl(console,KDFONTOP,&op)<0)fail("read Linux console font");
 fw=op.width;fh=op.height;font_stride=((fw+7)/8)*32;
 if(fw>32||fh>32||!fw||!fh)fail("unsupported console font");
 fb=open("/dev/fb0",O_RDWR|O_CLOEXEC);if(fb<0)fail("open framebuffer");
 if(ioctl(fb,FBIOGET_VSCREENINFO,&screen)<0||ioctl(fb,FBIOGET_FSCREENINFO,&fixed)<0)fail("read framebuffer");
 if(screen.bits_per_pixel!=16&&screen.bits_per_pixel!=24&&screen.bits_per_pixel!=32) {fprintf(stderr,"Unsupported framebuffer format\n");return 1;}
 pixels=mmap(NULL,fixed.smem_len,PROT_READ|PROT_WRITE,MAP_SHARED,fb,0);if(pixels==MAP_FAILED)fail("map framebuffer");
 cell=(int)fh+8;top=(int)screen.yres-(cell*5+(int)fh+5);
 if(top<(int)screen.yres/2) {fprintf(stderr,"Console font leaves too little terminal space\n");return 1;}
 pad=open(argv[1],O_RDONLY|O_CLOEXEC);if(pad<0)fail("open controller");
 struct input_id id;if(ioctl(pad,EVIOCGID,&id)<0||id.vendor!=0x045e||id.product!=0x028e) {fprintf(stderr,"Unexpected controller\n");return 1;}
 keyboard=open("/dev/uinput",O_WRONLY|O_CLOEXEC);if(keyboard<0)fail("open uinput");
 if(ioctl(keyboard,UI_SET_EVBIT,EV_KEY)<0)fail("enable keyboard events");
 for(unsigned key=1;key<=KEY_F24;key++)if(ioctl(keyboard,UI_SET_KEYBIT,key)<0)fail("enable key");
 struct uinput_setup setup={.id={.bustype=BUS_VIRTUAL,.vendor=0xfeed,.product=0x4752},.name="Gadget framebuffer keyboard"};
 if(ioctl(keyboard,UI_DEV_SETUP,&setup)<0||ioctl(keyboard,UI_DEV_CREATE)<0)fail("create keyboard");
 struct sigaction action={.sa_handler=signal_handler};sigaction(SIGUSR1,&action,NULL);sigaction(SIGUSR2,&action,NULL);sigaction(SIGTERM,&action,NULL);sigaction(SIGINT,&action,NULL);
 int hx=0,hy=0;
 while(!stop_requested) {
  if(toggle) {bool login=login_toggle;toggle=0;show(login);}
  struct input_event e;ssize_t count=read(pad,&e,sizeof(e));
  if(count<0&&errno==EINTR)continue;
  if(count!=sizeof(e)) {perror("controller disconnected");break;}
  if(!shown)continue;
  if(e.type==EV_KEY&&e.value==1) {
   if(e.code==BTN_SELECT||e.code==BTN_NORTH||e.code==BTN_MODE)hide();
   else if(e.code==BTN_START)choose();
  }
  if(e.type==EV_ABS&&(e.code==ABS_HAT0X||e.code==ABS_HAT0Y)) {
   bool neutral=!hx&&!hy;if(e.code==ABS_HAT0X)hx=e.value;else hy=e.value;
   if(neutral&&e.value) {move_selection(e.code==ABS_HAT0X?(e.value<0?-1:1):0,e.code==ABS_HAT0Y?(e.value<0?-1:1):0);draw();}
  }
 }
 hide();ioctl(keyboard,UI_DEV_DESTROY);close(keyboard);close(pad);munmap(pixels,fixed.smem_len);close(fb);close(console);return 0;
}
