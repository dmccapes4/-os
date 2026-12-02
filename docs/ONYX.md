# onyx technical specification

_Audit machine and planned boot source · 26 November 2026_

onyx runs stock Kali Linux at a terminal and connects to kyrios by Ethernet. Its job is to observe the machine that holds the intelligence graph, record what matters in audit reports and intervene under policy. In the paired system it also supplies and starts the kyrios image so provenance begins at boot. kyrios already boots independently during development. The operator has specified the Kali host and wired topology. An end-to-end boot supplied by onyx remains to be demonstrated. [System architecture](../README.md)

## Host and connections

Boot Kali to a usable terminal. The operator uses that terminal to run the audit tools and inspect evidence. The intended reports application shows the latest report on the attached display and leaves the operator a way back to the shell. A working Kali prompt is the starting condition for building that application.

| Interface | Role |
| --- | --- |
| Wired Ethernet | Reach the kyrios console and audit space. Observe traffic visible on the link. The final deployment also uses the link to monitor supervision. |
| kyrios audit port | Port `7038` inside the graph console provides table, document, record and clew reads. It is accessible over SSH in the standalone image. |
| Serial or processor debug | Candidate paths to observe early execution or control image loading. A serial loader would require a receiving bootstrap on kyrios. A debug loader would require demonstrated access to the target processor and the intended entry point. Boot transport selection remains open. |
| Local storage and display | Retain the audit reports on onyx and present the latest report. kyrios owns the live graph and its trace record. |

The planned toolset uses standard Kali facilities for packet capture, a serial terminal for startup output, and OpenOCD with GDB for processor inspection where the hardware path is qualified. The provenance record should identify the Kali snapshot and tool versions actually used for a boot or audit.

## Boot-source contract

For a full-provenance boot, onyx has four observable responsibilities.

1. **Identify the input.** Record which kyrios image was selected, its digest and the accompanying boot configuration. Associate those facts with this boot attempt.
2. **Supply and start it.** Use the chosen transport to put the selected image on the kyrios boot path and initiate execution. Retain independent evidence of delivery and start, including the earliest point the instrumentation can observe.
3. **Correlate the result.** Observe startup over the available link. Once the graph opens, obtain its boot trace and relate it to the same attempt and image. Record an interruption or an unobserved interval explicitly.
4. **Supervise operation.** In paired mode, loss of onyx or its required connection must halt kyrios graph operations. Recovery and authority to resume need a defined, tested procedure. Link carrier alone establishes a physical connection. The method for detecting a live onyx supervisor remains open.

Qualifying onyx requires a cold boot under its control followed by a successful graph inspection. A separate test must interrupt the supervision path and observe the halt. The standalone guest console supplies a development interface for these tests. Attribution of the boot comes from onyx’s independent observations of image delivery and start. [kyrios console and state transitions](KYRIOS.md#console-contract)

## Observations, receipts and reports

An audit can draw on graph reads, wire observations, and serial or processor evidence from the hardware that was available. For example, an auditor can read `7038 table kyrios`, resolve a document label, then request its clew. Audit reads add no interaction trace or decay weight to the graph. When checking this property, account separately for any scheduled `rho` activity that occurs during the observation. [kyrios audit read path](../kyrios/system/interact.c)

onyx keeps condensed receipts in its own `reports.jsonl` ledger. A report says what was observed, the evidence it came from, and why it matters. When a problem is found, it identifies the affected document, operation, link or boot attempt precisely enough for the operator to inspect it. A report can summarize many traces and remain understandable after individual traces have been evicted. “Health” is the latest report shown on the display. Report cadence and retention are set by policy. The design allocates a 50 GB budget for report history with retention based on reference. The installed capacity and retention behavior still need verification.

When auditing the graph’s edges, onyx examines coupling between documents or spaces and reports drift in their scores. For a measurement, it checks the population or time window, unit, count and method. When a result depends on an unresolved assumption, derived results carry that assumption until independent evidence or an explicit operator decision resolves it. A report can identify the missing assumption and the chain of documents over which it was lost. The repo contains a bench check for these rules. Implementing them in the onyx reports application is a later step. [Bench checks for measurements and assumptions](../kyrios/host/check_epistemic_frames.py)

## Intervention and retention

An observer read and a deliberate intervention have different effects. Under policy, onyx can recommend an eviction, halt kyrios, inspect execution, or intervene in a harmful process. kyrios or its operator decides a proposed eviction. If onyx performs a trace eviction, it must preserve the selected range, verify the destination copy, and retain enough provenance to locate the history afterward. The transfer takes place with kyrios halted. onyx records the intervention and outcome in its reports.

The boot transport, supervision protocol, report line format, interruption recovery and trace eviction procedure remain open. The existing graph console can exercise observation and a logical halt. Independent loading of the kernel, durable reporting on onyx and recovery of evicted history each require their own evidence.
