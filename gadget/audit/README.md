# Gadget network and USB audit

Run `make help` from `~/gadget-audit` on Gadget. Pass options as Make variables, such as `IFACE=wlan0` and `DURATION=30`. Capture, review, and comparison run locally with the tools installed on the Pi. Some commands use `sudo` for a kernel or hardware query.

```sh
make status
make net
make wifi IFACE=wlan0
make wifi-scan IFACE=wlan0 DURATION=15
make ble-scan DURATION=15
make usb
make usb-detail BUSDEV=001:004
make usb-watch DURATION=30
```

Use the bus and device numbers reported by `make usb`. USB detail reports the descriptors the device presents. The inventory also shows Linux interface classes, bound drivers, block devices, USB network interfaces, and whether the Pi has a USB device controller active. An unexpected HID, storage, or Ethernet interface is worth checking against the device manual and a trusted baseline. USB identifiers are self-reported. Use a dedicated, isolated test host for a peripheral you suspect is hostile. USBGuard is an optional authorization policy tool. `make usb-policy` reads an already running policy service. [Linux USB authorization](https://docs.kernel.org/usb/authorization.html), [USBGuard rule language](https://usbguard.github.io/documentation/rule-language).

Pi-Tail supports USB device mode for tethering and sharing storage. In USB host mode Gadget can enumerate a peripheral through an OTG adapter. The Pi Zero 2 W has one USB data port and a 2.4 GHz built-in Wi-Fi radio. `make wifi-capabilities` reports the driver's capabilities. Use a supported adapter for 5 GHz coverage. [Kali Pi-Tail documentation](https://www.kali.org/docs/arm/raspberry-pi-zero-2-w-pi-tail/), [Pi Zero 2 W product brief](https://pip-assets.raspberrypi.com/categories/584-raspberry-pi-zero-2-w/documents/RP-008359-DS-1-raspberry-pi-zero-2-w-product-brief.pdf).

## Collect and compare

```sh
make baseline
make check
make usb-log WINDOW='4 hours ago'
make ssh-log WINDOW='4 hours ago'
make net-watch DURATION=30
```

Record the baseline while the setup is known good. `make check` reports changes in default routes, resolvers, neighbors, listeners, paired Bluetooth devices, USB roles, interfaces, and drivers. Ordinary DHCP changes and devices joining or leaving can produce differences. The default baseline is `~/.local/state/gadget-audit/baseline.json`. Set `BASELINE=/path/to/another.json` to keep a separate baseline.

## Capture on a network you manage

```sh
make capture IFACE=wlan0 DURATION=30 FILTER='arp or port 53 or udp port 67 or udp port 68'
make review FILE=/path/to/capture.pcap
make arp-review FILE=/path/to/capture.pcap
make dns-review FILE=/path/to/capture.pcap
```

On a joined Wi-Fi network, capture primarily shows Gadget's traffic plus relevant broadcast and multicast. To observe a TV separately, collect its traffic from your router or a mirrored switch port. For wireless management frames use an adapter and interface that already support monitor mode. A receiver observes its current channel and encrypted payload stays encrypted. `wifi-scan` requests a passive scan. If the driver is busy or the scan times out, it reports the error and displays any cached results with a label. BLE discovery uses the local adapter and may send scan requests. `ble-events` reads the Gadget controller's HCI activity. [Wireshark WLAN capture guide](https://wiki.wireshark.org/capturesetup/wlan), [Wireshark Ethernet capture guide](https://wiki.wireshark.org/CAPTURESETUP/Ethernet), [BlueZ btmon reference](https://bluez.readthedocs.io/en/latest/btmon/).

Capture defaults to 30 seconds, up to 10,000 packets, and the first 256 bytes of each packet. Use `PACKETS`, `SNAPLEN`, or `OUT=/path/to/new.pcap` to adjust those settings. The default output directory is `~/.local/state/gadget-audit/captures`. An existing output file is preserved. For an authorized mirrored port that needs promiscuous mode, use `PROMISC=1`. Keep captures private, since they can contain addresses, DNS queries, and payload bytes. `review` summarizes conversations and endpoints when TShark is installed. The ARP review marks IP addresses observed with more than one sender MAC. Check those against DHCP leases and expected router or redundancy behavior.

## If the TV or USB connection is involved

Collect router DHCP, Wi-Fi association, and DNS records for the TV's MAC address and the relevant time window. On the Pi that was attached, save kernel and SSH logs and record the cable and port layout. An unexpected USB network interface or route would support investigating a USB networking path. A matching router record would establish that a device associated with your network. Attribution and the original entry point require additional evidence. [CISA hardware asset management](https://www.cisa.gov/sites/default/files/cdm_files/HWAM_CapabilityDescription.pdf).

### Tools

The primary Kali packages are `make`, `python3`, `iproute2`, `iw`, `rfkill`, `bluez`, `usbutils`, `util-linux`, `udev`, `tcpdump`, and `tshark`. `nmcli` adds cached Wi-Fi details when NetworkManager is available. The firewall and USB authorization views use `nftables` and USBGuard respectively.
