"""Offline cloud uploads with a real child, isolated HOME and generated sessions."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE))
import backup
from test_backup import library, SAVED


class Offline(backup.CloudRepository):
    """Keep worker validation and packing, but send data only to a temporary folder."""
    def _run(self, *args, **kwargs):
        raise AssertionError('unexpected network operation')

    def backup(self, stage):
        if self.session['username'] == 'expired':
            raise backup.Unauthorized(self.session['secret'])
        shutil.copytree(stage, Path.home()/'remote')
        return dict(SAVED, library=self.library)

    def retain(self, ident):
        if ident != SAVED['id']:
            raise ValueError

    def restore(self, ident, stage):
        shutil.copytree(Path.home()/'remote', stage, dirs_exist_ok=True)


def session(user='offline_test'):
    return dict(username=user, id=secrets.token_hex(16), token=secrets.token_hex(32),
                secret=secrets.token_urlsafe(32))


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob('*') if p.is_file()}


class CloudWorkerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.folder = self.home/'data'
        self.primary = self.home/'primary'
        self.primary.write_text(str(self.folder))
        library(self.folder, 1)
        self.root = self.home/'.local/share/gleaner/libraries'
        self.account = session()
        worker = self.home/'worker.py'
        worker.write_text(
            'import sys, runpy\n'
            f'sys.path.insert(0, {str(SOURCE)!r})\n'
            'import cloud_account\n'
            'from test_cloud_worker import Offline\n'
            'cloud_account.CloudRepository = Offline\n'
            f'runpy.run_path({str(SOURCE/"backup.py")!r}, run_name="__main__")\n')
        for guard in (patch.dict(os.environ, HOME=str(self.home), SHITI_HOME=str(self.folder)),
                      patch.object(backup.CloudRepository, 'configured', return_value=True),
                      patch.object(backup, 'STATE_ROOT', self.root),
                      patch.object(backup, '__file__', str(worker))):
            guard.start()
            self.addCleanup(guard.stop)

    def open(self, account, root=None, **kwargs):
        return backup.Backups(self.folder, threading.Lock(), session=account, root=root or self.root,
                              primary=self.primary, restore_root=self.home/'restore'/'copies',
                              factory=lambda _: Mock(configured=lambda: True), **kwargs)

    def test_consent_bound_to_account_library_and_login(self):
        legacy = self.open(None)
        self.assertEqual(legacy.library, '')
        self.assertFalse((self.root/'.device-id').exists())
        legacy.action('backupToggle', dict(enabled=True, confirmed=True))
        service = self.open(self.account)
        self.assertFalse(service.enabled)
        self.assertEqual(service.library, service.state.name)
        marker = (self.root/'.device-id').read_bytes()
        wanted = hashlib.sha256(b'offline_test\0'+marker+b'\0'+os.fsencode(self.folder)).hexdigest()[:32]
        self.assertEqual(service.state.name, wanted)
        self.assertNotEqual(service.state, legacy.state)
        with self.assertRaises(ValueError):
            service.action('backupToggle', dict(enabled=True))
        backup._write(service.state/'settings.json', dict(enabled=True, confirmed=True))
        self.assertFalse(self.open(self.account).enabled)
        service.action('backupToggle', dict(enabled=True, confirmed=True))
        self.assertTrue(self.open(self.account).enabled)
        other = self.open(session('other_user'))
        self.assertNotEqual(other.state, service.state)
        self.assertFalse(other.enabled)
        launch = Mock()
        relogin = self.open(session(), launch=launch)
        self.assertEqual(relogin.state, service.state)
        self.assertFalse(relogin.enabled)
        relogin.tick(exiting=True)
        launch.assert_not_called()
        service.action('backupToggle', dict(enabled=False))
        self.assertFalse(self.open(self.account).enabled)
        self.assertTrue(self.open(None).enabled)
        self.folder = self.home/'second'
        library(self.folder, 1)
        second = self.open(self.account)
        self.assertEqual(second.library, second.state.name)
        self.assertNotEqual(second.state, service.state)
        self.assertFalse(second.enabled)

    def test_same_account_and_default_path_use_distinct_device_libraries(self):
        first = self.open(self.account)
        root = self.home/'device-two'
        second = self.open(session(), root)
        self.assertNotEqual(first.library, second.library)
        self.assertEqual(first.library, self.open(session()).library)
        self.assertEqual(second.library, self.open(session(), root).library)
        self.assertEqual(first.repo.library, first.library)
        self.assertEqual(second.repo.library, second.library)
        self.assertEqual(second.state.name, second.library)
        self.assertEqual(first.state.name, first.library)

    def test_only_admin_seeded_account_has_untagged_primary(self):
        legacy = self.open(None)
        legacy.action('backupToggle', dict(enabled=True, confirmed=True))
        seed = dict(last=SAVED, summary=dict(pages=1), verified={}, records=dict(rev=1))
        backup._write(legacy.state/'result.json', seed)
        old = files(legacy.state)
        state = backup._account_state(self.root, self.account['username'], self.folder)
        backup._safe_dir(state)
        self.assertEqual(self.open(self.account).library, state.name)
        backup._write(state/'result.json', dict(last=dict(library='')))
        self.assertEqual(self.open(self.account).library, state.name)
        backup._write(state/'result.json', seed)
        self.primary.unlink()
        migrated = self.open(self.account)
        self.assertEqual(migrated.library, '')
        self.assertEqual(migrated.last, SAVED)
        self.assertEqual(migrated.summary, seed['summary'])
        self.assertFalse(migrated.enabled)
        self.assertFalse((state/'settings.json').exists())
        self.assertIsNone(self.open(session('other_user')).last)
        self.assertTrue(self.open(session(), self.home/'device-two').library)
        self.assertEqual(self.upload(self.account)['last']['library'], '')
        self.assertEqual(files(legacy.state), old)

    def test_marker_created_once_and_invalid_markers_are_not_overwritten(self):
        with ThreadPoolExecutor(8) as pool:
            values = set(pool.map(backup._device_id, [self.root]*16))
        self.assertEqual(len(values), 1)
        marker = self.root/'.device-id'
        self.assertRegex(marker.read_text(), '^[a-f0-9]{32}$')
        self.assertEqual(marker.stat().st_mode & 0o077, 0)
        marker.write_bytes(b'invalid')
        with self.assertRaises(RuntimeError):
            self.open(self.account)
        self.assertEqual(marker.read_bytes(), b'invalid')
        marker.unlink()
        marker.symlink_to(self.primary)
        with self.assertRaises(OSError):
            self.open(self.account)

    def upload(self, account):
        service = self.open(account)
        with patch('backup.subprocess.Popen', wraps=subprocess.Popen) as spawn:
            service.action('backupNow', {'confirmed': True})
        args, options = spawn.call_args
        proc = service.processes[0]
        self.assertEqual(proc.wait(timeout=30), 0)
        self.assertEqual(args[0][-1], '--cloud')
        self.assertEqual(options['stdin'], subprocess.PIPE)
        self.assertTrue(proc.stdin.closed)
        self.assertEqual(options['stderr'], subprocess.DEVNULL)
        self.assertEqual(options['stdout'], subprocess.DEVNULL)
        result = service.status()
        for value in account.values():
            self.assertNotIn(value, repr((args, options, result)))
            self.assertFalse(any(value.encode() in data for data in files(service.state).values()))
        return result

    def test_real_worker_roundtrip_private_input(self):
        before = files(self.folder)
        result = self.upload(self.account)
        self.assertFalse(result['error'] or result['dirty'] or result['enabled'])
        self.assertEqual(result['last']['id'], SAVED['id'])
        self.assertEqual(result['summary']['pages'], 1)
        self.assertIsNone(self.open(None).last)
        self.assertIsNone(self.open(session('other_user')).last)
        self.assertEqual(self.open(session()).last, result['last'])
        restored = backup.restore_copy(Offline('', self.account), SAVED['id'], self.home/'restore'/'copies')
        self.assertEqual(files(Path(restored['path'])), before)
        self.assertEqual(files(self.folder), before)

    def test_expired_session_does_not_expose_error_detail(self):
        result = self.upload(session('expired'))
        self.assertEqual(result['error'], backup.EXPIRED)
        self.assertTrue(result['dirty'])
        self.assertFalse((self.home/'remote').exists())

    def test_worker_rejects_invalid_input_without_legacy_fallback(self):
        args = ['a'*32, 'b'*32, 'a'*32, '--cloud']
        payload = backup._session_payload(self.account)
        oversized = payload + b' ' * backup.SESSION_LIMIT
        with patch('backup.transfer') as transfer, patch('backup.Repository') as legacy:
            for raw in (b'', b'null', b'{', b'[]', b'{}', oversized,
                        json.dumps(dict(self.account, password='unexpected')).encode(),
                        json.dumps(dict(self.account, id='invalid')).encode()):
                stream = BytesIO(raw)
                self.assertEqual(backup._worker(args, stream), 2)
                self.assertLessEqual(stream.tell(), backup.SESSION_LIMIT + 1)
            for malformed in (args + ['extra'], args[:3] + ['--other'], ['../'] + args[1:],
                              args[:2] + ['', '--cloud'],
                              args[:2] + ['c'*32, '--cloud']):
                self.assertEqual(backup._worker(malformed, BytesIO(payload)), 2)
            transfer.assert_not_called()
            legacy.assert_not_called()
            self.assertEqual(backup._worker(args, BytesIO(payload)), 0)
            self.assertEqual(transfer.call_args.args[2].session, self.account)
            self.assertEqual(backup._worker(args[:2] + [''], None), 0)
            legacy.assert_called_once_with('')
        with patch('backup.subprocess.Popen') as spawn:
            with self.assertRaises(ValueError):
                backup._launch(self.root, args[1], '', dict(self.account, secret='\U00010000'*1024))
            spawn.assert_not_called()


if __name__ == '__main__':
    unittest.main()
