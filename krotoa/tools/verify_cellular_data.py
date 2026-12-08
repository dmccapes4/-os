#!/usr/bin/env python3
"""Verify DNS and TLS through an explicitly bound cellular interface.

Run on the phone: python3 verify_cellular_data.py INTERFACE CARRIER_DNS_IPV4
No routing changes; one DNS query and one HTTPS HEAD request. Wi-Fi may stay up.
"""
import datetime
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import struct
import sys


def verify(result):
    interface, dns = sys.argv[1:]
    assert interface.startswith('qmapmux') and '/' not in interface
    ipaddress.IPv4Address(dns)
    stats = Path('/sys/class/net') / interface / 'statistics'
    counters = lambda: {n: int((stats / n).read_text()) for n in ('rx_bytes', 'tx_bytes')}
    before = counters()
    result.update(interface=interface, bound_to_device=True, dns_server=dns,
                  dns_succeeded=False, https_succeeded=False, stage='dns')
    host = 'deb.debian.org'
    ident = os.urandom(2)
    name = b''.join(bytes([len(s)]) + s.encode('ascii') for s in host.split('.')) + b'\0'
    query = ident + struct.pack('!HHHHH', 0x100, 1, 0, 0, 0) + name + struct.pack('!HH', 1, 1)

    def bind(sock):
        sock.settimeout(15)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, interface.encode() + b'\0')

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        bind(sock)
        sock.connect((dns, 53))
        sock.send(query)
        response = sock.recv(4096)
    assert response[:2] == ident
    flags, qd, an, _, _ = struct.unpack_from('!HHHHH', response, 2)
    assert flags & 0x8000 and not flags & 0x020f, 'DNS failed or was truncated'

    def skip_name(offset):
        while True:
            length = response[offset]
            if length & 0xc0 == 0xc0:
                assert offset + 2 <= len(response)
                return offset + 2
            assert length < 64
            offset += 1
            if not length:
                return offset
            offset += length
            assert offset < len(response)

    offset = 12
    for _ in range(qd):
        offset = skip_name(offset) + 4
    addresses = []
    for _ in range(an):
        offset = skip_name(offset)
        kind, cls, _, size = struct.unpack_from('!HHIH', response, offset)
        offset += 10
        assert offset + size <= len(response)
        if kind == 1 and cls == 1 and size == 4:
            addresses.append(socket.inet_ntoa(response[offset:offset + size]))
        offset += size
    assert addresses, 'No IPv4 address returned'
    result.update(dns_succeeded=True, stage='tcp_connect')
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        bind(sock)
        sock.connect((addresses[0], 443))
        result['stage'] = 'tls_handshake'
        with ssl.create_default_context().wrap_socket(sock, server_hostname=host) as tls:
            result['stage'] = 'https_response'
            tls.sendall(f'HEAD /debian/ HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
            header = b''
            while b'\r\n' not in header and len(header) < 8192:
                block = tls.recv(2048)
                assert block, 'Connection closed without HTTP response'
                header += block
            status = header.split(b'\r\n', 1)[0].decode('ascii')
            assert status.startswith('HTTP/1.1 200 '), status
            protocol = tls.version()
    after = counters()
    result.update({'https_succeeded': True, 'stage': 'complete',
                      'https_url': f'https://{host}/debian/', 'http_status': status,
                      'tls': protocol, 'certificate_verification': True,
                      'interface_byte_delta': {n: after[n] - before[n] for n in before},
                      'delta_includes_other_interface_traffic': True})


if __name__ == '__main__':
    result = {'recorded_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
              'stage': 'interface_check', 'https_succeeded': False}
    try:
        verify(result)
    except Exception as exc:
        result['error_type'] = type(exc).__name__
        result['error'] = str(exc)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result['https_succeeded'] else 1)
