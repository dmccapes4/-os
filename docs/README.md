# Technical Specifications

Explicit interface and protocol documentation for the code in this repository:

- [`KYRIOS.md`](KYRIOS.md) — `kyrios` standalone Pi 5 boot flow, HDMI/serial/SSH console contract, port commands (`7037` operator, `7038` audit, `7040`–`7044` tool spaces), document identity, `record.jsonl` trace chaining, and `policy.jsonl` decay schedules. Referenced directly by `kyrios/system/`.
- [`ONYX.md`](ONYX.md) — `onyx` audit interface, zero-perturbation port `7038` inspection rules, epistemic-frame & measurement checks (verified on the bench by `kyrios/host/check_epistemic_frames.py`), and the planned boot-source / supervision contract.

Design essays, milestone reports, reflections, and historical session audits live outside this repository in `~/dev/docs/` and `~/dev/evictions/-os/`.
