"""Event-driven Makefile target grid. Does not generate or modify Makefiles."""
import sys
sys.path.insert(0,'/usr/local/lib/fleet')
from make_targets import targets

def choose_target(dev):
    import tkinter as tk
    root=tk.Tk();root.title('System utilities');root.geometry('640x480+0+0');root.attributes('-topmost',True)
    chosen=None
    try:names=targets()
    except Exception as exc:names=[];error=str(exc)
    else:error='A/Start run · B/Flag back · D-pad choose · L/R page'
    tk.Label(root,text='MAKE • SYSTEM UTILITIES',font=('sans',18,'bold')).pack(pady=8)
    tk.Label(root,text=error,wraplength=620).pack()
    frame=tk.Frame(root);frame.pack(fill='both',expand=True,padx=8,pady=8)
    page=0;index=0;buttons=[]
    def close():root.destroy()
    def choose(name):
        nonlocal chosen
        chosen=name;root.destroy()
    def draw():
        nonlocal buttons
        for child in frame.winfo_children():child.destroy()
        buttons=[]
        for i,name in enumerate(names[page*12:page*12+12]):
            b=tk.Button(frame,text=name,wraplength=190,font=('sans',12),command=lambda n=name:choose(n),bg='#e8bf61' if i==index else '#eeeeee')
            b.grid(row=i//3,column=i%3,sticky='nsew',padx=3,pady=3);buttons.append(b)
        for col in range(3):frame.columnconfigure(col,weight=1)
        for row in range(4):frame.rowconfigure(row,weight=1)
        footer.configure(text=f'Page {page+1}/{max(1,(len(names)+11)//12)}')
    def change_page(step):
        nonlocal page,index
        page=(page+step)%max(1,(len(names)+11)//12);index=0;draw()
    footer=tk.Label(root);footer.pack()
    controls=tk.Frame(root);controls.pack(fill='x')
    for text,fn in [('Previous',lambda:change_page(-1)),('Close',close),('Next',lambda:change_page(1))]:
        tk.Button(controls,text=text,command=fn).pack(side='left',expand=True,fill='x')
    def readable(fd,mask):
        nonlocal index
        try:events=list(dev.read())
        except BlockingIOError:return
        for event in events:
            if event.type==3 and event.value and event.code in (16,17) and buttons:
                step=(-1 if event.value<0 else 1)*(3 if event.code==17 else 1)
                index=(index+step)%len(buttons);draw()
            elif event.type==1 and event.value==1:
                if event.code in (305,315) and buttons:choose(names[page*12+index]);return
                if event.code in (304,316):close();return
                if event.code in (310,311):change_page(-1 if event.code==310 else 1)
    root.bind('<Escape>',lambda _:close())
    root.createfilehandler(dev.fd,tk.READABLE,readable)
    draw();root.mainloop();return chosen
