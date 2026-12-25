# Fleet terminals over BLE

The custom Python GATT byte-stream provider is retired for new installations.
Use [upstream blessh and the common fleet SSH configuration](../blessh/README.md)
for terminal sessions, commands and file transfer. `install.sh` refuses to install
the old provider. Existing field installations remain intact until both peers
pass the migration's live tests and the explicit retirement step.

The source files in this directory remain historical material for diagnostics
and rollback. New bundles do not contain or install them. BLE peripherals such
as Grafo are separate from fleet SSH and retain their existing bonds.
