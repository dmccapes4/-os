set -eu
stage=/home/dylan/.local/state/herrij/deployment-20261207T215912Z
printf '%s  %s
' 4a0bdccd0c324a59bfb16a11d45f34227bfc64e77705553cf5c49b044a0b2a72 /boot/firmware/config.txt | sha256sum -c -
printf '%s  %s
' be89bf2eb841e2ff729cc478d998deb8169d3a353aa105ebf3805ac42666895d "$stage/config.txt" 899cbd569728b524243674a2118cb616ef0d2366d6287ec712cb14a7daca918e "$stage/forward.py" 7c0c3be5baf6666dfb54498a8a0d201070216513bfe82508f29ee4dcc2963803 "$stage/herrij-relay.service" | sha256sum -c -
test ! -e /etc/systemd/system/herrij-relay.service
test ! -e /home/dylan/.local/lib/rabbit_hole/forward.py
if ss -lntH 'sport = :8742' | grep -q .; then exit 10; fi
cp /boot/firmware/config.txt "$stage/config.before.txt"
cp /boot/firmware/cmdline.txt "$stage/cmdline.before.txt"
install -d -m 755 /home/dylan/.local/lib/rabbit_hole
install -m 644 "$stage/forward.py" /home/dylan/.local/lib/rabbit_hole/forward.py
sudo -n install -m 644 "$stage/herrij-relay.service" /etc/systemd/system/herrij-relay.service
sudo -n systemd-analyze verify /etc/systemd/system/herrij-relay.service
sudo -n install -m 644 "$stage/config.txt" /boot/firmware/config.txt.herrij-new
sudo -n mv /boot/firmware/config.txt.herrij-new /boot/firmware/config.txt
sudo -n systemctl daemon-reload
sudo -n systemctl enable --now herrij-relay.service
systemctl is-active herrij-relay.service
systemctl is-enabled herrij-relay.service
printf '%s  %s
' be89bf2eb841e2ff729cc478d998deb8169d3a353aa105ebf3805ac42666895d /boot/firmware/config.txt 858d8c2c8ce748d92ce175d9a0a67372c4c01b127d8a2090fe2cd7b2da0e52ce /boot/firmware/cmdline.txt 899cbd569728b524243674a2118cb616ef0d2366d6287ec712cb14a7daca918e /home/dylan/.local/lib/rabbit_hole/forward.py 7c0c3be5baf6666dfb54498a8a0d201070216513bfe82508f29ee4dcc2963803 /etc/systemd/system/herrij-relay.service | sha256sum -c -
