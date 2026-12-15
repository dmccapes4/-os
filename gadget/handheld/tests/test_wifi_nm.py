"""Network discovery must never be limited to remembered profiles."""
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'menu'))
import wifi_nm

class WifiDiscovery(unittest.TestCase):
 def test_scan_includes_unsaved_names_and_escaped_colons(self):
  result=SimpleNamespace(returncode=0,stdout='Breakdown\nCafe Guest\nCafe\\:Patio\nKrotoa\nCafe Guest\n',stderr='')
  with patch.object(wifi_nm,'run_nmcli',return_value=result),patch.object(wifi_nm,'list_saved',side_effect=AssertionError('scan must not consult saved profiles')):
   self.assertEqual(wifi_nm.scan_ssids(),['Breakdown','Cafe Guest','Cafe:Patio','Krotoa'])
 def test_scan_failure_is_visible(self):
  with patch.object(wifi_nm,'run_nmcli',return_value=SimpleNamespace(returncode=10,stdout='',stderr='radio unavailable')):
   with self.assertRaisesRegex(wifi_nm.WifiInputError,'radio unavailable'):wifi_nm.scan_ssids()
 def test_saved_includes_profiles_without_autoconnect(self):
  replies=[SimpleNamespace(returncode=0,stdout='Cafe:802-11-wireless:no:0\nPhone:802-11-wireless:yes:0',stderr=''),SimpleNamespace(returncode=0,stdout='Cafe Guest\n',stderr=''),SimpleNamespace(returncode=0,stdout='My Phone\n',stderr='')]
  with patch.object(wifi_nm,'run_nmcli',side_effect=replies):
   profiles=wifi_nm.list_saved()
  self.assertEqual([p.ssid for p in profiles],['Cafe Guest','My Phone'])
  self.assertFalse(profiles[0].autoconnect)
 def test_commands_use_normal_networkmanager_policy(self):
  self.assertEqual(wifi_nm.privilege_wrap(['nmcli','device','wifi','rescan']),['nmcli','device','wifi','rescan'])
if __name__=='__main__':unittest.main()
