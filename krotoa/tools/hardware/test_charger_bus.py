"""Test sysfs identity resolution without opening any I2C device."""
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).with_name("read_charger.c").resolve()
with tempfile.TemporaryDirectory(prefix="krotoa-charger-bus-") as directory:
    work = Path(directory)
    harness = work / "resolve.c"
    harness.write_text(
        '#define main diagnostic_main\n#include "'
        + str(source)
        + '"\n#undef main\n'
        'int main(int argc, char **argv) {\n'
        '  if (argc != 2) return 2;\n'
        '  int bus = charger_bus(argv[1]);\n'
        '  if (bus < 0) return 1;\n'
        '  printf("%d\\n", bus); return 0;\n}\n'
    )
    binary = work / "resolve"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    str(harness), "-o", str(binary)], check=True)
    root = work / "sys"
    devices = root / "bus/i2c/devices"
    node = root / "firmware/devicetree/base/soc@0/geniqup@4ac0000/i2c@4a84000/charger@6a"
    node.mkdir(parents=True)
    devices.mkdir(parents=True)

    def link(bus, target):
        path = devices / f"{bus}-006a"
        path.mkdir()
        (path / "of_node").symlink_to(target)
        return path

    def check(expected):
        result = subprocess.run([str(binary), str(root)], capture_output=True, text=True)
        if expected is None:
            assert result.returncode == 1, result
        else:
            assert result.returncode == 0 and result.stdout.strip() == str(expected), result

    check(None)  # Missing charger must not fall back to bus zero.
    wrong = root / "firmware/devicetree/base/camera@6a"
    wrong.mkdir()
    link(0, wrong)
    check(None)  # Same address on another controller is not the charger.
    correct = link(2, node)
    check(2)
    correct.rename(devices / "7-006a")
    check(7)  # A different probe order must still resolve the same device.
    duplicate = link(3, node)
    check(None)  # Ambiguous identity must fail closed.
    (duplicate / "of_node").unlink()
    duplicate.rmdir()
    (devices / "7-006a/of_node").unlink()
    (devices / "7-006a/of_node").symlink_to(root / "missing-node")
    check(None)  # A stale symlink must fail closed.
print("PASS: six charger-bus identity cases; no I2C access")
