import importlib.machinery
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch, call

path = Path(__file__).resolve().parents[2] / 'rootfs/usr/local/sbin/krotoa-bluetooth-address'
loader = importlib.machinery.SourceFileLoader('bt_address', str(path))
spec = importlib.util.spec_from_loader(loader.name, loader)
module = importlib.util.module_from_spec(spec)
loader.exec_module(module)
ADDRESS = '02:4B:52:43:00:04'


class BluetoothAddress(unittest.TestCase):
    def test_wrong_handset_is_untouched(self):
        with patch.object(Path, 'read_bytes', return_value=b'OTHER'), patch.object(module, 'command') as command:
            with self.assertRaises(RuntimeError):
                module.main()
            command.assert_not_called()

    def test_existing_identity_is_not_reset(self):
        with patch.object(Path, 'read_bytes', return_value=b'ZL8324ZNRK\0'), \
             patch.dict(module.os.environ, {'KROTOA_BLUETOOTH_ADDRESS': ADDRESS}), \
             patch.object(module, 'controller', return_value='0'), \
             patch.object(module, 'command', return_value=f'addr {ADDRESS} version 10') as command:
            module.main()
            self.assertEqual(command.call_args_list, [call('0', 'info')])

    def test_power_off_then_address_and_rediscover_index(self):
        with patch.object(Path, 'read_bytes', return_value=b'ZL8324ZNRK\0'), \
             patch.dict(module.os.environ, {'KROTOA_BLUETOOTH_ADDRESS': ADDRESS}), \
             patch.object(module, 'controller', side_effect=['0', '1']), \
             patch.object(module, 'command', side_effect=[
                 'addr 00:11:22:33:44:55\ncurrent settings: powered bondable\n',
                 '', '', f'addr {ADDRESS} version 10']) as command:
            module.main()
            self.assertEqual(command.call_args_list, [call('0', 'info'), call('0', 'power', 'off'),
                                                     call('0', 'public-addr', ADDRESS), call('1', 'info')])

    def test_unconfigured_controller_does_not_require_read_info(self):
        with patch.object(Path, 'read_bytes', return_value=b'ZL8324ZNRK\0'), \
             patch.dict(module.os.environ, {'KROTOA_BLUETOOTH_ADDRESS': ADDRESS}), \
             patch.object(module, 'controller', return_value='0'), \
             patch.object(module, 'command', side_effect=[RuntimeError('Invalid Index'), '',
                                                         f'addr {ADDRESS} version 10']) as command:
            module.main()
            self.assertEqual(command.call_args_list, [call('0', 'info'),
                             call('0', 'public-addr', ADDRESS), call('0', 'info')])


if __name__ == '__main__':
    unittest.main()
