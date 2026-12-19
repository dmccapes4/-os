# Upstream UFS deadlock repair

`0001-ufs-clock-scaling-deadlock.patch` backports Joonhoe Kim's published
lock-order fix to the existing fogona kernel source:

- [Patch and explanation](https://lkml.iu.edu/2610.2/01240.html)
- [CVE-2026-99936 announcement and fixed releases](https://lists.openwall.net/linux-cve-announce/2026/11/30/116)
- Upstream fix: `2327df6d2a290af62a6da21b2ad301848bb86002`.

The six additions and six deletions acquire the storage clock-scaling lock
before pausing the request queues, then release in reverse order. This prevents
an internal storage command from waiting for a queue that the clock-scaling
worker has paused while waiting for that command's lock.

On Reef, ordinary package writes reproduced the deadlock twice. The second
trace explicitly identified the scaling writer waiting for the exception-event
handler's read lock, with that handler waiting in `blk_execute_rq`. The initial
display crash was a separate observation; it is not needed to explain the
second reproduced storage hang.

The prepared build retains the existing kernel configuration and module release
`7.3.0-rc4-kangaroo-fogona+`. It changes only this source file and build identity
(`reef-ufs-fix`); existing modules therefore retain the same ABI. Factory modem,
calibration and bootloader partitions are outside this repair.

Build artifacts, configuration comparison and hashes are retained privately in
`device-backups/reef-touch-20261219/artifacts/`. The fixed kernel was subsequently booted in RAM rescue, installed with the old
kernel backed up, and booted in normal Linux. Both interrupted GUI package
installations completed, and the touch terminal ran without a new storage hang
during qualification. The RAM rescue uses the existing verified board tree,
initramfs, SSH host key and authorized key.

A move to a supported stable kernel remains preferable when the board support
can be carried forward; this limited backport avoids changing the rest of the
experimental phone hardware stack during recovery.
