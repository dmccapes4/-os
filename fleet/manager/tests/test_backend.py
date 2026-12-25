import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parent/'blessh'))
from backend import Manager, check_archive


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.config={'devices':{'adelaine':{'user':'root','maintenance_host':'10.0.0.241',
                    'identity_file':'~/.ssh/id_adelaine','known_hosts_file':'~/.ssh/known_hosts'}}}
        self.manager=Manager(self.config,self.root,self.root/'state')

    def archive(self, corrupt=False, bad_path=False):
        data=b'print("installer fixture")'
        manifest={'device':'adelaine','architecture':'arm64','files':{'source/file.py':hashlib.sha256(data).hexdigest()}}
        path=self.root/'adelaine.tar.gz'
        with tarfile.open(path,'w:gz') as tar:
            for name,value in [('adelaine/manifest.json',json.dumps(manifest).encode()),
                               ('../escaped' if bad_path else 'adelaine/source/file.py',b'changed' if corrupt else data)]:
                info=tarfile.TarInfo(name);info.size=len(value);tar.addfile(info,io.BytesIO(value))
        return path

    def test_valid_bundle_and_tampered_bundle(self):
        self.assertEqual(check_archive(self.archive(),'adelaine')['architecture'],'arm64')
        with self.assertRaisesRegex(ValueError,'checksum'):check_archive(self.archive(corrupt=True),'adelaine')

    def test_archive_traversal_rejected(self):
        with self.assertRaisesRegex(ValueError,'path'):check_archive(self.archive(bad_path=True),'adelaine')

    def test_maintenance_connection_has_strict_keys_and_no_local_shell(self):
        argv=self.manager.plan('adelaine','status','maintenance')['argv']
        self.assertEqual(argv[0],'ssh');self.assertIn('StrictHostKeyChecking=yes',argv)
        self.assertIn('root@10.0.0.241',argv)
        self.assertNotIn('shell=True',str(argv))

    def test_ble_does_not_try_maintenance(self):
        with patch('fleet_ssh.ssh_args',return_value=['ssh','BLE']) as call:
            self.assertEqual(self.manager.ssh('adelaine','ble'),['ssh','BLE'])
            call.assert_called_once_with('adelaine')
        with self.assertRaises(ValueError):self.manager.ssh('adelaine','automatic')

    def test_delivery_does_not_prepare_or_activate(self):
        self.archive();commands=[]
        def execute(argv,log,stdin=None,**kw):
            commands.append(argv)
            if stdin:self.assertTrue(stdin.read())
        with patch.object(self.manager,'execute',side_effect=execute):
            self.manager.run('adelaine','deliver','maintenance',lambda value:None)
        self.assertEqual(len(commands),2)
        self.assertNotIn(' activate',' '.join(str(x) for x in commands))
        self.assertTrue(self.manager.receipt('adelaine').exists())

    def test_phase_needs_delivery_receipt(self):
        with self.assertRaises(FileNotFoundError):self.manager.plan('adelaine','prepare','maintenance')

    def test_prepare_has_no_implied_retire_and_quotes_path(self):
        self.manager.state.mkdir();self.manager.receipt('adelaine').write_text(json.dumps({'path':'.local/state/fleet-installer/'+'a'*16+'/adelaine'}))
        command=self.manager.plan('adelaine','prepare','maintenance')['argv'][-1]
        self.assertTrue(command.endswith(' prepare'));self.assertNotIn('retire',command)

    def test_unknown_action_rejected_before_execution(self):
        with self.assertRaises(ValueError):self.manager.plan('adelaine','format','maintenance')

    def test_probe_is_a_client_operation(self):
        with self.assertRaisesRegex(ValueError,'Pouch'):self.manager.plan('adelaine','probe','maintenance')

if __name__=='__main__':unittest.main()
