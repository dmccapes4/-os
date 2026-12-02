"""Exercise the same SSH session, host key handling, and graph as the Pi image."""
import io
import json
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from paramiko import Ed25519Key, Transport
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def check(fixture, host_key, bench_key, scratch, signing_key=None):
    with subprocess.Popen([fixture, host_key, bench_key], stdout=subprocess.PIPE, text=True) as server:
        try:
            port = server.stdout.readline().strip()
            if not port.isdigit():
                raise RuntimeError("the SSH fixture failed to start")
            device = serialization.load_der_private_key(host_key.read_bytes(), password=None)
            host_public = device.public_key().public_bytes(serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH).decode()
            known = scratch / "known_hosts"
            known.write_text(f"[127.0.0.1]:{port} {host_public}")
            opts = ["ssh", "-F", "/dev/null", "-p", port, "-o", f"UserKnownHostsFile={known}",
                    "-o", "StrictHostKeyChecking=yes", "-o", "GlobalKnownHostsFile=/dev/null",
                    "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-o", "IdentityAgent=none",
                    "-o", "PubkeyAuthentication=no", "-o", "PasswordAuthentication=no",
                    "-o", "KbdInteractiveAuthentication=no", "-o", "PreferredAuthentications=none"]

            def run(user, *command, stdin=None, pty=False):
                args = opts + (["-tt"] if pty else ["-T"]) + [f"{user}@127.0.0.1", *command]
                return subprocess.run(args, input=stdin, capture_output=True, text=True,
                                      timeout=12, check=True).stdout

            run("writer", "7037 create ssh-test bench content")
            output = run("other", "7037 list")
            table = json.loads(output[output.index('{"schema": "kyrios-addresses'):])
            label = next(k for k, row in table.items() if isinstance(row, dict) and row.get("name") == "ssh-test")
            assert run("reader", "7037 read " + label).rstrip().endswith("bench content")
            doc = table[label]["doc"]
            page = "première ligne\nzweite Zeile\n"
            create = json.loads(run("writer", f"7037 create-after {doc} page/text/01 " + page).splitlines()[-1])
            assert create["result"] == "done" and create["after"] == doc
            assert run("reader", "7038 read hello-kyrios " + create["label"]) == page
            missing = run("writer", "7037 create-after " + "0"*32 + " page/text/02 late")
            assert json.loads(missing.splitlines()[-1])["reason"] == "missing prerequisite"
            record = run("another", "7038 record")
            assert "standalone SD" in record
            shell = run("keyboard", stdin="7037 liss\bt\nexit\n", pty=True)
            assert "kyrios> " in shell and '"name": "ssh-test"' in shell, shell
            before = run("audit", "7038 record")
            assert run("audit", "7038 nvme").strip() == "NVMe probe unavailable on the bench board."
            panels = run("keyboard", stdin="T\n\x1b[C\n3\n4\nL\nexit\n", pty=True)
            assert all(word in panels for word in ("42.0 C", "ssh-test", "latest three events"))
            assert run("audit", "7038 record") == before
            run("keyboard", stdin="2\nC\nmenu-test\nfirst value\nexit\n", pty=True)
            table = json.loads(run("audit", "7038 table hello-kyrios"))
            target = next(k for k, row in table.items() if isinstance(row, dict) and row["name"] == "menu-test")
            run("keyboard", stdin=f"2\nE\n{target}\nexit\nR\n{target}\nexit\n", pty=True)
            assert run("audit", f"7038 read hello-kyrios {target}").rstrip() == "exit"
            if signing_key is not None:
                private = signing_key.private_bytes(serialization.Encoding.PEM,
                          serialization.PrivateFormat.OpenSSH, serialization.NoEncryption())
                with socket.create_connection(("127.0.0.1", int(port)), timeout=5) as sock, Transport(sock) as ssh:
                    ssh.start_client(timeout=5)
                    assert ssh.get_remote_server_key().get_base64() == host_public.split()[1]
                    ssh.auth_publickey("signed-client", Ed25519Key(file_obj=io.StringIO(private.decode())))
                    assert ssh.is_authenticated()
                    with ssh.open_session(timeout=5) as channel:
                        channel.settimeout(5)
                        channel.exec_command("7037 read " + label)
                        assert b"bench content" in channel.makefile("rb").read()
                        assert channel.recv_exit_status() == 0
                print("Explicit login with the installed test client public key passed")
            print("OpenSSH passed with no credentials, a pinned Ed25519 host key, independent usernames, graph create/list/read, and an interactive terminal")
        finally:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        scratch = Path(temp)
        signing_key = None
        if len(sys.argv) == 4:
            host, bench = map(Path, sys.argv[2:])
        else:
            host = scratch / "test_host.der"
            host.write_bytes(Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.DER,
                             serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            bench = scratch / "bench.pub"
            signing_key = Ed25519PrivateKey.generate()
            bench.write_bytes(signing_key.public_key().public_bytes(
                              serialization.Encoding.OpenSSH, serialization.PublicFormat.OpenSSH) + b" bench\n")
        try:
            check(sys.argv[1], host, bench, scratch, signing_key)
        except subprocess.CalledProcessError as error:
            sys.stderr.write(error.stderr or "")
            raise
