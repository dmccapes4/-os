"""Resolve explicit reviewed roots from modules.dep, then pin every file hash.

Run on the target. Writes JSON to stdout; does not load any module.
Regeneration is a deliberate maintenance step, never part of boot.
"""
import hashlib
import json
import os
from pathlib import Path

kernel = '7.3.0-rc4-kangaroo-fogona+'
assert os.uname().release == kernel
base = Path('/lib/modules') / kernel
deps = {}
for line in (base / 'modules.dep').read_text().splitlines():
    path, rest = line.split(':', 1)
    deps[path] = rest.split()
def name(path):
    return Path(path).name.split('.ko')[0].replace('-', '_')
by_name = {}
for path in deps:
    n = name(path)
    # The qualified modules override the user's identical /extra copies.
    if n not in by_name or path.startswith('updates/krotoa/'):
        by_name[n] = path
roots = {
    'boot': [
        # Board buses, regulators, monitoring, fuel gauge before charger.
        'i2c_qcom_geni', 'qcom_spmi_adc5', 'qcom_spmi_temp_alarm',
        'qcom_stats', 'rtc_pm8xxx', 'icc_bwmon', 'socinfo', 'qcom_wdt',
        'cw2217_readonly', 'krotoa_charger', 'chipone_icnl9916', 'reset_gpio',
        # QMI opens an AF_QIPCRTR socket; this runtime dependency is absent
        # from modules.dep. Register QRTR before any remoteproc QMI client.
        'rmtfs_mem', 'qrtr', 'qrtr_smd', 'qcom_q6v5_pas', 'qcom_pd_mapper', 'fastrpc',
        # Retain the existing audio stack. Its physical output is unqualified.
        'pinctrl_sm6115_lpass_lpi', 'lpasscc_sm6115', 'soundwire_qcom',
        'snd_soc_lpass_va_macro', 'snd_soc_lpass_rx_macro', 'snd_soc_lpass_tx_macro',
        'snd_soc_wcd937x', 'snd_soc_wcd937x_sdw', 'snd_soc_aw88261',
        'snd_soc_sc8280xp', 'q6apm_lpass_dais', 'q6apm_dai', 'q6prm_clocks',
        # Requested firmware consumers. Cameras remain outside this base list.
        'hci_uart', 'qcom_iris', 'ipa',
        # Cellular packet multiplexing over the IPA network interface.
        'rmnet',
    ],
    'crypto': ['af_alg', 'algif_hash', 'algif_skcipher', 'md5', 'des_generic'],
    'wifi': ['ath10k_snoc'],
}
profiles = {}
for profile, names in roots.items():
    seen, visiting, paths = set(), set(), []
    def visit(path):
        if path in seen:
            return
        assert path not in visiting, 'Dependency cycle'
        visiting.add(path)
        for dep in deps[path]:
            visit(by_name[name(dep)])
        visiting.remove(path)
        seen.add(path)
        paths.append(path)
    for n in names:
        visit(by_name[n])
    profiles[profile] = [{'name': name(path), 'path': path,
                          'sha256': hashlib.sha256((base / path).read_bytes()).hexdigest()}
                         for path in paths]
print(json.dumps({'serial': 'ZL8324ZNRK', 'kernel': kernel, 'roots': roots, 'profiles': profiles}, indent=2))
