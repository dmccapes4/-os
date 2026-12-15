import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'fleet/common'))
from make_targets import targets

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module

console=load('fleet_console_test','fleet/console/server.py')
keyboard=load('krotoa_keyboard_test','krotoa/terminal/krotoa_keyboard.py')

class FleetUtilities(unittest.TestCase):
    def test_target_listing_includes_custom_and_included_without_running_recipes(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            (root/'Makefile').write_text('include network.mk\n.PHONY: help hello btn-A\nhelp hello btn-A:\n\ttouch unexpected\n')
            (root/'network.mk').write_text('.PHONY: wifi\nwifi:\n\ttouch unexpected\n')
            self.assertEqual(targets(root),['hello','help','wifi'])
            self.assertFalse((root/'unexpected').exists())

    def test_grid_paginates_and_all_buttons_fit_panel(self):
        names=['utility'+str(i) for i in range(15)]
        pages=[keyboard.build_layout(False,False,False,False,'Hotspot','off','make:'+str(i),names) for i in range(2)]
        self.assertEqual([button.action[9:] for page in pages for button in page if button.action.startswith('make-run:')],names)
        for page in pages:
            for button in page:
                x,y,w,h=button.rect
                self.assertGreaterEqual(x,0);self.assertGreaterEqual(y,0)
                self.assertLessEqual(x+w,keyboard.WIDTH);self.assertLessEqual(y+h,keyboard.HEIGHT)

    def test_bluetooth_false_success_is_reported(self):
        with patch.object(console,'remote',return_value={'code':0,'ok':True,'output':'Connected: no'}):
            self.assertFalse(console.action('gadget','ble-connect','AA:BB:CC:DD:EE:FF')['ok'])

    def test_invalid_bluetooth_address_cannot_become_a_command(self):
        with patch.object(console,'remote') as remote:
            with self.assertRaises(ValueError):console.action('gadget','ble-connect','; reboot')
            remote.assert_not_called()

    def test_changed_dhcp_address_is_discovered_without_changing_host_identity(self):
        bad={'code':255,'ok':False,'output':'unreachable'}
        good={'code':0,'ok':True,'output':'ready'}
        with patch.object(console,'ADELAINE_ADDRESS',None), patch.object(console,'run',side_effect=[dict(bad),dict(bad),dict(good)]) as run, patch.object(console,'ble_adelaine',return_value={'ok':True,'output':'ok status ip=10.0.0.240/24'}):
            result=console.remote('adelaine','hostname')
        self.assertTrue(result['ok'])
        argv=run.call_args.args[0]
        self.assertIn('root@10.0.0.240',argv)
        self.assertIn('HostKeyAlias=10.0.0.241',argv)
        self.assertIn('StrictHostKeyChecking=yes',argv)

    def test_adelaine_can_reach_ssh_through_gadget_after_dhcp_discovery(self):
        bad={'code':255,'ok':False,'output':'unreachable'}
        good={'code':0,'ok':True,'output':'ready'}
        with patch.object(console,'ADELAINE_ADDRESS',None), patch.object(console,'run',side_effect=[dict(bad),dict(bad),dict(bad),dict(good)]) as run, patch.object(console,'ble_adelaine',return_value={'ok':True,'output':'ok status ip=10.0.0.240/24'}):
            result=console.remote('adelaine','hostname')
        self.assertTrue(result['ok'])
        self.assertIn('Gadget',result['via'])
        argv=run.call_args.args[0]
        self.assertTrue(any('ProxyCommand=' in item and '10.0.0.159' in item for item in argv))
        self.assertIn('HostKeyAlias=10.0.0.241',argv)

if __name__=='__main__':unittest.main()
