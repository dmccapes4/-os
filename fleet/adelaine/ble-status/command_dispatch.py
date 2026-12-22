"""Bounded camera commands with one response per BlueZ peer.

submit/read/completion run on the GLib thread. Only command execution runs in
workers; schedule posts completion back to GLib before changing shared state.
"""
from collections import OrderedDict
import logging
import threading

LOG = logging.getLogger(__name__)


class BusyError(RuntimeError):
    pass


class PeerCommands:
    def __init__(self, handle, schedule, workers=4, peers=16):
        self.handle = handle
        self.schedule = schedule
        self.workers = workers
        self.peers = peers
        self.responses = OrderedDict()
        self.pending = set()

    def submit(self, peer, command):
        if peer in self.pending or len(self.pending) >= self.workers:
            raise BusyError('camera command already in progress; request not queued')
        if peer not in self.responses and len(self.responses) >= self.peers:
            idle = next((key for key in self.responses if key not in self.pending), None)
            if idle is None:
                raise BusyError('camera peers busy; request not queued')
            del self.responses[idle]
        self._set(peer, 'ok running ' + command.strip()[:40])
        self.pending.add(peer)

        def work():
            try:
                result = self.handle(command)
            except Exception:
                LOG.exception('Camera command failed')
                result = 'err camera command failed; inspect adelaine-ble journal'
            self.schedule(self._complete, peer, result)

        try:
            threading.Thread(target=work, name='adelaine-ble-cmd', daemon=True).start()
        except Exception:
            self.pending.remove(peer)
            self.responses.pop(peer, None)
            raise

    def _set(self, peer, text):
        self.responses[peer] = text.encode('utf-8')[:480]
        self.responses.move_to_end(peer)

    def _complete(self, peer, text):
        self._set(peer, text)
        self.pending.remove(peer)
        return False  # GLib idle callback runs once.

    def read(self, peer, offset=0):
        payload = self.responses.get(peer, b'ok idle')
        if not 0 <= offset <= len(payload):
            raise ValueError('invalid response offset')
        if peer in self.responses:
            self.responses.move_to_end(peer)
        return payload[offset:]
