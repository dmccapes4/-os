"""Run one live journal import from the bench when the kyrios SD moves to the Pi."""

import argparse
import time
from pathlib import Path
from urllib.error import URLError

from boot_ingest import HERE, SNAPSHOT, boot_identity, process
from ports import ssh_transport


def wait_for_pi(card):
    if card.exists():
        print("Waiting for the kyrios SD to leave the bench reader.", flush=True)
    while card.exists():
        time.sleep(5)
    print("Waiting for kyrios.local over the Ethernet jump host.", flush=True)
    last_error = None
    while True:
        try:
            boot = boot_identity(ssh_transport)
            try:
                return process(SNAPSHOT, "ssh", HERE / "boot-runs")
            except ValueError:
                if boot_identity(ssh_transport) == boot:
                    raise
                print("Kyrios restarted. Resuming against its new boot record.", flush=True)
        except (ConnectionError, URLError) as exc:
            message = str(exc)
            if "host key verification failed" in message.lower() or "identification has changed" in message.lower():
                raise
            if message != last_error:
                print(message, flush=True)
                last_error = message
            time.sleep(12)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card_device", type=Path, help="Removable SD partition under /dev/disk/by-uuid")
    wait_for_pi(parser.parse_args().card_device)
