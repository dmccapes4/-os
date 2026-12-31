"""Print a wpa_supplicant.conf for one network. The password is read from stdin."""
import hashlib
import re
import sys

ssid, password = sys.argv[1], sys.stdin.read()
if re.fullmatch('[0-9a-fA-F]{64}', password):
    key = password      # already a derived key
elif 8 <= len(password.encode()) <= 63:
    key = hashlib.pbkdf2_hmac('sha1', password.encode(), ssid.encode(), 4096, 32).hex()
else:
    sys.exit(f'No usable saved password for {ssid} on this computer')
print(f"""ctrl_interface=DIR=/run/wpa_supplicant GROUP=netdev
update_config=1
country=US

network={{
    ssid={ssid.encode().hex()}
    psk={key}
    key_mgmt=WPA-PSK
}}""")
