#!/bin/bash
# Build the virtual radio, _build/air: BlueZ's btvirt with ordinary AES.
# The stock one borrows AES from the kernel (AF_ALG), which this machine and the
# tablet's kernel both refuse.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p _build
version=5.88
sum=6952c39eb5f8b0ee712cc50ab3bcff03be17c410dd97ca640f4849d9a1653ba3
archive=_build/bluez-$version.tar.xz
[ -f "$archive" ] || curl -fsSL -o "$archive" "https://www.kernel.org/pub/linux/bluetooth/bluez-$version.tar.xz"
echo "$sum  $archive" | sha256sum -c --quiet
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
tar -C "$src" --strip-components=1 -xf "$archive"
python3 - "$src/src/shared/crypto.c" <<'P'
import re, sys
path = sys.argv[1]
text = open(path).read()
for name in ('ecb_aes_setup', 'cmac_aes_setup'):
    text, n = re.subn(r'(static int %s\(void\)\n\{).*?\n\}' % name,
                      r'\1\n\treturn open("/dev/null", O_RDWR);\n}', text, flags=re.S)
    assert n == 1, name
# libcrypto's AES; declared here so that its headers are not needed.
text, n = re.subn(r'\tfd = alg_new\(crypto->ecb_aes, tmp, 16\);.*?\tif \(!alg_encrypt\(fd, in, 16, out, 16\)\) \{.*?\n\t\}',
                  '\tunsigned int schedule[64];\n\tswap_buf(plaintext, in, 16);\n\tif (AES_set_encrypt_key(tmp, 128, schedule))\n'
                  '\t\treturn false;\n\tAES_encrypt(in, out, schedule);\n\tfd = -1;', text, flags=re.S)
assert n == 1, 'bt_crypto_e'
text = text.replace('struct bt_crypto {', 'int AES_set_encrypt_key(const unsigned char *, int, void *);\n'
                    'void AES_encrypt(const unsigned char *, unsigned char *, const void *);\n\nstruct bt_crypto {', 1)
open(path, 'w').write(text)
P
cd "$src"
sources=$(sed -n '/^emulator_btvirt_SOURCES/,/[^\\]$/p' Makefile.tools | grep -o 'emulator/[a-z0-9]*\.c')
gcc -O2 -w -D_GNU_SOURCE -DVERSION="\"$version\"" -I. -Ilib -Isrc -o "$OLDPWD/_build/air" $sources \
    src/shared/{crypto,ecc,util,queue,mainloop,mainloop-notify,io-mainloop,ad}.c \
    lib/bluetooth/{bluetooth,hci,uuid}.c -l:libcrypto.so.3
# FIPS-197 example, byte-reversed as Bluetooth passes it.
cat > check.c <<'C'
#include <stdint.h>
#include <string.h>
#include "src/shared/crypto.h"
int main(void)
{
	static const uint8_t want[16] = { 0x5a, 0xc5, 0xb4, 0x70, 0x80, 0xb7, 0xcd, 0xd8,
					0x30, 0x04, 0x7b, 0x6a, 0xd8, 0xe0, 0xc4, 0x69 };
	uint8_t key[16], in[16], out[16];
	for (int i = 0; i < 16; i++) {
		key[15 - i] = i;
		in[15 - i] = i * 0x11;
	}
	return !bt_crypto_e(bt_crypto_new(), key, in, out) || memcmp(out, want, 16);
}
C
gcc -w -D_GNU_SOURCE -I. -Ilib -o check check.c src/shared/{crypto,util}.c -l:libcrypto.so.3
./check || { echo 'AES self-check failed' >&2; exit 1; }
