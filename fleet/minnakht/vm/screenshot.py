"""Save what the VM's portrait panel shows as a landscape PNG."""
import json, os, socket, struct, sys, zlib

out = os.path.abspath(sys.argv[1])
raw = out + '.ppm'
qmp = socket.socket(socket.AF_UNIX)
qmp.connect(os.path.join(os.path.dirname(out), 'qmp.sock'))
stream = qmp.makefile('rw')
stream.readline()
for command in ({'execute': 'qmp_capabilities'},
                {'execute': 'screendump', 'arguments': {'filename': raw}}):
    stream.write(json.dumps(command) + '\n')
    stream.flush()
    while 'return' not in (reply := json.loads(stream.readline())):
        if 'error' in reply:
            sys.exit(str(reply['error']))

with open(raw, 'rb') as f:
    assert f.readline() == b'P6\n'
    width, height = map(int, f.readline().split())
    f.readline()
    data = f.read()
os.unlink(raw)
# Rotate a quarter turn anticlockwise: the right-hand column becomes the top row.
rows = b''.join(
    b'\0' + b''.join(data[(y * width + x) * 3:(y * width + x) * 3 + 3] for y in range(height))
    for x in reversed(range(width)))


def chunk(kind, body):
    return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))


with open(out, 'wb') as f:
    f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', height, width, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
