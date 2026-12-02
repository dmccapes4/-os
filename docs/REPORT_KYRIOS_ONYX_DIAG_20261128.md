# κύριος / onyx Interactability Diagnostic

28 November 2026 · session `c40dfea8` · LANNORVEL 🫙

---

## Topology

| Machine | Host | Address | Link |
|---------|------|---------|------|
| satan-sums | lucifer-chains@satan-sums | 10.0.0.101 (WiFi) | local workstation |
| onyx | kali@kali-raspberrypi | 10.0.0.120 (WiFi) · 169.254.137.19/16 (eth0) | Raspberry Pi, Kali 6.12.34+rpt-rpi-v8 aarch64 |
| kyrios | guest@kyrios.local | 169.254.226.81/16 (direct Ethernet to onyx) | Raspberry Pi 5, κύριος standalone SD |

satan-sums cannot reach kyrios directly — 169.254.x.x is link-local and not routable from WiFi. The agent reaches kyrios via onyx as a jump host: `ssh -J kali@10.0.0.120 guest@169.254.226.81`.

---

## kyrios boot confirmation

| Check | Result |
|-------|--------|
| SSH host fingerprint | `SHA256:8/u7CtEmTS7Ql8Rd11PaSZgJorAMD7LNO2pymY182lo` ✅ matches report card |
| Trace position 3 | `"what": "boot", "tags": ["standalone SD"], "result": "done"` ✅ |
| Boot image | `standalone SD` — correct image, not diagnostic kernel |
| Network | `SSH: ssh 169.254.226.81 or ssh kyrios.local` ✅ |

---

## kyrios address table (`7038 table kyrios`)

```json
"0001": space  "kyrios"       fd7800  7d bytes
"0002": space  "onyx"         fd7c00  8f bytes
"0003": space  "hello-kyrios" fd8000  90 bytes
"0004": port   "ports.json"   fd8800  a0 bytes   made:1  last:2
"0005": policy "policy.jsonl" fd9800  3c6 bytes
"0006": record "record.jsonl" fe7800  aa6 bytes
```

Three spaces initialized. ports.json and policy.jsonl assigned at boot. hello-kyrios is empty (fresh RAM graph — no persistent data from prior boot).

---

## Trace record (`7038 record`)

| Position | Kind | What | Who | Result | Notes |
|----------|------|------|-----|--------|-------|
| 1 | action | assign | system | done | ports.json → onyx space |
| 2 | action | assign | system | done | ports.json → hello-kyrios space |
| 3 | action | boot | system | done | tags: standalone SD |
| 4 | interaction | — | onyx | — | Multi-line command block from first jump-host attempt |
| 5 | action | — | system | refused | "unknown request" — multi-line input collapsed to one request |
| 6 | interaction | list | operator | — | `7037 list` |
| 7 | action | list | system | done | hello-kyrios list returned (empty) |

The chain is intact: each entry carries `prev` = SHA-256 of the preceding line. Position 4–5 is a refused interaction from the first diagnostic attempt where five commands were sent as a single multi-line block. The correct invocation is one command per SSH session.

**Audit read behaviour confirmed:** `7038 table kyrios` and `7038 record` left no trace entries. Only `7037 list` (an operator interaction) added entries 6–7. This matches the documented property: `7038` reads add no interaction trace.

---

## onyx debug hardware

| Device | USB ID | Node | Role |
|--------|--------|------|------|
| DAP-Link V2 | 0d28:0204 NXP ARM mbed | /dev/ttyACM0 | SWD (CMSIS-DAP) + serial |
| RPi Debug Probe | 2e8a:000c | /dev/ttyACM1 | UART (J16 → Waveshare adapter) |

Both devices enumerated. The SWD wiring (yellow→CLK, black→GND, orange→DIO, red→VTref at J8 Pin 1) was confirmed and documented in `fleet/valseir/openocd_bcm2712_swd.cfg` earlier this session. OpenOCD has not been run against the live graph — that is a separate step and must not halt κύριος without operator instruction.

---

## Issues found

**1. Multi-line SSH input.** Sending multiple commands as a single SSH argument collapses them into one request, which kyrios refuses as "unknown request." Each command must be its own SSH session or the commands must be sent over an interactive session. The refused interaction at trace position 4–5 is now part of the permanent record.

**2. Jump-host routing is the only path from satan-sums to kyrios.** For the agent to run audit reads, it must always go through onyx: `ssh -J kali@10.0.0.120 guest@169.254.226.81`. Adding a `Host kyrios` block to `~/.ssh/config` on satan-sums would clean this up.

**3. onyx bridge configuration.** eth0 is enslaved to br0, with the IP on eth0 instead of br0. This did not prevent the connection (kyrios's ARP resolved once the cable was plugged in) but is non-standard. If br0 is intentional (future packet capture setup), br0 should hold the IP.

**4. Graph is RAM-only.** hello-kyrios is empty. Everything in the graph is lost on a cold boot. The report card identifies durable state recovery as the next engineering milestone.

---

## Interactability summary

| Path | Status |
|------|--------|
| satan-sums → onyx (SSH) | ✅ working (kali@10.0.0.120) |
| onyx → kyrios (SSH) | ✅ working (guest@169.254.226.81 / kyrios.local) |
| satan-sums → kyrios (jump) | ✅ working (via -J kali@10.0.0.120) |
| kyrios graph reads (`7038`) | ✅ working, no trace added |
| kyrios graph writes (`7037`) | ✅ working (list confirmed) |
| kyrios boot attestation | ✅ standalone SD confirmed |
| onyx SWD (DAP-Link V2) | 🟡 hardware present, OpenOCD not yet run against live graph |
| onyx UART (RPi Debug Probe) | 🟡 /dev/ttyACM1 present, not yet opened |
| durable graph state | ⬜ not implemented — next milestone |
| onyx boot-source contract | ⬜ not yet demonstrated |

---

## Recommended next steps

1. **Add `Host kyrios` to `~/.ssh/config`** on satan-sums so the agent can reach kyrios without spelling out the jump host each time.
2. **Open `/dev/ttyACM1` on onyx** to verify UART output from κύριος (early boot messages from the firmware UART).
3. **Build durable graph state.** Cold-boot recovery is the prerequisite for the onyx boot-source contract and the publish case.
4. **Run OpenOCD** against the live graph (with operator approval) to validate the SWD path before the 16 GB Pi 5 arrives.
