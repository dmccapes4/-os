"""Tk terminal input: event-driven D-pad keyboard, no animation or history."""
from types import SimpleNamespace
import string


def run_terminal_popup(dev):
    import tkinter as tk
    root = tk.Tk()
    root.title('Terminal keyboard')
    root.overrideredirect(True)
    root.geometry('640x206+0+274')
    root.attributes('-topmost', True)
    result = SimpleNamespace(submitted=False, text='', mode='grid', exit_app=False)
    closed = False
    entry = tk.Entry(root, font=('sans', 15))
    entry.pack(fill='x', padx=4, pady=4)
    entry.focus_set()
    tk.Label(root, text='A type · B erase/back · X shift/symbols · Start Enter · Flag close').pack()
    frame = tk.Frame(root)
    frame.pack(fill='both', expand=True)
    lower = ['1234567890', 'qwertyuiop', "asdfghjkl'", 'zxcvbnm-.,']
    upper = ['!@#$%^&*()', 'QWERTYUIOP', 'ASDFGHJKL"', 'ZXCVBNM_/?']
    symbols = [(string.punctuation + ' ' * 40)[i:i+10] for i in range(0,40,10)]
    layer = 0
    row, col = 2, 3
    widgets = []
    def submit(*_):
        result.submitted = True
        result.text = entry.get()
        root.destroy()
    def cancel(*_):
        nonlocal closed
        closed = True
        root.destroy()
    def special(name):
        result.special = name
        result.submitted = True
        root.destroy()
    def erase():
        pos = entry.index('insert')
        if pos:
            entry.delete(pos-1)
    def paste():
        try:
            entry.insert('insert', root.clipboard_get())
        except tk.TclError:
            pass
    def highlight():
        for r, line in enumerate(widgets):
            for c, button in enumerate(line):
                button.configure(relief='sunken' if (r,c)==(row,col) else 'raised',
                                 bg='#efc05a' if (r,c)==(row,col) else '#eeeeee')
    def shift():
        nonlocal layer
        layer = (layer+1) % 3
        build()
    def build():
        widgets.clear()
        for child in frame.winfo_children(): child.destroy()
        for r, line in enumerate((lower,upper,symbols)[layer]):
            buttons=[]
            for c, char in enumerate(line):
                button=tk.Button(frame,text=char or ' ',takefocus=False,
                                 command=lambda ch=char:entry.insert('insert',ch))
                button.grid(row=r,column=c,sticky='nsew');buttons.append(button)
            widgets.append(buttons)
        actions=[('Shift',shift),('Space',lambda:entry.insert('insert',' ')),
                 ('Tab',lambda:special('Tab')),('Erase',erase),
                 ('Paste',paste),('Enter',submit),('Ctrl+C',lambda:special('Ctrl+C')),('Close',cancel)]
        buttons=[]
        for c,(label,action) in enumerate(actions):
            button=tk.Button(frame,text=label,command=action,takefocus=False)
            button.grid(row=4,column=c,sticky='nsew');buttons.append(button)
        widgets.append(buttons)
        for c in range(10): frame.columnconfigure(c,weight=1)
        for r in range(5): frame.rowconfigure(r,weight=1)
        highlight()
    def readable(fd, mask):
        nonlocal row,col
        try: events=list(dev.read())
        except BlockingIOError: return
        for event in events:
            if event.type==3 and event.value and event.code in (16,17):
                step=-1 if event.value<0 else 1
                if event.code==17:
                    row=(row+step)%len(widgets);col=min(col,len(widgets[row])-1)
                else: col=(col+step)%len(widgets[row])
                highlight()
            elif event.type==1 and event.value==1:
                if event.code==305:
                    widgets[row][col].invoke()
                    if result.submitted or closed: return
                elif event.code==304:
                    if entry.get(): erase()
                    else: cancel();return
                elif event.code==307: shift()
                elif event.code==308: entry.insert('insert',' ')
                elif event.code==315: submit();return
                elif event.code in (314,316): cancel();return
    build()
    root.bind('<Return>',submit)
    root.bind('<Escape>',cancel)
    root.createfilehandler(dev.fd,tk.READABLE,readable)
    root.mainloop()
    return result
