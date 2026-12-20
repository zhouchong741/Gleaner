"""Offline scheduler and recovery tests using real local snapshots and simulated uploads."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backup


PAGE = 'd' * 20
SAVED = dict(id='a' * 64, library='', time='2026-12-18T12:00:00Z', size=100)
OTHER = dict(SAVED, id='b' * 64, library='c' * 32)


def library(folder, rev):
    page = folder/'papers'/PAGE
    (page/'deepseek').mkdir(parents=True)
    (page/'page.json').write_text(json.dumps(dict(id=PAGE, stage='ready')))
    for file in ('body.png', 'preview.jpg', 'deepseek/AI实卷校对.html', 'deepseek/review.json'):
        (page/file).write_bytes(b'fixture')
    (folder/'archive.json').write_text(json.dumps(dict(rev=rev, data=dict(pages={PAGE: {}}))))
    (folder/'废纸篓').mkdir()
    (folder/'废纸篓'/'deleted').write_bytes(b'deleted')


class BackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='拾题备份测试 ')
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.data = self.home/'data'
        self.restore = self.home/'backup'/'恢复'
        self.primary = self.home/'primary'
        self.primary.write_text(str(self.data) + '\n')
        library(self.data, 1)
        self.image = self.data/'papers'/PAGE/'body.png'
        self.now = 1800000000
        self.repo = Mock(spec=backup.Repository)
        self.repo.configured.return_value = True
        self.repo.backup.return_value = SAVED
        self.repo.snapshots.return_value = [OTHER, SAVED]
        self.repo.restore.side_effect = lambda ident, stage: library(stage, 9)
        self.jobs = []
        # Simulated child PIDs must never reach the operating system.
        probe = patch('backup.os.kill')
        self.probe = probe.start()
        self.addCleanup(probe.stop)
        self.service = self.open()

    def open(self, folder=None, **kwargs):
        return backup.Backups(folder or self.data, threading.Lock(), root=self.home/'states',
                              primary=self.primary, restore_root=self.restore,
                              factory=lambda name: self.repo, launch=self.launch,
                              clock=lambda: self.now, **kwargs)

    def launch(self, state, ticket, name):
        proc = Mock(pid=12345 + len(self.jobs))
        proc.poll.return_value = None
        self.jobs.append((state, ticket, proc))
        return proc

    def finish(self, index=-1):
        state, ticket, proc = self.jobs[index]
        with patch('backup.time.time', return_value=self.now):
            backup.transfer(state, ticket, self.repo)
        proc.poll.return_value = 0
        self.assertFalse((state/(backup.PREFIX + ticket)).exists())
        return self.service.status()

    def advance(self, seconds):
        self.now += seconds
        self.service.tick()

    def remote(self, action, **params):
        # Join the real worker deterministically, without sleeping or polling.
        threads = []
        thread = threading.Thread

        def spawn(**kw):
            threads.append(thread(**kw))
            return threads[-1]

        with patch('backup.threading.Thread', side_effect=spawn):
            with self.service.mutex:
                self.service.action(action, params)
        threads[0].join(5)
        self.assertFalse(threads[0].is_alive())
        status = self.service.status()
        self.assertEqual(status['phase'], 'idle')
        return status

    def test_backup_requires_deleted_pages_even_without_annotations(self):
        path = self.data/'archive.json'
        record = dict(ids=[PAGE], count=1, wrong=0, title='练习', subject='数学',
                      date='2026-12-19', deletedAt='2026-12-20T08:00:00+08:00')
        state = dict(rev=2, data={}, deleted={PAGE:record})
        path.write_text(json.dumps(state))
        page = self.data/'papers'/PAGE/'page.json'
        page.write_text(json.dumps(dict(id=PAGE, group=PAGE, stage='prepared')))
        stage = self.home/'snapshot'
        stage.mkdir()
        backup.prepare(self.data, stage, backup.fingerprint(self.data))
        self.assertEqual(json.loads((stage/'archive.json').read_text()), state)
        self.assertEqual((stage/'papers'/PAGE/'body.png').read_bytes(), self.image.read_bytes())
        page.write_text(json.dumps(dict(id=PAGE, group='a'*20, stage='prepared')))
        with self.assertRaises(RuntimeError):
            backup.fingerprint(self.data)
        page.unlink()
        with self.assertRaises(RuntimeError):
            backup.fingerprint(self.data)

    def test_five_minutes_from_last_change_and_no_duplicate(self):
        self.assertEqual(self.service.status()['nextAt'], (self.now + 300) * 1000)
        self.advance(299)
        self.image.write_bytes(b'new scan')
        self.service.changed()
        self.advance(299)
        self.assertFalse(self.jobs)
        self.advance(1)
        self.assertEqual(self.service.status()['phase'], 'backup')
        self.assertFalse(self.finish()['dirty'])
        self.service = self.open()
        self.assertEqual(self.service.status()['last'], SAVED)
        self.service.changed()  # notification without a change on disk
        self.advance(300)
        self.assertEqual(len(self.jobs), 1)
        self.assertFalse(self.service.status()['dirty'])
        self.image.write_bytes(b'changed while closed')
        self.assertTrue(self.open().status()['dirty'])

    def test_toggle_persists_manual_still_works(self):
        self.service.action('backupToggle', dict(enabled=False))
        self.service = self.open()
        self.assertFalse(self.service.status()['enabled'])
        self.assertEqual(self.service.status()['nextAt'], 0)
        self.advance(600)
        self.service.tick(exiting=True)
        self.assertFalse(self.jobs)
        self.service.action('backupNow', {})
        self.assertFalse(self.finish()['dirty'])
        self.service.action('backupNow', {})  # explicit request even if unchanged
        self.finish()
        self.image.write_bytes(b'edited')
        self.service.changed()
        self.service.action('backupToggle', dict(enabled=True))
        self.advance(299)
        self.assertEqual(len(self.jobs), 2)
        self.advance(1)
        self.assertEqual(len(self.jobs), 3)
        self.assertTrue(self.finish()['enabled'])

    def test_upload_is_private_copy_and_edits_stay_pending(self):
        (self.data/'session.json').touch()
        (self.data/'tools').mkdir()
        (self.data/'tools'/'secret').touch()
        self.service.action('backupNow', {})
        with self.assertRaises(RuntimeError):
            self.service.action('backupNow', {})
        state, ticket, _ = self.jobs[0]
        copy = state/(backup.PREFIX + ticket)
        self.assertEqual({f.name for f in copy.iterdir()}, {'archive.json', 'papers', '废纸篓'})
        self.assertEqual((copy/'废纸篓'/'deleted').read_bytes(), b'deleted')
        self.image.write_bytes(b'edited during upload')
        self.service.changed()
        self.assertEqual((copy/'papers'/PAGE/'body.png').read_bytes(), b'fixture')
        self.assertTrue(self.finish()['dirty'])
        self.advance(299)
        self.assertEqual(len(self.jobs), 1)
        self.advance(1)
        self.assertFalse(self.finish()['dirty'])
        self.assertEqual(self.repo.backup.call_count, 2)

    def test_failed_upload_retries_and_retention_failure_only_warns(self):
        self.repo.backup.side_effect = [OSError('PRIVATE'), SAVED]
        self.service.action('backupNow', {})
        state = self.finish()
        self.assertTrue(state['error'])
        self.assertNotIn('PRIVATE', state['error'])
        self.assertTrue(state['dirty'])
        self.repo.retain.assert_not_called()
        self.advance(299)
        self.assertEqual(len(self.jobs), 1)
        self.repo.retain.side_effect = RuntimeError('PRIVATE')
        self.advance(1)
        state = self.finish()
        self.repo.retain.assert_called_once_with(SAVED['id'])
        self.assertEqual(state['last'], SAVED)
        self.assertFalse(state['dirty'] or state['error'])
        self.assertTrue(state['message'])
        self.assertNotIn('PRIVATE', state['message'])

    def test_failed_manual_upload_of_unchanged_data_survives_restart(self):
        self.repo.backup.side_effect = [SAVED, OSError('offline'), SAVED]
        self.service.action('backupNow', {})
        self.finish()
        self.service.action('backupNow', {})
        self.assertTrue(self.finish()['error'])
        self.service = self.open()
        status = self.service.status()
        self.assertTrue(status['dirty'])
        self.assertTrue(status['error'])
        self.assertEqual(status['last'], SAVED)
        self.advance(300)
        self.assertEqual(len(self.jobs), 3)
        status = self.finish()
        self.assertFalse(status['error'] or status['dirty'])

    def test_exit_flushes_once_and_newer_copy_supersedes_queued_child(self):
        self.service.tick(exiting=True)
        self.service.tick(exiting=True)
        self.assertEqual(len(self.jobs), 1)
        self.service = self.open()
        self.assertEqual(self.service.status()['phase'], 'backup')
        self.image.write_bytes(b'edit before closing')
        self.service.changed()
        self.service.tick(exiting=True)
        self.assertEqual(len(self.jobs), 2)
        self.finish(0)
        self.repo.backup.assert_not_called()
        self.finish(1)
        self.repo.backup.assert_called_once()
        self.assertFalse(self.open().status()['dirty'])

    def test_relaunch_detects_dead_child_and_retries(self):
        self.service.tick(exiting=True)
        self.probe.side_effect = ProcessLookupError
        self.service = self.open()
        state = self.service.status()
        self.assertTrue(state['error'])
        self.assertTrue(state['dirty'])
        self.assertEqual(state['phase'], 'idle')
        self.assertFalse((self.jobs[0][0]/(backup.PREFIX+self.jobs[0][1])).exists())
        self.probe.side_effect = None
        self.advance(300)
        self.assertEqual(len(self.jobs), 2)
        self.assertFalse(self.finish()['dirty'])

    def test_empty_default_library_can_be_saved_without_changing_source(self):
        empty = self.home/'empty'
        (empty/'papers').mkdir(parents=True)
        self.primary.write_text(str(empty))
        self.service = self.open(empty, strict=False)
        self.assertFalse(self.service.status()['dirty'])
        self.service.action('backupNow', {})
        state, ticket, _ = self.jobs[0]
        archive = state/(backup.PREFIX + ticket)/'archive.json'
        self.assertEqual(json.loads(archive.read_text()), dict(rev=0, data={}))
        self.assertFalse((empty/'archive.json').exists())
        self.assertFalse(self.finish()['error'])

    def test_history_requires_known_id_and_restores_to_separate_opt_in_library(self):
        with self.assertRaises(ValueError):
            self.service.action('backupRestore', dict(id=SAVED['id']))
        self.repo.snapshots.return_value = [OTHER, SAVED, dict(SAVED, id='c' * 64)]
        history = self.remote('backupHistory')
        self.assertEqual(history['last'], SAVED)
        self.assertEqual([r['source'] for r in history['snapshots']], ['其他资料库', '当前资料库'])
        for bad in (None, '../path', 'latest', 'a' * 8, 'c' * 64):
            with self.assertRaises(ValueError):
                self.service.action('backupRestore', dict(id=bad))
        self.repo.restore.assert_not_called()
        restored = self.remote('backupRestore', id=OTHER['id'])['restored']
        self.assertEqual(self.open().status()['restored'], restored)
        self.assertEqual(restored['id'], OTHER['id'])
        self.assertRegex(restored['key'], '^[0-9a-f]{32}$')
        folder = Path(restored['path'])
        self.assertEqual(folder, self.restore/restored['key'])
        self.assertEqual(json.loads((folder/'archive.json').read_text())['rev'], 9)
        self.assertEqual(json.loads((self.data/'archive.json').read_text())['rev'], 1)
        other = self.open(folder)
        self.assertNotEqual(other.state, self.service.state)
        self.assertFalse(other.status()['enabled'])
        other.tick(exiting=True)
        self.assertFalse(self.jobs)
        other.action('backupToggle', dict(enabled=True))
        self.assertTrue(self.open(folder).status()['enabled'])

    def test_linked_and_incomplete_restores_never_published(self):
        self.remote('backupHistory')
        for kind in ('link', 'missing', 'extra'):
            def malformed(ident, stage):
                library(stage, 2)
                if kind == 'link':
                    (stage/'papers'/PAGE/'link').symlink_to(self.image)
                elif kind == 'missing':
                    (stage/'papers'/PAGE/'deepseek'/'review.json').unlink()
                else:
                    (stage/'tools').mkdir()
            self.repo.restore.side_effect = malformed
            status = self.remote('backupRestore', id=SAVED['id'])
            self.assertTrue(status['error'])
            self.assertIsNone(status['restored'])
            self.assertFalse(list(self.restore.iterdir()))
            self.assertEqual(self.image.read_bytes(), b'fixture')

    def test_linked_source_refused_and_retried_after_repair(self):
        link = self.data/'废纸篓'/'link'
        link.symlink_to(self.home)
        self.advance(300)
        self.assertTrue(self.service.status()['error'])
        self.assertFalse(self.jobs)
        link.unlink()
        self.advance(300)
        self.assertFalse(self.finish()['dirty'])

    def test_restore_root_cannot_redirect_writes(self):
        self.remote('backupHistory')
        external = self.home/'external'
        external.mkdir(mode=0o700)
        self.restore.parent.mkdir(mode=0o700)
        self.restore.symlink_to(external)
        state = self.remote('backupRestore', id=SAVED['id'])
        self.assertTrue(state['error'])
        self.assertIsNone(state['restored'])
        self.repo.restore.assert_not_called()
        self.assertFalse(list(external.iterdir()))

    def test_unconfigured_never_launches(self):
        self.repo.configured.return_value = False
        self.service = self.open()
        self.service.changed()
        self.service.tick(exiting=True)
        self.assertFalse(self.service.status()['configured'])
        with self.assertRaises(RuntimeError):
            self.service.action('backupNow', {})
        self.assertFalse(self.jobs)
