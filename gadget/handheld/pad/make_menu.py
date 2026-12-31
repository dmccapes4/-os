"""Event-driven Makefile target picker, grouped into FLEET / KALI / SYSTEM.

Two screens:
 1. A three-item category picker (FLEET, KALI, SYSTEM). D-pad up/down chooses,
    A/Start opens it, B/Flag closes.
 2. A paginated 3x4 grid of that category's targets. D-pad navigates,
    L/R flips pages, A/Start runs, B/Flag goes back to the category list.
"""
import sys
sys.path.insert(0, '/usr/local/lib/fleet')
from make_targets import categorized, CATEGORIES

PAGE_ROWS, PAGE_COLS = 4, 3
PAGE_SIZE = PAGE_ROWS * PAGE_COLS


def choose_target(dev):
    import tkinter as tk
    root = tk.Tk()
    root.title('Actions'); root.geometry('640x480+0+0'); root.attributes('-topmost', True)

    try:
        groups = categorized()
        error = 'A/Start run · B/Flag back · D-pad choose · L/R page'
    except Exception as exc:
        groups = {c: [] for c in CATEGORIES}
        error = str(exc)

    state = {'view': 'category', 'cat_idx': 0, 'cat': None, 'page': 0, 'tile_idx': 0, 'chosen': None}

    tk.Label(root, text='GADGET • ACTION DECK', font=('sans', 18, 'bold')).pack(pady=8)
    status = tk.Label(root, text=error, wraplength=620)
    status.pack()
    body = tk.Frame(root); body.pack(fill='both', expand=True, padx=8, pady=8)
    footer = tk.Label(root); footer.pack()

    def close():
        root.destroy()

    def run(name):
        state['chosen'] = name
        root.destroy()

    def names():
        return groups.get(state['cat'], [])

    def pages():
        return max(1, (len(names()) + PAGE_SIZE - 1) // PAGE_SIZE)

    def draw_categories():
        for child in body.winfo_children():
            child.destroy()
        for i, cat in enumerate(CATEGORIES):
            count = len(groups.get(cat, []))
            label = f'{cat}  ({count})'
            bg = '#e8bf61' if i == state['cat_idx'] else '#eeeeee'
            b = tk.Button(body, text=label, font=('sans', 20, 'bold'), bg=bg,
                          command=lambda c=cat: enter_category(c))
            b.pack(fill='both', expand=True, padx=3, pady=6)
        footer.configure(text='FLEET = our devices · KALI = network tools · SYSTEM = this device')

    def draw_targets():
        for child in body.winfo_children():
            child.destroy()
        ns = names()
        if not ns:
            tk.Label(body, text=f'(No targets in {state["cat"]} yet)',
                     font=('sans', 14)).pack(expand=True)
            footer.configure(text=f'{state["cat"]}  –  B/Flag to go back')
            return
        start = state['page'] * PAGE_SIZE
        page_items = ns[start:start + PAGE_SIZE]
        for i, name in enumerate(page_items):
            bg = '#e8bf61' if i == state['tile_idx'] else '#eeeeee'
            b = tk.Button(body, text=name, wraplength=190, font=('sans', 12),
                          bg=bg, command=lambda n=name: run(n))
            b.grid(row=i // PAGE_COLS, column=i % PAGE_COLS,
                   sticky='nsew', padx=3, pady=3)
        for col in range(PAGE_COLS):
            body.columnconfigure(col, weight=1)
        for row in range(PAGE_ROWS):
            body.rowconfigure(row, weight=1)
        footer.configure(text=f'{state["cat"]}  –  Page {state["page"]+1}/{pages()}  –  B/Flag back')

    def enter_category(cat):
        state['view'] = 'targets'
        state['cat'] = cat
        state['page'] = 0
        state['tile_idx'] = 0
        draw_targets()

    def back_to_categories():
        state['view'] = 'category'
        draw_categories()

    def change_page(step):
        if state['view'] != 'targets':
            return
        state['page'] = (state['page'] + step) % pages()
        state['tile_idx'] = 0
        draw_targets()

    def move_tile(step):
        ns = names()
        if not ns:
            return
        page_len = min(PAGE_SIZE, len(ns) - state['page'] * PAGE_SIZE)
        state['tile_idx'] = (state['tile_idx'] + step) % page_len
        draw_targets()

    def move_category(step):
        state['cat_idx'] = (state['cat_idx'] + step) % len(CATEGORIES)
        draw_categories()

    def activate():
        if state['view'] == 'category':
            enter_category(CATEGORIES[state['cat_idx']])
        else:
            ns = names()
            if ns:
                run(ns[state['page'] * PAGE_SIZE + state['tile_idx']])

    def back():
        if state['view'] == 'targets':
            back_to_categories()
        else:
            close()

    def readable(fd, mask):
        try:
            events = list(dev.read())
        except BlockingIOError:
            return
        for event in events:
            # D-pad axes
            if event.type == 3 and event.value and event.code in (16, 17):
                step = (-1 if event.value < 0 else 1)
                if state['view'] == 'category':
                    if event.code == 17:
                        move_category(step)
                else:
                    if event.code == 17:
                        move_tile(step * PAGE_COLS)
                    else:
                        move_tile(step)
            # Buttons
            elif event.type == 1 and event.value == 1:
                if event.code in (305, 315):     # A / Start → activate
                    activate()
                    if state['chosen'] is not None:
                        return
                elif event.code in (304, 316):   # B / Flag → back / close
                    back()
                    return
                elif event.code == 310:          # L shoulder
                    change_page(-1)
                elif event.code == 311:          # R shoulder
                    change_page(1)

    root.bind('<Escape>', lambda _: close())
    root.bind('<Return>', lambda _: activate())
    root.bind('<BackSpace>', lambda _: back())
    root.bind('<Up>', lambda _: move_category(-1) if state['view'] == 'category' else move_tile(-PAGE_COLS))
    root.bind('<Down>', lambda _: move_category(1) if state['view'] == 'category' else move_tile(PAGE_COLS))
    root.bind('<Left>', lambda _: move_tile(-1) if state['view'] == 'targets' else None)
    root.bind('<Right>', lambda _: move_tile(1) if state['view'] == 'targets' else None)
    root.createfilehandler(dev.fd, tk.READABLE, readable)

    draw_categories()
    root.mainloop()
    return state['chosen']
