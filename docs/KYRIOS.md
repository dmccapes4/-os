# kyrios technical specification

_Standalone operating system · 26 November 2026_

kyrios is the port authority for the intelligence graph. It assigns ports to spaces, locates documents in memory, executes requests and records their outcomes. Its current boot target is the Raspberry Pi 5 with the 52Pi NVdigi audio HAT. The operator uses an HDMI monitor and a wired USB keyboard. The Pi boots the kyrios kernel directly from SD. [System architecture](../README.md)

## Boot and network

The boot partition is FAT. Its `config.txt` selects a bare-metal arm64 image at `0x80000`. The original SD configuration selects `kyrios-standalone.img`. The sequential journal profile selects a separately named image and preserves the original selector for rollback. The graph code is C. The arm64 kernel uses assembly for low-level startup and Circle’s bare-metal C++ board support for the Pi 5’s BCM2712 and RP1 hardware. wolfSSH and wolfCrypt provide the SSH transport and cryptography. [Boot configuration](../kyrios/boot/config.txt) · [Build inputs](../kyrios/pi5/build.sh) · [Poetry journal pipeline](../poetry_journal/README.md)

1. The board initializes the display, timer, interrupts and USB host. kyrios allocates graph memory, initializes the spaces and trace record, and records its two port assignments and its own successful boot.
2. kyrios enters its running state and displays `kyrios>`. The keyboard works while Ethernet is disconnected or waiting for an address.
3. On wired Ethernet, kyrios requests IPv4 through DHCP. On a direct cable it can claim a link-local address in `169.254.0.0/16`. The peer needs its own address on that link. At the local prompt, `7038 eth` shows the current SSH address or the waiting state.
4. Once it has an address and its listener is ready, kyrios advertises `_ssh._tcp` on TCP port 22 through mDNS. An operator can use `ssh guest@kyrios.local` or the displayed IP address. Anyone with network reachability can connect using any username without a password or client key. Staging also preinstalls the bench public key. The card has a separate Ed25519 host key whose fingerprint identifies the endpoint.

The local keyboard, serial input and SSH reach the same command parser. The SSH username supplies no individual authorship for a graph operation. The current record identifies the role associated with the addressed graph port. [Board initialization and discovery](../kyrios/pi5/board.cpp) · [SSH authentication](../kyrios/pi5/ssh_console.c) · [Graph startup](../kyrios/system/main.c)

## Console contract

The Pi 5 local terminal and interactive SSH shell open on **Overview**. Switch pages with the left and right arrow keys, or type a page number and press Enter. An empty command refreshes the page.

| Page | Operator actions |
| --- | --- |
| 1 Overview | Inspect graph state, spaces and trace count. Enter `T` for a single SoC temperature reading. |
| 2 Documents | Browse the RAM-backed `hello-kyrios` space. Enter `C` to create, `R` to read, or `E` to revise. Follow the name or hexadecimal label prompt. Submit an empty field to cancel. Use `N` and `P` to page through longer lists. |
| 3 Network | View connection readiness and the address to use for SSH. |
| 4 Audit | Enter `L` to inspect the latest three trace events. |

Port commands work from every page at the `kyrios>` prompt. Each interactive session keeps its own page and edit state. A one-shot SSH command returns the protocol response directly.

Enter one line in the form `<port> <request> [arguments]`. The leading number selects a logical graph port inside the console. The network connection carrying the line is SSH on port 22. Port numbers in commands are decimal. Document labels and record positions use the hexadecimal spelling shown by the graph.

| Command | Result |
| --- | --- |
| `7037 list` | Render the address table for the operator space, `hello-kyrios`. |
| `7037 open-tool <space>` | The enrichment candidate allocates a 1 MiB tool space on first use and returns its logical port in decimal. A repeat returns the same assignment. |
| `7037 create <name> <content>` | Store the content following the separator under a new name. Use `list` to obtain its label. |
| `7037 create-after <doc-id> <name> <content>` | In one graph operation, check that the 32-hex-digit prerequisite document exists and create the new file. The create action records the prerequisite under `after`. A missing prerequisite refuses the write. |
| `7037 read <label>` / `7037 revise <label> <content>` | Read the bytes or revise the document under the same identity. These operator requests leave traces. |
| `7038 table <space>` / `7038 read <space> <label>` | Inspect a table or document through the audit port. |
| `7038 record [from]` / `7038 clew <space> <label>` | Return the trace record from a position, or the history naming one document. These audit reads add no graph trace or decay weight. |
| `7038 eth` | Show network readiness and the current connection address. |
| `7038 nvme` | On the NVMe-check image, start a read-only probe of Lirvol’s external PCIe storage. Repeat after initialization to see the model and namespace capacity in bytes, or a failure. The result is cached for this boot. Graph storage remains in RAM. |
| `7038 halt` / `7038 resume` | Suspend or resume graph operations and trace the transition. A graph halt leaves the board powered and the inspection interface available. |

The standalone boot enters the running state itself. The commissioning command `7038 boot` addresses a waiting graph and is refused if it has already started. The public console can reach both logical ports in this build. [Command parser and state transitions](../kyrios/system/interact.c)

## Addressing, bytes and history

| Object | Representation and behavior |
| --- | --- |
| Document | Content bytes belong to the operator. The current console stores the content of a single input line. Each space assigns a label. A stable document ID derives from its space, kind and name. A separate SHA-256 digest checks content across reads and revisions. |
| Address table | Each space maps labels to document identity, address, byte length, content digest where applicable, and record positions. A revision can move the bytes. The identity and label survive the move. |
| `ports.json` | Maps each assigned port to its space. The standalone graph initializes spaces named `kyrios`, `onyx` and `hello-kyrios`. The `onyx` space exists on kyrios even when the audit machine is disconnected. |
| `record.jsonl` | Begins with schema metadata. An ordinary interaction and its resulting action share an operation reference. A refusal carries a reason. After the first trace, each trace carries the SHA-256 digest of the preceding trace line, excluding its newline. |
| `policy.jsonl` | Describes the decay schedule. At a `rho` step the implementation applies counted uses and the schedule’s weight changes. A document whose weight becomes absent is an eviction candidate. Its bytes remain available until eviction occurs. |

At the OS level, graph retrieval follows addresses and weights. The JSON tables are readable renderings. Addresses, byte spans and digests have hexadecimal representations. Time, policy and calculations can use the numeric representation appropriate to their schema. The current command interface bounds a line to 1,024 bytes and a name to 96 bytes. Its spaces admit up to 64 document entries each. [Store and document identity](../kyrios/system/store.c) · [Limits](../kyrios/system/kyrios.h) · [Trace encoding](../kyrios/system/record.c) · [Decay implementation](../kyrios/system/decay.c)

## Build and verify

Run from the repository root on the development machine. The stage command takes the mount point of the SD card’s FAT boot partition and the **public** key to install. It writes boot files, verifies their contents, then switches the active boot configuration. The verification command reads the staged files back and prints the host and client key fingerprints. [Build targets](../kyrios/Makefile) · [Card staging and verification](../kyrios/pi5/card.py)

```sh
make -C kyrios
make -C kyrios check check-ssh
./kyrios/stage_card.sh /path/to/mounted/boot-partition "$HOME/.ssh/id_ed25519.pub"
./kyrios/stage_card.sh --verify /path/to/mounted/boot-partition "$HOME/.ssh/id_ed25519.pub"
```

**Verified on 26 November 2026.** The standalone image measured 568,608 bytes with SHA-256 `6018a113f93701c3f6d31950ca008d6b22889d47a12bcccf95d8acf4475670da`. The operator confirmed input from the wired onn keyboard, stock 100009052. On Ethernet, the advertised SSH service presented the Ed25519 fingerprint staged on that card, `SHA256:8/u7CtEmTS7Ql8Rd11PaSZgJorAMD7LNO2pymY182lo`. A guest connection with no client credentials returned the `kyrios` address table and, from `7038 record 3`, the boot action tagged `standalone SD` with result `done`.

## Remaining kernel and graph work

The working graph lives in RAM. Durable state requires a disk representation that can recover retained document bytes, table identities, policy and trace continuity across a cold start. Bytes selected for eviction need a verifiable destination before their RAM is reclaimed. The v0.0.1 design assigns each application a reserved NVMe space, gives scheduled jobs separately negotiated RAM, and publishes saved documents through Kyrios-owned indexes. On-device recovery still needs qualification. The audio HAT and NVMe are part of the hardware inventory. The demonstrated boot qualified the console and network paths. [Host storage recovery fixture](../kyrios/host/check_storage_recovery.py) · [Host range-read fixture](../kyrios/host/check_subgraph_storage.py)

The target represents a process as a document with its own address table. kyrios proposes a hardware and memory allotment for the operator to accept or edit. The kernel enforces the allotment, and admission accounts for each process’s full RAM requirement. The current build uses fixed spaces and a compiled-in terminal. Dynamic space allocation, process isolation and a terminal application running inside its own space require further implementation.

Space lookup returns addresses belonging to one space. Graph retrieval follows typed edges between documents. Those edges can express references, locality and coupling observed through co-occurrence or covariance. kyrios and the operator can update edge scores under policy or in response to an onyx audit. Heavy numerical work can run on other hardware, with the input references, method, and assumptions accompanying a result when it enters the graph.

The sequential journal build sets the document clock to `off` in `policy.jsonl`. The graph stays running and records normal operations. File weights stay at their initial value throughout upload and enrichment. A separate regression build exercises the earlier ten-second schedule. The schedule parameters and eviction policy for durable operation remain open. [Document clock](../kyrios/system/decay.c) · [Paired operation and audit](ONYX.md)
