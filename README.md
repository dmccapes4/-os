# `_cur.os::onyx-ox)` technical specification

_System architecture · 26 November 2026_

`_cur.os::onyx-ox)` has two machines. **kyrios** runs the bare-metal operating system that holds the intelligence graph. **onyx** runs Kali Linux at a terminal and connects to kyrios by Ethernet. The first working system is kyrios booting independently from SD. In the full system, onyx supplies the boot image and audits what kyrios does from startup.

| Machine | Owns | Interface |
| --- | --- | --- |
| kyrios | Current graph, document addressing, port assignments, policy and trace record | Local keyboard and HDMI. The same graph console is available over SSH. |
| onyx | Boot provenance, independent observations and the reports drawn from them | Kali terminal for the operator, wired connection to kyrios, and the boot and observation interfaces qualified for the paired system |

The standalone image is built with `make -C kyrios` and staged with `kyrios/stage_card.sh`. The distribution-imaging scripts in `tools/` belong to earlier bench experiments and Kali provisioning. [kyrios technical specification](docs/KYRIOS.md) · [onyx technical specification](docs/ONYX.md)

## The graph and its authors

The intelligence graph consists of the knowledge graph and the trace record. kyrios locates documents by address and byte length. A space groups addresses into a bounded memory allotment reached through its assigned port. Spaces and their ports organize access to the graph. The design calls for typed edges between documents and applications that execute inside their allotted spaces.

An **interaction** is a request from an operator or job. An **action** is what kyrios does. An **operation** joins an interaction to the actions it caused, including a refusal and its reason. A **trace** records an event. A document’s **clew** is the set of traces naming it, in record order. Together those traces let an operator reconstruct what happened to the document.

kyrios and its operators author graph changes. onyx reads the graph without adding an observation to its history or increasing a document’s weight. It can combine those reads with evidence from the wire or the processor. Its condensed reports are the audit receipts. If an operator acts on a report, kyrios records the resulting operation. The report ledger lives on onyx.

## Boot and operating states

| Stage | Boot source | Behavior | Evidence |
| --- | --- | --- | --- |
| Standalone bring-up | The Pi 5 firmware loads the kyrios kernel from SD. | kyrios initializes the graph and accepts local input. Ethernet starts independently. Anyone who can reach the SSH listener can use the console. | Demonstrated on the Pi 5 on 26 November 2026. A wired keyboard worked, SSH advertised on Ethernet, and a guest session read the graph’s address table and its boot trace. |
| Full provenance | onyx supplies the identified kyrios image and controls its start. | kyrios opens its terminal and audit interfaces under supervision. Loss of onyx or of the required link halts graph operations. | Design target. Acceptance requires an observed onyx-originated boot through the first graph operation and an observed halt on loss of supervision. |

The standalone boot is usable with onyx disconnected. A guest SSH login, a matching SD image digest and kyrios’s own boot trace each establish something about that boot. Independent evidence that onyx supplied and started the image belongs to the second stage.

## State and provenance

kyrios holds the current state. A document’s policy and its `rho` decay schedule determine whether it stays there. Durable storage has a separate purpose. A cold start must recover retained documents, their address mappings and the associated record. The demonstrated standalone image holds the graph in RAM. Its SD card already stores boot files and the card’s SSH identity.

Eviction moves selected content or record history to the destination prescribed by policy. Provenance must survive the move so an operator can identify and check the evicted bytes. onyx can recommend eviction. kyrios or its operator decides under policy. When onyx carries out a trace eviction, the paired design calls for kyrios to be halted during the transfer.

## Acceptance evidence

| Capability | Observation that establishes it |
| --- | --- |
| Durable graph state | Create and revise a document, capture its identity, content hash and clew, then cold-boot kyrios. Read back the same final bytes and history. Check recovery after an interrupted write before relying on it for graph storage. |
| onyx-controlled boot | From the Kali terminal, identify the chosen image, observe its delivery and start, and correlate the first kyrios boot trace with external evidence. Read the graph through the audit port, then exercise loss of supervision and observe the resulting state. |

The storage format, boot transport, and means of detecting a live supervisor remain engineering decisions. The existing standalone image supplies a known kernel and a working console against which those decisions can be tested.
