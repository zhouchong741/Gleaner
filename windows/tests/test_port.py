"""Offline integration checks. No scanner, account, real library, API key or printer."""
import http.client
import json
import threading
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'shiti'), str(ROOT/'windows/workers'), str(ROOT/'windows')]
from PIL import Image
import documents
import mock_capture
import ocr
import stage
import storage
import backup_repo
import backup
import cloud_vault
import platform_io
from test_backup_repo import record


class Portable(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='Gleaner test ')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        env = patch.dict(os.environ, SHITI_HOME=str(self.root), SHITI_MOCK_SCANNER='1',
                         SHITI_MOCK_STATE=str(self.root/'scenario'))
        env.start()
        self.addCleanup(env.stop)
        import engine
        self.eng = engine
        swap=patch.multiple(engine,HOME=self.root,LIB=self.root/'papers',BIN=self.root/'tools')
        swap.start()
        self.addCleanup(swap.stop)
        engine.ensure_storage()

    def set_state(self,name):
        (self.root/'scenario').write_text(name,encoding='utf8')

    def test_manifest_includes_no_account_or_library(self):
        stage.payload(self.root/'distribution')
        files=list((self.root/'distribution').rglob('*'))
        self.assertTrue(any(p.name=='platform_io.py' for p in files))
        self.assertFalse(any(p.name in ('archive.json','session.json','papers','data','.env') for p in files))

    def test_build_rejects_extra_files(self):
        app = self.root/'application'
        app.mkdir()
        (app/'Gleaner.exe').write_bytes(b'fixture')
        (app/'.gleaner-build').write_text(stage.fingerprint(app),encoding='ascii')
        stage.verify(app)
        (app/'archive.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):
            stage.verify(app)

    def test_device_selection_and_check_are_read_only(self):
        eng=self.eng
        usb,lan=eng.scanner_query()
        self.assertEqual((usb['transport'],lan['transport']),('usb','network'))
        self.assertNotEqual(usb['id'],lan['id'])
        self.assertEqual(eng.scanner_query(lan['id'])['depth'],8)
        self.set_state('network')
        with self.assertRaises(RuntimeError): eng.scanner_query(usb['id'])
        self.assertEqual(eng.scanner_query(preferred=usb['id']),[lan])
        self.set_state('busy')
        with self.assertRaises(RuntimeError): eng.scanner_query(lan['id'])
        self.assertEqual(list(eng.LIB.iterdir()),[])

    def test_interruption_timeout_and_damaged_scan(self):
        eng=self.eng
        item=eng.scanner_query()[0]
        for state in ('timeout','interrupted','damaged'):
            self.set_state(state)
            with self.assertRaises((ValueError,RuntimeError)):
                eng.scan(dict(scanner=item['id']))
            if state=='timeout':
                self.assertEqual(list(eng.LIB.iterdir()),[])
        self.assertEqual(len(list(eng.LIB.glob('*/originals/*.tiff'))),2)

    def test_scan_ocr_recrop_and_original_export(self):
        eng=self.eng
        usb,lan=eng.scanner_query()
        events=[]
        def recognize(path,root):
            return ocr.recognize(path)
        with patch.object(eng.analyze,'vision',side_effect=recognize), patch.object(eng,'native',return_value=Path(sys.executable)):
            p=eng.scan(dict(scanner=usb['id'],title='测试'),progress=events.append)
            self.assertEqual(p['stage'],'prepared')
            self.assertGreaterEqual(p['ocr'],3)
            self.assertGreater(p['rect'][1],0)
            self.assertEqual(events[-1].stage,'done')
            self.assertEqual([e.percent for e in events if e.percent],list(range(10,101,10)))
            self.set_state('no-progress')
            events.clear()
            other=eng.scan(dict(group=p['id'],scanner=lan['id']),progress=events.append)
            self.assertEqual(other['part'],2)
            self.assertFalse(any(e.percent for e in events))
            ready=eng.identify(other['id'], other['body'], local_only=True, key_provider=self.fail)
            self.assertEqual(ready['stage'],'ready')
            self.assertEqual(ready['model'],'离线模拟样题')
            self.assertEqual(ready['total'],7)
            self.assertGreater(ready['selected'],0)
            root=eng.LIB/p['id']
            eng.prepare(root,rect=[0,.12,1,1])
        with tempfile.TemporaryDirectory() as output:
            path=Path(output)/'原卷.pdf'
            with self.assertRaises(ValueError): documents.export(self.root,[p['id']],path)
            documents.export(self.root,[other['id'],p['id']],path)
            documents.verify(path,2)
        with Image.open(root/'original.png') as im:
            self.assertEqual(im.getpixel((1045,350)),(223,32,32))

    def test_original_images_preserve_orientation_and_page_order(self):
        import pypdfium2 as pdf
        paths=[self.root/'一', self.root/'二']
        exif=Image.Exif()
        exif[274]=6
        Image.new('RGB',(250,400),'red').save(paths[0],'JPEG',exif=exif)
        Image.new('RGB',(300,400),'green').save(paths[1],'PNG')
        dest=self.root/'test.pdf'
        documents.convert(paths,dest)
        with pdf.PdfDocument(dest) as doc:
            self.assertEqual(len(doc),2)
            self.assertGreater(doc[0].get_width(),doc[0].get_height())
            self.assertLess(doc[1].get_width(),doc[1].get_height())

    def test_snapshot_paths_keep_original_scope(self):
        for prefix in ('/private/tmp/gleaner-snapshot-abc/', 'C:\\Users\\测试\\gleaner-snapshot-abc\\'):
            self.assertTrue(backup_repo._snapshot(record(1,paths=[prefix+'papers',prefix+'archive.json'])))
            self.assertIsNone(backup_repo._snapshot(record(1,paths=[prefix+'papers','/other/archive.json'])))
        self.assertIsNone(backup_repo._snapshot(record(1,hostname='different-app')))
        self.assertIsNone(backup_repo._snapshot(record(1,paths=['../papers','../archive.json'])))

    def test_host_pipe_and_packaged_service(self):
        # Use the packaged service in the Windows suite, with no real profile or credentials.
        package = Path(sys.executable).resolve().parents[1]/'Paper'
        root = package if (package/'shiti/server.py').is_file() else ROOT
        home = self.root/'临时资料'
        env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root),
                   LOCALAPPDATA=str(self.root), SHITI_HOME=str(home), SHITI_DESKTOP_BACKUP='1',
                   SHITI_ACCOUNT='1', SHITI_REQUIRE_HOME='0')
        args = [sys.executable,'-s','-E','-B','-X','utf8',root/'shiti/server.py','--desktop','--host-pipe']
        with subprocess.Popen(args, cwd=root, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as proc:
            timer = threading.Timer(45, proc.kill)
            timer.start()
            try:
                self.assertTrue(proc.stdout.readline().strip()==b'R')
                proc.stdin.write(b'{"session":null}\r\n')
                proc.stdin.flush()
                info = json.loads(proc.stdout.readline())
                self.assertTrue(info['owned'])
                def call(action, post=False):
                    client = http.client.HTTPConnection('127.0.0.1', info['port'], timeout=15)
                    try:
                        client.request('POST' if post else 'GET','/'+info['token']+'/'+action,
                                       body=b'{}' if post else None, headers={'X-Shiti':'1'})
                        res = client.getresponse()
                        self.assertEqual(res.status,200)
                        return json.loads(res.read())
                    finally:
                        client.close()
                self.assertTrue(call('ping')['ok'])
                self.assertEqual(call('library')['library'],[])
                status = call('backupStatus')
                self.assertTrue(status['account']['available'])
                self.assertFalse(status.get('error'))
                self.assertEqual(len(call('scanners',True)),2)
                self.assertTrue(call('quit',True)['ok'])
                self.assertEqual(proc.wait(timeout=10),0)
            finally:
                timer.cancel()
                if proc.poll() is None:
                    proc.kill()

    def test_private_backup_identity_and_color_check(self):
        root = self.root/'private'
        device = backup._device_id(root)
        self.assertEqual(backup._device_id(root),device)
        self.assertTrue(platform_io.private(root/'.device-id'))
        file = self.root/'gray.png'
        Image.new('L',(400,500),240).save(file)
        with self.assertRaises(ValueError):
            self.eng.read_input(file, require_color=True)
        self.assertEqual(self.eng.read_input(file).mode,'RGB')

    def test_copy_lock_and_collision(self):
        source=self.root/'库 A'
        source.mkdir()
        (source/'papers').mkdir()
        (source/'archive.json').write_bytes(b'{"rev":1,"data":{}}')
        (source/'session.json').write_bytes(b'private fixture')
        target=self.root/'库 B'
        with open(source/'service.lock','a',opener=platform_io.open_regular) as lock:
            platform_io.exclusive(lock)
            with self.assertRaises(BlockingIOError): storage.migrate(source,target)
        storage.migrate(source,target)
        self.assertFalse((target/'session.json').exists())
        self.assertEqual((target/'archive.json').read_bytes(),(source/'archive.json').read_bytes())
        with self.assertRaises(ValueError): storage.migrate(source,target)
        with self.assertRaises(ValueError): storage.migrate(source,source/'nested')

    def test_process_probe_does_not_terminate_child(self):
        with subprocess.Popen([sys.executable,'-B','-c','import time; time.sleep(15)']) as child:
            try:
                platform_io.require_process(child.pid)
                self.assertIsNone(child.poll())
            finally:
                child.terminate()
                child.wait()
            with self.assertRaises(ProcessLookupError): platform_io.require_process(child.pid)

    def test_cloud_wire_compatibility(self):
        key,secret=os.urandom(32),os.urandom(40)
        sealed=cloud_vault._windows_crypt('seal',key,secret)
        self.assertEqual(cloud_vault._windows_crypt('open',key,sealed),secret)
        with self.assertRaises(RuntimeError):
            cloud_vault._windows_crypt('open',os.urandom(32),sealed)
        if sys.platform=='darwin' and shutil.which('swiftc'):
            binary=self.root/'cloud-vault'
            subprocess.run(['swiftc',ROOT/'shiti/launcher/CloudVault.swift','-o',binary],check=True,timeout=90)
            with patch.object(cloud_vault,'HELPER',binary):
                self.assertEqual(cloud_vault._crypt('open',key,sealed),secret)
                mac=cloud_vault._crypt('seal',key,secret)
                self.assertEqual(cloud_vault._windows_crypt('open',key,mac),secret)


if __name__=='__main__':
    unittest.main()
