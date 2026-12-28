# Krotoa station

This is the Arch Linux ARM replacement for Motorola fogona `ZL8324ZNRK`. Development and testing take place on the workstation. **The base image cannot boot on the handset by itself.** Its `/etc/krotoa/BASE-ONLY` marker means the phone-specific kernel, device tree, module manifest, firmware and private modem state still need to be supplied. The existing Debian system remains the recovery source.

## Running it locally

From the workstation checkout, run these commands in separate terminals. The local engines and both models have already been built here.

```sh
cd ~/dev/-os/krotoa/station
make serve
```

```sh
cd ~/dev/-os/krotoa/station
make chat
make run
make script
```

`make console` opens the full-screen GTK interface. It is designed for a 720 × 1600 portrait display. The phone uses its dedicated ALSA route. On the workstation you can use the keyboard or test a mono 16 kHz, 16-bit PCM speech clip via `python3 -c 'import audio,sys;print(audio.transcribe(sys.argv[1]))' sample.wav`.

The on-device service starts the CPU build of llama.cpp with one 4,096-token slot on 127.0.0.1 port 18086. `make local-qwen` is an optional workstation import into loopback Ollama from the same GGUF and [Modelfile](Modelfile). A phone needs neither Ollama nor a workstation connection. No Qualcomm acceleration is assumed.

## At the terminal

| Command | What it does |
| --- | --- |
| `make help` | List the current tasks and review policy |
| `make voice` | Speak a request, review its transcript and submit it |
| `make dictate` | Transcribe without querying Qwen |
| `make run` | Route a typed request to one make target or chat |
| `make chat` / `make ramble` | Hold a typed or spoken local conversation. Use `/quit` to exit |
| `make script` | Propose a new file or a one-line change inside `~/work` |
| `make call` / `make sms` | Enter the recipient and confirm the reviewed call or text |
| `make calls` / `make answer` / `make hangup` | Inspect and control current calls by ID |
| `make voicemail` / `make tone` | Dial your carrier's number and send one DTMF key |
| `make inbox` | List messages and read a selected SMS |
| `make browser` / `make email` | Open w3m with an HTTPS URL or launch NeoMutt |
| `make ssh` / `make blessh` | Open a normal pinned SSH session or use a registered BLE peer |
| `make files` / `make read_file` | List workspace files or display a small text file |
| `make curl` / `make wget` | Confirm and preview an HTTPS response or save a new file |
| `make doctor` | Check installed programs, model readiness and provisioning files |

The VOICE page has TASK, CHAT and SCRIPT modes. Tap RECORD, speak, then STOP. Review or edit the text. Another clip appends to the draft. Each recording defaults to 45 seconds. Set `KROTOA_SECONDS` to a value from 5 to 120 in the console environment to change it. Audio lives in a private temporary directory during processing. This build uses English [Whisper.cpp](https://github.com/ggml-org/whisper.cpp).

The model's own template and tokenizer measure the prompt before generation. Only whole older chat turns are removed when space runs low. An oversized current request stays in the editor for revision. CTX reports actual usage on the last completed request. CLEAR resets the conversation and visible text. Use SHELL and KEYS for passwords. Those keys go to the visible VTE session. An interactive program such as sudo controls terminal echo.

For SCRIPT enter `backup.sh: list all text files in this directory` or a similar request. For a new file the preview quotes the heredoc and sets noclobber. For edits the model identifies a numbered line and its replacement. The preview checks the file digest and uses `sed -i.bak`. Review the entire command and the script contents. COPY CMD places the preview on the clipboard. Pasting into SHELL is a separate manual action. The runner never executes a proposal.

## MakefileBook

The root [Makefile](Makefile) includes numbered chapters in order. Prerequisite edges determine execution, including with parallel make. The on-device `~/Makefile` and `~/work/Makefile` resolve to the installed book.

```text
00 setup ──┬─ whisper ─ microphone ─┬─ dictate
           │                        └─ voice / ramble ← model
           ├─ model ────────────────── run / chat / script / plan
           ├─ tools / comms ← validated make target
           └─ serve / doctor / console

60 host    assets + engines → overlay → arch → image
```

To add a tool, put a recipe in a new chapter such as `mk/25-notes.mk` in the source tree. Give it a fixed target, a description and a review mode. A target without a catalog comment stays manual.

```make
.PHONY: notes
notes: setup  ## review | open the notes file in nano
	@nano "$$HOME/work/notes.txt"
```

The UI and router read these declarations directly. Reserve `auto` for short, local, read-only inspection. Use `review` for interactive, private, external or state-changing tools. Never interpolate transcripts into recipes. Only the target name comes from Qwen. Arguments are entered at the terminal. For the phone, include new runtime chapters in the range 00 through 59 and rebuild. Host image operations live in chapter 60.

## Communications and enrollment

* Calls and texts use [ModemManager](https://manpages.debian.org/bookworm/modemmanager/mmcli.1.en.html). The modem must support the requested operation and be registered. LTE data alone does not establish working voice, VoLTE, two-way audio or SMS. The carrier voicemail number can be stored in `~/.config/krotoa/voicemail`. Do not store a PIN there. There is no background call notification or visual voicemail service in this build.
* Configure the mail account directly in NeoMutt using `~/.config/neomutt/neomuttrc`. No credentials ship with this image. The browser is text-only.
* Network SSH requires an enrolled host key. The [fleet client](../../fleet/blessh/README.md) uses its own registry, identities and pinned keys. No radio identity, peer credentials or SSH private keys are copied from another device. The BLE client requires enrollment and a working Bluetooth adapter.
* For access from a trusted client with an enrolled `krotoa` SSH alias, `make tunnel` forwards client loopback port 18087 to phone loopback port 18086. Use `KROTOA_PORT=18087 make chat` in a second terminal. The packaged sshd is disabled pending enrollment and its default address is USB only. A trusted LAN SSH path would need separate configuration. No inference port is opened to the LAN.

## Building and checking

Use a Linux host with GNU make, CMake, git, curl, Python 3, a C++ toolchain, the AArch64 GCC/G++ cross toolchain, mkosi, pacman, makepkg, e2fsprogs and AArch64 binfmt support. GTK 3, PyGObject, Cairo and VTE 2.91 are needed for the workstation UI. The checkout reuses the fleet Arch signing key and the pinned upstream blessh package. Only the hardware-independent assets are shared.

```sh
make host         # verify model hashes and build host inference binaries
make test         # offline checks, mocked phone and SMS operations
make inspect      # read-only, serial and host-key checked USB probe
make backup       # live filesystem and boot_b to a new private workstation directory
make image        # build a fresh sparse 6 GiB ext4 filesystem
make verify-image # check the built files and launch ARM binaries without a network
make vm           # isolated snapshot with serial console, Ctrl-A then X to quit
```

The USB targets use the pinned Krotoa host key and default to the `krotoa` account and `~/.ssh/id_ed25519`. Set `KROTOA_SSH_USER=root` or `KROTOA_SSH_KEY` if your existing enrollment differs. The backup needs read privileges on the phone through root or existing noninteractive sudo. It checks the handset serial, root and boot partition IDs, boot checksum and archive contents. Each run creates a private directory under `~/dev/device-backups/`. A live archive can include changing files. Get a quiescent backup before destructive operations.

Output lives under `../build/station/arch/`. `SHA256SUMS` covers both `krotoa.tar` and `krotoa-arch.ext4`. Rebuilding replaces those generated files. The VM uses the cached public GKI and virtio initramfs from the fleet VM directory or `VM_CACHE`. No NIC, port forwarding or writable persistent disk is attached. Its automatic serial login exists only through QEMU kernel arguments. This kernel lacks the phone's framebuffer and VT. Test graphics separately.

For a hardware candidate, use `KROTOA_BOARD=/absolute/path/to/verified/extracted/krotoa-root make image`. This writes to `../build/station/arch/handset/`, separately from the generic base. Set the same variable for `make verify-image`. The verifier uses bubblewrap and AArch64 binfmt to test binaries from the archive. It also verifies the two file hashes and runs a read-only ext4 check. The importer checks the serial and kernel release, module hashes, device tree header, factory FSG hash and the 33 entries in the radio manifest. It includes the handset's copy of `libqrtr.so.1` for rmtfs and tqftpserv. Use only the owner's trusted Krotoa backup. Treat the resulting tree and image as private. The image excludes unrelated files, accounts, cellular profiles, camera services and fleet credentials.

## Live preview on Krotoa

From the original terminal run `cd` then `make arch`. The launcher at `/opt/krotoa-station-preview/start` starts a transient service with an Arch root, the existing display, the phone's own models and its system bus. Debian continues to own the kernel, power, network and modem. The preview has a separate home and work directory. EXIT followed by CONFIRM closes it and stops its local Qwen server. It does not auto-start after a reboot. The earlier home Makefile is saved as `~/Makefile.before-station`.

The preview runs as krotoa with privilege elevation disabled. For host administration, exit to the original terminal. On the standalone Arch image the virtual keyboard sends input to VTE, and the operator needs a provisioned password to use sudo. The preview is a way to test the user interface and tools before changing the operating system.

### Hardware checks on 27 December 2026

The preview ran at 720 × 1600 on `0.0.1-krotoakernel`. All 19 offline tests passed in the preview. Whisper.cpp transcribed the supplied test clip in about seven seconds. Qwen3 1.7B chose `make storage` and reported the actual free disk space. That first run took 39 seconds including transcription. A subsequent typed battery query took five seconds. These are individual observations.

ModemManager reported home LTE registration. The preview could query voice and SMS status and list available calls and messages. No live call, SMS, email or voicemail was sent. Mixer permissions and the capture device were present. Physical microphone quality, touch interaction and two-way audio remain unverified. The replacement image has passed offline checks and has not been booted on the handset.

Before considering installation, independently back up and verify the current OS, boot partitions, modem state and rollback path. Check bootloader paths, module dependencies, radio helper libraries, the charging policy and recovery access. Provision a password for the locked `krotoa` account in the private candidate so regular sudo works, then enroll the intended SSH key. The installer does not grant passwordless sudo. No flashing command is part of the MakefileBook.
