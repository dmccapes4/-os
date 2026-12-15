import ast
import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path
import string
import struct
import sys
import unittest
import tempfile
import threading
from types import SimpleNamespace
from unittest.mock import patch, mock_open
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'gadget/handheld/pad'),str(ROOT/'gadget/handheld/menu')]
def load(name,path):
 spec=importlib.util.spec_from_loader(name,SourceFileLoader(name,str(ROOT/path)))
 mod=importlib.util.module_from_spec(spec);sys.modules[name]=mod;spec.loader.exec_module(mod);return mod
osk=load('osk_popup','gadget/handheld/pad/osk_popup.py')
ble=load('field_ble','gadget/handheld/scripts/adelaine_le.py')
cam=load('field_cam','fleet/adelaine/bin/adelaine-camera-device')
worker=load('field_worker','fleet/adelaine/bin/adelaine-camera-worker')
hot=load('field_hot','krotoa/terminal/krotoa-hotspot-ctl')
from wifi_nm import privilege_wrap, SavedWifi
import system_ops
from gadget_sudo_askpass import token_for
class FieldRecovery(unittest.TestCase):
 def test_all_printable_keyboard_chars(self):
  chars={c for grid in [osk.GRID_LOWER,osk.GRID_SHIFT,osk.GRID_SYMBOLS] for row in grid for c in row}
  self.assertTrue(set(string.printable[:95]) <= chars)
 def test_empty_go_is_submit(self):
  s=osk.PopupState(row=4,col=8);s.activate_primary();self.assertTrue(s.submitted);self.assertEqual(s.text,'')
 def test_network_does_not_force_noninteractive_sudo(self):
  self.assertEqual(privilege_wrap(['nmcli','connection','up','test']),['nmcli','connection','up','test'])
 def test_saved_curly_apostrophe_hotspot_is_listed(self):
  phone=SavedWifi('Phone profile','Dylan McCapes’s iPhone',True,20)
  with patch.object(system_ops,'list_saved',return_value=[phone]),patch.object(system_ops,'_run',return_value=SimpleNamespace(stdout='')),patch.object(system_ops,'list_ble_devices',return_value=[]):
   links=system_ops.list_mobile_links()
  self.assertTrue(any(x.kind=='hotspot' and x.target=='Phone profile' for x in links))
 def test_button_password_tokens(self):
  sequence=[(3,17,-1),(3,17,1),(3,17,-1),(3,17,1),(1,304,1),(1,304,1),(1,305,1)]
  self.assertEqual([token_for(*event) for event in sequence],['up','down','up','down','b','b','a'])
  self.assertIsNone(token_for(1,304,0))
 def test_missing_gatt_is_explicit(self):
  conn=ble.Bluetooth('B8:27:EB:0B:38:78')
  with patch.object(ble.subprocess,'Popen'),patch.object(conn,'exchange',side_effect=[('',None),('char value handle: 0x0018, uuid: '+ble.CMD_UUID,None)]):
   with self.assertRaisesRegex(RuntimeError,'characteristic missing'):conn.open()
 def test_ble_long_read_honors_offset(self):
  tree=ast.parse((ROOT/'fleet/adelaine/bin/adelaine-ble-agent').read_text())
  cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Characteristic')
  fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='ReadValue');fn.decorator_list=[]
  ns={'dbus':SimpleNamespace(Array=lambda v,**kw:list(v))}
  exec(compile(ast.Module(body=[fn],type_ignores=[]),'<ReadValue>','exec'),ns)
  obj=SimpleNamespace(value=list(range(100)))
  self.assertEqual(ns['ReadValue'](obj,{'offset':80}),list(range(80,100)))
  self.assertEqual(ns['ReadValue'](obj,{'offset':100}),[])
 def test_adelaine_menu_uses_control_service(self):
  with patch.object(system_ops.Path,'exists',return_value=True),patch.object(system_ops.Path,'read_text',return_value='B8:27:EB:0B:38:78'),patch.object(system_ops,'ensure_bt_powered'),patch.object(system_ops,'_run',return_value=SimpleNamespace(returncode=0,stdout='ok status ready',stderr='')) as run:
   result=system_ops.pair_and_connect_ble(system_ops.BleDevice('B8:27:EB:0B:38:78','adelaine'))
  self.assertIn('verified',result)
  self.assertIn('/scripts/adelaine_ble_cmd.py',run.call_args.args[0])
 def test_metadata_node_rejected(self):
  def query(fd,op,data):struct.pack_into('II',data,84,0x80000000,0x04800000)
  with patch('builtins.open',mock_open()),patch.object(cam.fcntl,'ioctl',side_effect=query):self.assertFalse(cam.capture_device('/dev/video1'))
 def test_capture_node_accepted(self):
  def query(fd,op,data):struct.pack_into('II',data,84,0x80000000,0x04000001)
  with patch('builtins.open',mock_open()),patch.object(cam.fcntl,'ioctl',side_effect=query):self.assertTrue(cam.capture_device('/dev/video0'))
 def test_staged_collision_preserves_both_images(self):
  with tempfile.TemporaryDirectory() as d:
   base=Path(d);(base/'images').mkdir();stage=base/'.frames';stage.mkdir()
   (base/'images/4053.jpg').write_bytes(b'original');(stage/'4053.jpg').write_bytes(b'recovered')
   with patch.object(worker,'BASE',base):worker.publish(stage,recover=True)
   self.assertEqual((base/'images/4053.jpg').read_bytes(),b'original')
   self.assertEqual((base/'images/4054.jpg').read_bytes(),b'recovered')
   self.assertEqual((base/'next_id').read_text().strip(),'4055')
   self.assertFalse(list(stage.glob('*.jpg')))
 def test_radio_action_does_not_block_input_loop(self):
  radio=load('field_radio','gadget/handheld/pad/radio_deck.py')
  entered=threading.Event();release=threading.Event()
  def command(action):
   entered.set();release.wait(2);return 'ok status'
  state=radio.RadioState(options=[radio.RadioOption('status','Status')])
  fake=SimpleNamespace(display=SimpleNamespace(flip=lambda:None))
  with patch.object(radio,'pygame',fake),patch.object(radio,'render_radio'):
   try:
    self.assertEqual(radio._activate_face(state,'A',command,None),(False,True))
    self.assertTrue(entered.wait(1));self.assertTrue(state.busy)
   finally:release.set()
 def test_wifi_ready_waits_for_radio_transition(self):
  states=[SimpleNamespace(returncode=0,stdout='20 (unavailable)',stderr=''),SimpleNamespace(returncode=0,stdout='30 (disconnected)',stderr='')]
  with patch.object(hot,'run',side_effect=states) as run,patch.object(hot.time,'sleep'):
   hot.wait_wifi_ready()
  self.assertEqual(run.call_count,2)
 def test_hotspot_enables_radio_before_activation(self):
  calls=[]
  with patch.object(hot,'wait_wifi_ready'),patch.object(hot,'require_root'),patch.object(hot,'run',side_effect=lambda *a,**kw:calls.append(a)),patch.object(hot,'get_status',return_value={'active':True,'state':'ON','ip':'10.42.0.1'}):hot.set_hotspot(True)
  self.assertEqual(calls[0],('nmcli','radio','wifi','on'))
  self.assertFalse(any('enable' in c for c in calls))
 def test_hotspot_inactive_is_failure(self):
  with patch.object(hot,'wait_wifi_ready'),patch.object(hot,'require_root'),patch.object(hot,'run'),patch.object(hot,'get_status',return_value={'active':False,'state':'OFF','ip':''}):
   with self.assertRaises(RuntimeError):hot.set_hotspot(True)
if __name__=='__main__':unittest.main()
