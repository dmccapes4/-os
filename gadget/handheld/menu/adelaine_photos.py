#!/usr/bin/env python3
"""Browse Adelaine's photos and control the Pi from the Gadget launcher."""

import queue
import re
import select
import subprocess
import tempfile
import threading
import tkinter as tk
from tkinter import ttk

import gadget_gamepad as gamepad
from adelaine_link import (
    Adelaine, DEVICE, MAKE, PREVIEW_HEIGHT, PREVIEW_WIDTH,
    photo_order, preview_ppm, render_photo,
)


# Return over SSH before stopping the radio or listener carrying the request.
DEFER = ('systemd-run', '--quiet', '--collect', '--on-active=2s')
MONITOR_MS = 60_000

# Labels, remote commands, and optional arguments from the selected control.
CONTROLS = (
    ('Device status', (DEVICE, 'device-status'), ''),
    ('Find Adelaine over BLE', (), ''),
    ('SSH addresses', (*MAKE, 'ssh-addresses'), ''),
    ('Wake scheduled capture', (*MAKE, 'wake-camera'), ''),
    ('Sleep scheduled capture', (*MAKE, 'sleep-camera'), ''),
    ('Capture interval (seconds)', (*MAKE, 'interval'), '60'),
    ('Whisplay on', (*MAKE, 'screen-on'), ''),
    ('Whisplay off', (*MAKE, 'screen-off'), ''),
    ('Logitech camera LED on', ('/usr/local/sbin/adelaine-led', 'on'), ''),
    ('Logitech camera LED off', ('/usr/local/sbin/adelaine-led', 'off'), ''),
    ('Wi-Fi scan', (*MAKE, 'wifi-scan'), ''),
    ('Wi-Fi connect (saved profile)', (*MAKE, 'wifi-connect'), ''),
    ('Wi-Fi on', (*MAKE, 'wifi-start'), ''),
    ('Wi-Fi off · use USB to reconnect', (*DEFER, *MAKE, 'wifi-stop'), ''),
    ('Bluetooth scan', (*MAKE, 'ble-scan'), ''),
    ('Connect paired Bluetooth device', (*MAKE, 'ble-connect'), ''),
    ('Connect Grafo', (DEVICE, 'grafo-connect'), ''),
    ('Bluetooth on', (*MAKE, 'ble-start'), ''),
    ('Bluetooth off', (*MAKE, 'ble-stop'), ''),
    ('BLE advertising interval (ms)', (), '10000'),
    ('Stop custom BLE advertising', ('systemctl', 'stop', 'adelaine-gadget-advertising.service'), ''),
    ('USB SSH status', ('systemctl', 'show', '-p', 'ActiveState', 'adelaine-usb-ssh.service'), ''),
    ('USB SSH start', (*MAKE, 'ssh-start'), ''),
    ('USB SSH stop', (*DEFER, *MAKE, 'ssh-stop'), ''),
    ('Sleep radios · use USB to reconnect', (*DEFER, 'bash', '-c', 'rfkill block bluetooth && rfkill block wlan'), ''),
    ('Sleep radios on boot', (*MAKE, 'radios-off-at-boot'), ''),
    ('Allow radios on boot', (*MAKE, 'disable-radio-sleep-at-boot'), ''),
    ('Reboot Adelaine', (*DEFER, 'systemctl', '--no-block', 'reboot'), ''),
)
PRESETS = {
    'Capture interval (seconds)': (1, 5, 10, 30, 60, 120, 300, 600, 3600),
    'BLE advertising interval (ms)': (20, 100, 500, 1000, 5000, 10000, 10485),
}


def bounded_number(value, minimum, maximum):
    if not re.fullmatch(r'[0-9]{1,5}', value) or not minimum <= int(value) <= maximum:
        raise ValueError(f'Enter a number from {minimum} to {maximum}')
    return int(value)


def command_for(label, command, value):
    if label == 'Capture interval (seconds)':
        return (*command, f'INTERVAL={bounded_number(value, 1, 3600)}')
    if label == 'Wi-Fi connect (saved profile)' and value:
        # The value must reach the recipe as literal data, including any dollars.
        return (*command, 'WIFI_PROFILE:=' + value.replace('$', '$$'))
    if label == 'Connect paired Bluetooth device' and value:
        if not re.fullmatch(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', value):
            raise ValueError('Enter a paired Bluetooth address or leave the field blank')
        return (*command, f'BLE_PEER={value}')
    if label == 'BLE advertising interval (ms)':
        interval = bounded_number(value, 20, 10485)
        # The underlying Make target runs in the foreground. A transient service
        # lets the broadcast continue after the Gadget's SSH session ends.
        return ('bash', '-c', 'systemctl stop adelaine-gadget-advertising.service 2>/dev/null || true; '
                'exec systemd-run --quiet --collect --unit=adelaine-gadget-advertising "$@"',
                'advertise', *MAKE, 'ble-advertise-interval', f'BLE_INTERVAL_MS={interval}')
    return command


class AdelainePhotos:
    def __init__(self, root):
        self.root = root
        self.client = Adelaine()
        self.images = []
        self.current = None
        self.photo = None
        self.busy = False
        self.monitoring = False
        self.preview = None
        self.after_preview = None
        self.closed = False
        self.events = queue.Queue()
        self.preview_frames = queue.Queue(maxsize=1)
        self.gamepad = None

        root.title('Adelaine')
        root.attributes('-fullscreen', True)
        root.protocol('WM_DELETE_WINDOW', self.exit)
        root.bind('<Escape>', self.close)
        root.bind('<a>', lambda event: self.shortcut(event, self.close))
        root.bind('<Tab>', self.switch_page)
        root.bind('<Up>', lambda event: self.arrow(-1, event))
        root.bind('<Down>', lambda event: self.arrow(1, event))
        root.bind('<Left>', lambda event: self.shortcut(event, lambda: self.adjust(-1)))
        root.bind('<Right>', lambda event: self.shortcut(event, lambda: self.adjust(1)))
        root.bind('<Return>', lambda _: self.activate())
        root.bind('<b>', lambda event: self.shortcut(event, self.activate))
        root.bind('<x>', lambda event: self.shortcut(event, self.capture))
        root.bind('<s>', lambda event: self.shortcut(event, self.browse_media))
        root.bind('<p>', lambda event: self.shortcut(event, self.toggle_preview))

        tabs = ttk.Frame(root, padding=(6, 5))
        tabs.pack(fill='x')
        for label, action in (('Menu', lambda: self.show_page('menu')),
                              ('Browse', self.browse_media), ('Latest', self.latest),
                              ('Preview', self.toggle_preview), ('Back', self.close)):
            ttk.Button(tabs, text=label, command=action, width=9).pack(side='left', padx=2)

        self.body = ttk.Frame(root, padding=(7, 0))
        self.body.pack(fill='both', expand=True)
        self.menu_page = ttk.Frame(self.body, padding=(14, 8))
        self.menu_actions = (
            ('capture', self.capture), ('set-interval', self.open_interval),
            ('browse-media', self.browse_media), ('download', self.download),
            ('latest', self.latest), ('controls', lambda: self.show_page('controls')),
        )
        ttk.Label(self.menu_page, text='Adelaine', font=('TkDefaultFont', 20, 'bold')).pack(anchor='w')
        self.menu = tk.Listbox(self.menu_page, height=len(self.menu_actions),
                               exportselection=False, font=('TkDefaultFont', 18), activestyle='none')
        for label, _ in self.menu_actions:
            self.menu.insert(tk.END, label)
        self.menu.selection_set(0)
        self.menu.pack(fill='both', expand=True, pady=(8, 0))
        self.menu.bind('<Double-Button-1>', lambda _: self.activate())

        self.interval_page = ttk.Frame(self.body, padding=(14, 12))
        ttk.Label(self.interval_page, text='Capture interval (seconds)',
                  font=('TkDefaultFont', 16, 'bold')).pack(anchor='w')
        self.interval_value = tk.StringVar()
        self.interval_entry = ttk.Entry(self.interval_page, textvariable=self.interval_value, width=10)
        self.interval_entry.pack(anchor='w', pady=10)
        ttk.Button(self.interval_page, text='Apply', command=self.apply_interval).pack(anchor='w')

        self.photo_page = ttk.Frame(self.body)
        self.control_page = ttk.Frame(self.body)
        self.gallery = self.list_pane(self.photo_page, width=20)
        self.gallery.bind('<<ListboxSelect>>', lambda _: self.open_selected())
        self.viewer = tk.Label(self.photo_page, bg='black', fg='white', text='Loading photos…')
        self.viewer.pack(side='left', fill='both', expand=True)

        self.controls = self.list_pane(self.control_page, width=32)
        self.controls.bind('<<ListboxSelect>>', lambda _: self.control_selection())
        for label, _, _ in CONTROLS:
            self.controls.insert(tk.END, label)
        self.controls.selection_set(0)
        right = ttk.Frame(self.control_page, padding=(8, 0, 0, 0))
        right.pack(side='left', fill='both', expand=True)
        self.argument = tk.StringVar()
        self.prompt = ttk.Label(right, wraplength=270)
        self.prompt.pack(anchor='w', pady=4)
        self.entry = ttk.Entry(right, textvariable=self.argument)
        self.entry.pack(fill='x')
        ttk.Button(right, text='Run selected control', command=self.activate_control).pack(anchor='w', pady=5)
        self.output = tk.Text(right, height=12, width=26, wrap='word', state='disabled')
        output_scroll = ttk.Scrollbar(right, orient='vertical', command=self.output.yview)
        self.output.configure(yscrollcommand=output_scroll.set)
        output_scroll.pack(side='right', fill='y')
        self.output.pack(fill='both', expand=True)
        self.control_selection()
        for listing in (self.menu, self.gallery, self.controls):
            for key, delta in (('Up', -1), ('Down', 1)):
                listing.bind(f'<{key}>', lambda event, step=delta: self.arrow(step, event))

        self.status = tk.StringVar()
        ttk.Label(root, textvariable=self.status, wraplength=620, padding=(8, 3)).pack(fill='x')
        self.pages = {
            'menu': (self.menu_page, self.menu, '↑/↓ select · B open · A exit'),
            'photos': (self.photo_page, self.gallery, '↑/↓ browse · Select monitor · A menu'),
            'interval': (self.interval_page, self.interval_page, '←/→ presets · B apply · A menu'),
            'controls': (self.control_page, self.controls, '↑/↓ select · B run · A menu'),
        }
        self.show_page('menu')
        self.attach_gamepad()
        root.after(40, self.poll)
        root.after(MONITOR_MS, self.monitor_latest)

    @staticmethod
    def list_pane(parent, width):
        pane = ttk.Frame(parent)
        pane.pack(side='left', fill='y')
        listing = tk.Listbox(pane, width=width, exportselection=False)
        scroll = ttk.Scrollbar(pane, orient='vertical', command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        listing.pack(side='left', fill='y')
        scroll.pack(side='left', fill='y')
        return listing

    def show_page(self, page):
        if self.preview is not None and page != 'photos':
            self.stop_preview(lambda: self.show_page(page))
            return
        if page != 'photos':
            self.monitoring = False
        self.page = page
        for pane, _, _ in self.pages.values():
            pane.pack_forget()
        pane, focus, hint = self.pages[page]
        pane.pack(fill='both', expand=True)
        focus.focus_set()
        self.status.set(hint)

    def switch_page(self, _=None):
        if self.page == 'photos':
            self.monitoring = not self.monitoring
            self.status.set('Monitoring latest photo · Select to pause' if self.monitoring
                            else 'Monitor paused · Select to resume')
            if self.monitoring:
                self.check_latest()
        else:
            self.show_page('controls' if self.page == 'menu' else 'menu')
        return 'break'

    def monitor_latest(self):
        self.check_latest()
        self.root.after(MONITOR_MS, self.monitor_latest)

    def check_latest(self):
        if self.page != 'photos' or not self.monitoring or self.busy or self.preview is not None:
            return
        current = self.current
        size = self.photo_box()

        def load():
            name = self.client.latest_name()
            if name == current:
                return None
            return name, render_photo(self.client.fetch(name), *size)

        def finish(result):
            if not self.monitoring or self.page != 'photos':
                return
            if result is None:
                self.status.set(f'{current} · Monitoring · Select to pause')
            else:
                self.show_view_result(result)

        self.run_job('Checking Adelaine’s latest photo…', load, finish)

    def shortcut(self, event, action):
        if event.widget not in (self.entry, self.interval_entry):
            action()
            return 'break'

    def arrow(self, delta, event):
        if event.widget not in (self.entry, self.interval_entry):
            self.move(delta)
            return 'break'

    def move(self, delta):
        if self.page == 'interval' or (self.page == 'photos' and (self.busy or self.preview is not None)):
            return
        _, listing, _ = self.pages[self.page]
        if not listing.size():
            return
        selected = listing.curselection()
        index = max(0, min(listing.size() - 1, (selected[0] if selected else 0) + delta))
        listing.selection_clear(0, tk.END)
        listing.selection_set(index)
        listing.see(index)
        if self.page == 'photos':
            self.open_selected()
        elif self.page == 'controls':
            self.control_selection()

    def adjust(self, delta):
        if self.page in ('menu', 'photos'):
            self.move(delta)
            return
        if self.page == 'interval':
            value = self.interval_value
            presets = PRESETS['Capture interval (seconds)']
        else:
            selected = self.controls.curselection()
            presets = PRESETS.get(CONTROLS[selected[0]][0]) if selected else None
            value = self.argument
        if presets:
            text = value.get()
            current = int(text) if re.fullmatch(r'[0-9]{1,5}', text) else presets[0]
            index = min(range(len(presets)), key=lambda position: abs(presets[position] - current))
            value.set(str(presets[max(0, min(len(presets) - 1, index + delta))]))

    def run_job(self, message, work, finish):
        if self.busy or self.preview is not None:
            self.status.set('Wait for the current operation or close preview')
            return
        self.busy = True
        self.status.set(message)

        def worker():
            try:
                value = work()
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                self.events.put((self.show_error, str(exc)))
            else:
                self.events.put((finish, value))

        threading.Thread(target=worker, daemon=True).start()

    def show_error(self, message):
        self.status.set(message.splitlines()[0][:145] if message else 'Adelaine operation failed')
        if self.page == 'controls':
            self.set_output(message)

    def set_output(self, message):
        self.output.configure(state='normal')
        self.output.delete('1.0', 'end')
        self.output.insert('1.0', message)
        self.output.configure(state='disabled')

    def update_gallery(self, names, selected):
        self.images = sorted(names, key=photo_order, reverse=True)
        self.gallery.delete(0, tk.END)
        for name in self.images:
            self.gallery.insert(tk.END, name.removeprefix('onn/Photo/'))
        if selected in self.images:
            index = self.images.index(selected)
            self.gallery.selection_set(index)
            self.gallery.see(index)

    def photo_box(self):
        self.root.update_idletasks()
        return (max(200, self.viewer.winfo_width()), max(160, self.viewer.winfo_height()))

    def browse_media(self):
        self.monitoring = False
        self.show_page('photos')
        self.refresh()

    def refresh(self):
        if self.preview is not None:
            self.stop_preview(self.refresh)
            return
        size = self.photo_box()

        def load():
            names = self.client.local_photos()
            remote_names = set()
            error = ''
            try:
                remote_names = self.client.photos()
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                error = str(exc).splitlines()[0]
            names.update(remote_names)
            if not names:
                return names, self.current, None, error or 'No photos on Adelaine'
            selected = max(remote_names or names, key=photo_order)
            path = self.client.fetch(selected, refresh=selected in remote_names)
            return names, selected, render_photo(path, *size), error

        self.run_job('Loading photo library…', load, self.finish_refresh)

    def finish_refresh(self, result):
        names, selected, image, error = result
        self.update_gallery(names, selected)
        if image is not None:
            self.display_photo(selected, image)
        if error:
            self.status.set(error[:145])
            if self.photo is None:
                self.viewer.config(text='No photos available\nPress Refresh to retry')

    def activate(self):
        if self.page == 'menu':
            selected = self.menu.curselection()
            if selected:
                self.menu_actions[selected[0]][1]()
        elif self.page == 'photos':
            self.open_selected()
        elif self.page == 'interval':
            self.apply_interval()
        else:
            self.activate_control()
        return 'break'

    def open_selected(self):
        index = self.gallery.curselection()
        if not index or self.preview is not None or self.busy:
            return
        name = self.images[index[0]]
        if name == self.current and self.photo is not None:
            return
        size = self.photo_box()
        self.run_job(f'Loading {name}…', lambda: render_photo(self.client.fetch(name), *size),
                     lambda image: self.display_photo(name, image))

    def display_photo(self, name, image):
        self.current = name
        if name in self.images:
            index = self.images.index(name)
            self.gallery.selection_clear(0, tk.END)
            self.gallery.selection_set(index)
            self.gallery.see(index)
        self.photo = tk.PhotoImage(data=image, format='PPM')
        self.viewer.config(image=self.photo, text='')
        pixels = image.split(b'\n', 3)[-1][::97]
        warning = ' · Nearly black frame' if pixels and sum(pixels) < 8 * len(pixels) else ''
        hint = 'Monitoring · Select to pause' if self.monitoring else 'Select monitor · A menu'
        self.status.set(f'{name}{warning} · {hint}')

    def capture(self):
        self.monitoring = False
        self.view_action('Capturing a JPG on Adelaine…', self.client.capture)

    def latest(self):
        self.monitoring = True
        self.view_action('Loading Adelaine’s latest photo…', self.client.latest)

    def view_action(self, message, action):
        if self.preview is not None:
            self.stop_preview(lambda: self.view_action(message, action))
            return
        if self.busy:
            self.status.set('Wait for the current operation')
            return
        self.show_page('photos')
        size = self.photo_box()

        def take():
            name, path = action()
            return name, render_photo(path, *size)

        self.run_job(message, take, self.show_view_result)

    def show_view_result(self, result):
        name, image = result
        self.update_gallery({*self.images, name}, name)
        self.display_photo(name, image)

    def open_interval(self):
        if self.busy:
            self.status.set('Wait for the current operation')
            return
        self.show_page('interval')
        self.interval_value.set('')

        def show(seconds):
            if self.page == 'interval':
                self.interval_value.set(str(seconds))
                self.status.set('←/→ presets · Type a value or press B to apply')

        self.run_job('Reading the current capture interval…', self.client.interval, show)

    def apply_interval(self):
        try:
            seconds = bounded_number(self.interval_value.get().strip(), 1, 3600)
        except ValueError as exc:
            self.show_error(str(exc))
            return

        def show(applied):
            self.interval_value.set(str(applied))
            self.status.set(f'Capture interval set to {applied} seconds · A menu')

        self.run_job('Setting Adelaine’s capture interval…', lambda: self.client.set_interval(seconds), show)

    def download(self):
        self.run_job('Downloading the Adelaine archive…', self.client.download,
                     lambda count: self.status.set(f'Copied {count} media files to {self.client.store}'))

    def control_selection(self):
        index = self.controls.curselection()
        if not index:
            return
        label, _, default = CONTROLS[index[0]]
        can_edit = bool(default) or label.startswith(('Wi-Fi connect', 'Connect paired'))
        self.argument.set(default)
        self.entry.configure(state='normal' if can_edit else 'disabled')
        tip = ' · ←/→ presets' if default else ' · blank uses saved default' if can_edit else ''
        self.prompt.config(text=label + tip)

    def activate_control(self):
        index = self.controls.curselection()
        if not index:
            return
        label, command, _ = CONTROLS[index[0]]
        try:
            args = command_for(label, command, self.argument.get().strip())
        except ValueError as exc:
            self.show_error(str(exc))
            return

        def execute():
            if label == 'Find Adelaine over BLE':
                return self.client.find_over_ble()
            return self.client.remote(*args, timeout=75).decode(errors='replace').strip()

        def show(response):
            self.set_output(response or 'Completed')
            self.status.set(label)

        self.run_job(label + '…', execute, show)

    def toggle_preview(self):
        if self.preview is not None:
            self.stop_preview(self.open_selected)
            return
        if self.busy:
            return
        self.show_page('photos')
        self.status.set('Starting preview · Preview or A to close')
        stop = threading.Event()
        self.preview = stop

        def watch():
            error = ''
            try:
                with tempfile.TemporaryFile() as log, self.client.start_preview(log) as process:
                    try:
                        size = PREVIEW_WIDTH * PREVIEW_HEIGHT * 2
                        frame = bytearray()
                        while not stop.is_set():
                            if not select.select([process.stdout], [], [], 0.25)[0]:
                                continue
                            chunk = process.stdout.read1(size - len(frame))
                            if not chunk:
                                break
                            frame.extend(chunk)
                            if len(frame) != size:
                                continue
                            try:
                                self.preview_frames.put_nowait((stop, preview_ppm(frame)))
                            except queue.Full:
                                pass
                            frame.clear()
                    finally:
                        if process.poll() is None:
                            process.terminate()
                        try:
                            process.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
                    log.seek(0)
                    error = log.read(2048).decode(errors='replace').strip()
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                error = str(exc)
            self.events.put((self.finish_preview, (stop, error)))

        threading.Thread(target=watch, daemon=True).start()

    def finish_preview(self, result):
        stop, error = result
        if self.preview is stop:
            self.preview = None
            followup, self.after_preview = self.after_preview, None
            self.current = None
            if followup is not None:
                followup()
            elif not stop.is_set():
                self.show_error(error or 'Preview ended')

    def stop_preview(self, followup=None):
        if self.preview is not None:
            self.after_preview = followup
            self.preview.set()

    def attach_gamepad(self):
        self.gamepad = gamepad.find_gamepad()

    def read_gamepad(self):
        codes = gamepad
        try:
            for event in self.gamepad.read():
                if event.type == codes.EV_ABS and event.code in (codes.ABS_HAT0X, codes.ABS_HAT0Y):
                    if event.value:
                        (self.adjust if event.code == codes.ABS_HAT0X else self.move)(event.value)
                if event.type != codes.EV_KEY or event.value != 1:
                    continue
                if event.code == codes.BTN_EAST:
                    exiting = self.page == 'menu'
                    self.close()
                    return not exiting
                actions = {codes.BTN_SOUTH: self.activate, codes.BTN_NORTH: self.capture,
                           codes.BTN_WEST: self.toggle_preview, codes.BTN_START: self.browse_media,
                           codes.BTN_SELECT: self.switch_page, codes.BTN_TL: lambda: self.adjust(-1),
                           codes.BTN_TR: lambda: self.adjust(1)}
                if action := actions.get(event.code):
                    action()
        except BlockingIOError:
            pass
        except OSError:
            self.gamepad.close()
            self.gamepad = None
        return True

    def poll(self):
        while not self.events.empty():
            finish, value = self.events.get_nowait()
            if finish != self.finish_preview:
                self.busy = False
            finish(value)
            if self.closed:
                return
        if not self.preview_frames.empty():
            token, frame = self.preview_frames.get_nowait()
            if token is self.preview:
                self.photo = tk.PhotoImage(data=frame, format='PPM')
                self.viewer.config(image=self.photo, text='')
                self.status.set('Live preview · Y or Preview to return')
        if self.gamepad is None or self.read_gamepad():
            self.root.after(40, self.poll)

    def close(self, _=None):
        if self.preview is not None:
            self.stop_preview(lambda: self.show_page('menu'))
        elif self.page == 'menu':
            self.exit()
        else:
            self.show_page('menu')
        return 'break'

    def exit(self):
        if self.preview is not None:
            self.stop_preview(self.destroy)
        else:
            self.destroy()

    def destroy(self):
        self.closed = True
        if self.gamepad is not None:
            self.gamepad.close()
            self.gamepad = None
        self.root.destroy()


if __name__ == '__main__':
    app_root = tk.Tk()
    AdelainePhotos(app_root)
    app_root.mainloop()
