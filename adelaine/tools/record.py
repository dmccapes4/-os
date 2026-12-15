#!/usr/bin/env python3
"""Continuous hardware H.264 capture; publish closed clips and bound SD usage.

Only this application's named video files are eligible for retention deletion.
The open segment stays in spool; interrupted files are explicitly labelled.
No network connection is needed to record. No third-party Python dependencies.
"""
import csv
import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid

RUN = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{12}')
PART = re.compile(r'clip-\d{6,}\.mkv')
CLIP = re.compile(r'\d{8}T\d{6}Z-[0-9a-f]{12}-clip-\d{6,}\.mkv')
EVENT_DAY = re.compile(r'\d{4}-\d{2}-\d{2}\.jsonl')


class MotionDetector:
    """Small grayscale frame differencer; compensates uniform brightness changes."""
    def __init__(self, config, emit):
        self.config, self.emit = config, emit
        self.previous = None
        self.active = False
        self.streak = 0
        self.last_motion = 0
        self.fraction = 0.0
        self.frames = 0

    def update(self, frame, elapsed):
        self.frames += 1
        previous, self.previous = self.previous, frame
        if previous is None:
            return
        if len(previous) != len(frame) or not frame:
            raise ValueError('Motion frame size changed')
        shift = (sum(frame) - sum(previous)) / len(frame)
        changed = sum(abs(a - b - shift) >= self.config['motion_pixel_delta']
                      for a, b in zip(frame, previous))
        self.fraction = changed / len(frame)
        if self.fraction >= self.config['motion_changed_fraction']:
            self.streak += 1
            self.last_motion = elapsed
            if not self.active and self.streak >= self.config['motion_confirm_frames']:
                self.active = True
                self.emit('motion_start', elapsed, self.fraction)
        else:
            self.streak = 0
        if self.active and elapsed - self.last_motion >= self.config['motion_quiet_seconds']:
            self.active = False
            self.emit('motion_end', elapsed, self.fraction)


def regular(path):
    return path.is_file() and not path.is_symlink()


def managed(root):
    closed = []
    active_bytes = 0
    for folder in ('clips', 'interrupted'):
        for p in (root / folder).iterdir():
            if CLIP.fullmatch(p.name) and regular(p):
                st = p.stat()
                closed.append((st.st_mtime_ns, p, st.st_size))
    for run in (root / 'spool').iterdir():
        if RUN.fullmatch(run.name) and run.is_dir() and not run.is_symlink():
            active_bytes += sum(p.stat().st_size for p in run.iterdir()
                                if PART.fullmatch(p.name) and regular(p))
    events = root / 'events'
    if events.is_dir():
        active_bytes += sum(p.stat().st_size for p in events.iterdir()
                            if EVENT_DAY.fullmatch(p.name) and regular(p))
    return sorted(closed), active_bytes


def prune(root, config, free_bytes=None):
    """Delete oldest published/interrupted videos only. Return an audit summary."""
    closed, active = managed(root)
    events = root / 'events'
    today = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
    oldest = datetime.datetime.fromtimestamp(closed[0][0] / 1e9, datetime.timezone.utc).strftime('%Y-%m-%d') if closed else today
    if events.is_dir():
        for p in events.iterdir():
            if EVENT_DAY.fullmatch(p.name) and p.name[:10] < min(oldest, today) and regular(p):
                active -= p.stat().st_size
                p.unlink()
    total = active + sum(s for _, _, s in closed)
    free = (free_bytes or (lambda: shutil.disk_usage(root).free))
    needs_space = total > config['max_bytes'] or free() < config['reserve_bytes']
    removed = []
    if needs_space:
        target = max(0, config['max_bytes'] - config['headroom_bytes'])
        for _, path, size in closed:
            if total <= target and free() >= config['reserve_bytes'] + config['headroom_bytes']:
                break
            # Never follow a substituted link or delete an open spool file.
            if not regular(path):
                continue
            path.unlink()
            total -= size
            removed.append(path.name)
            print('Retention removed ' + path.name, flush=True)
    if total > config['max_bytes'] or free() < config['reserve_bytes']:
        raise RuntimeError('Storage reserve unavailable; stop capture rather than fill Linux filesystem')
    return {'managed_bytes': total, 'free_bytes': free(), 'deleted_clips': len(removed)}


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def move_clip(source, dest):
    if dest.exists():
        raise RuntimeError('Refusing to overwrite ' + str(dest))
    with source.open('rb') as stream:
        os.fsync(stream.fileno())
    source.rename(dest)
    sync_dir(dest.parent)


def publish(root, run):
    index = run / 'closed.csv'
    if not regular(index):
        return 0
    text = index.read_text(errors='replace')
    # Ignore a partially written last CSV line; retry on the next iteration.
    lines = text[:text.rfind('\n') + 1].splitlines()
    count = 0
    for row in csv.reader(lines):
        if len(row) != 3:
            continue
        name = Path(row[0]).name
        source = run / name
        if PART.fullmatch(name) and regular(source):
            move_clip(source, root / 'clips' / (run.name + '-' + name))
            count += 1
    return count


def recover(root):
    """Closed CSV entries remain normal clips; unknown crash tails are labelled."""
    for run in (root / 'spool').iterdir():
        if not RUN.fullmatch(run.name) or run.is_symlink() or not run.is_dir():
            continue
        publish(root, run)
        for p in run.iterdir():
            if PART.fullmatch(p.name) and regular(p):
                move_clip(p, root / 'interrupted' / (run.name + '-' + p.name))
        index = run / 'closed.csv'
        if regular(index):
            index.unlink()
        if not any(run.iterdir()):
            run.rmdir()


def command(config, run, motion_fd=None):
    args = ['/usr/bin/ffmpeg', '-hide_banner', '-nostdin', '-nostats', '-loglevel', 'warning',
            '-progress', 'pipe:1', '-stats_period', '5',
            '-thread_queue_size', '16', '-f', 'v4l2', '-input_format', 'mjpeg',
            '-framerate', str(config.get('input_fps', config['fps'])), '-video_size', config['size'],
            '-i', config['device']]
    if motion_fd is None:
        args += ['-vf', f"fps={config['fps']},format=yuv420p"]
    else:
        graph = (f"[0:v]split=2[recsrc][motionsrc];[recsrc]fps={config['fps']},format=yuv420p[record];"
                 f"[motionsrc]fps={config['motion_fps']},scale={config['motion_width']}:{config['motion_height']}:flags=fast_bilinear,format=gray[motion]")
        args += ['-filter_complex', graph, '-map', '[record]']
    args += ['-an',
            '-c:v', 'h264_v4l2m2m', '-b:v', str(config['bitrate']),
            '-g', str(max(1, int(config['fps'] * 10))), '-fps_mode', 'cfr',
            '-f', 'segment', '-segment_format', 'matroska',
            '-segment_time', str(config['segment_seconds']), '-reset_timestamps', '1',
            '-segment_list', str(run / 'closed.csv'), '-segment_list_type', 'csv',
            '-segment_list_size', '3', '-segment_list_flags', '+live', str(run / 'clip-%06d.mkv')]
    if motion_fd is not None:
        args += ['-map', '[motion]', '-an', '-c:v', 'rawvideo', '-pix_fmt', 'gray',
                 '-threads:v', '1', '-f', 'rawvideo', f'pipe:{motion_fd}']
    return args


def stop_child(child):
    if child.poll() is None:
        child.send_signal(signal.SIGINT)
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


def main():
    config = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else '/etc/adelaine-camera.json').read_text())
    assert 0 < config['headroom_bytes'] < config['reserve_bytes'] < config['max_bytes']
    assert 5 <= config['segment_seconds'] <= 300
    root = Path(config['root'])
    assert root.is_absolute() and root.is_dir() and not root.is_symlink()
    os.umask(0o027)
    for folder in ('clips', 'spool', 'interrupted', 'events'):
        path = root / folder
        path.mkdir(mode=0o750, exist_ok=True)
        assert path.is_dir() and not path.is_symlink()
    with (root / '.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recover(root)
        storage = prune(root, config)
        name = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:12]
        run = root / 'spool' / name
        run.mkdir(mode=0o750)
        stopping = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stopping.set())
        signal.signal(signal.SIGINT, lambda *_: stopping.set())
        progress = {'frame': 0, 'last_frame_monotonic': time.monotonic()}
        motion_error = []

        def emit_motion(kind, elapsed, fraction):
            utc = datetime.datetime.now(datetime.timezone.utc)
            clip = f"{name}-clip-{int(elapsed // config['segment_seconds']):06d}.mkv"
            event = {'utc': utc.isoformat(), 'event': kind, 'run': name,
                     'elapsed_seconds': round(elapsed, 3), 'changed_fraction': round(fraction, 4),
                     'clip': clip, 'clip_offset_seconds': round(elapsed % config['segment_seconds'], 3)}
            path = root / 'events' / (utc.strftime('%Y-%m-%d') + '.jsonl')
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o640)
            try:
                os.write(fd, (json.dumps(event) + '\n').encode())
                os.fsync(fd)
            finally:
                os.close(fd)
            print(f"{kind}: {clip} +{event['clip_offset_seconds']}s", flush=True)

        detector = MotionDetector(config, emit_motion)
        motion_read, motion_write = os.pipe()
        child = subprocess.Popen(command(config, run, motion_write), stdout=subprocess.PIPE, text=True,
                                 bufsize=1, start_new_session=True, pass_fds=(motion_write,))
        os.close(motion_write)

        def read_motion():
            frame_bytes = config['motion_width'] * config['motion_height']
            index = 0
            try:
                with os.fdopen(motion_read, 'rb') as stream:
                    while True:
                        frame = stream.read(frame_bytes)
                        if len(frame) != frame_bytes:
                            break
                        detector.update(frame, index / config['motion_fps'])
                        index += 1
            except Exception as exc:
                motion_error.append(str(exc))

        def read_progress():
            for line in child.stdout:
                key, _, value = line.strip().partition('=')
                if key == 'frame' and value.isdigit() and int(value) > progress['frame']:
                    progress.update(frame=int(value), last_frame_monotonic=time.monotonic())

        reader = threading.Thread(target=read_progress, daemon=True)
        reader.start()
        motion_reader = threading.Thread(target=read_motion, daemon=True)
        motion_reader.start()
        last_check = 0
        print('Recording started: ' + name, flush=True)
        try:
            while not stopping.wait(1):
                publish(root, run)
                if child.poll() is not None:
                    raise RuntimeError('FFmpeg exited with status ' + str(child.returncode))
                if motion_error:
                    raise RuntimeError('Motion detector failed: ' + motion_error[0])
                now = time.monotonic()
                if now - progress['last_frame_monotonic'] > config['stall_seconds']:
                    raise RuntimeError('Camera stopped producing frames')
                if now - last_check >= 10:
                    storage = prune(root, config)
                    status = {'recorded_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                              'run': name, 'frame': progress['frame'], 'ffmpeg_pid': child.pid,
                              'size': config['size'], 'fps': config['fps'],
                              'audio': False, 'motion_active': detector.active,
                              'motion_frames': detector.frames,
                              'motion_changed_fraction': round(detector.fraction, 4), **storage}
                    temp = root / 'status.json.tmp'
                    temp.write_text(json.dumps(status, indent=2) + '\n')
                    temp.replace(root / 'status.json')
                    last_check = now
        finally:
            stop_child(child)
            reader.join(timeout=2)
            motion_reader.join(timeout=2)
            publish(root, run)
            recover(root)
            print('Recording stopped; unclosed tails labelled interrupted.', flush=True)


if __name__ == '__main__':
    main()
