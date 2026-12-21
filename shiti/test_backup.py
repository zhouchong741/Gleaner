"""Offline scheduler and recovery tests using real local snapshots and simulated uploads."""
import json
import shutil
import hashlib
from PIL import Image
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backup
import page_health


PAGE = 'd' * 20
SAVED = dict(id='a' * 64, library='', time='2026-12-18T12:00:00Z', size=100)
OTHER = dict(SAVED, id='b' * 64, library='c' * 32)


def library(folder, rev):
    page = folder/'papers'/PAGE
    (page/'deepseek').mkdir(parents=True)
    image = Image.new('RGB',(60,80),'white')
    for name in ('original.png','original.jpg','body.png','preview.jpg'):
        image.save(page/name)
    body = hashlib.sha256((page/'body.png').read_bytes()).hexdigest()
    meta = dict(id=PAGE,stage='ready',group=PAGE,part=1,created='2026',date='2026-12-19',
                subject='数学',title='练习',body=body)
    (page/'page.json').write_text(json.dumps(meta))
    (page/'body-ocr.json').write_text(json.dumps(dict(sha256=body,rows=[])))
    q = dict(id='1',x=1,y=2,w=3,h=4,status='none',title='一',lines=['1+1'])
    doc = ('<defs id="art"><g id="markedSheet"><image width="900" height="1200"/></g>'
           '<g id="blankSheet"></g></defs>\nconst questions='+json.dumps([q]))
    (page/'deepseek/AI实卷校对.html').write_text(doc)
    (page/'deepseek/review.json').write_text(json.dumps(dict(questions=[q],run=dict(sha256=body))))
    (page/'scanner.log').write_bytes(b'fixture')
    (folder/'archive.json').write_text(json.dumps(dict(rev=rev, data=dict(pages={PAGE: dict(boxes=[])}))))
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
        self.log = self.data/'papers'/PAGE/'scanner.log'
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
        page.write_text(json.dumps(dict(json.loads(page.read_bytes()),stage='prepared')))
        stage = self.home/'snapshot'
        stage.mkdir()
        backup.prepare(self.data, stage, backup.fingerprint(self.data))
        self.assertEqual(json.loads((stage/'archive.json').read_text()), state)
        self.assertEqual((stage/'papers'/PAGE/'scanner.log').read_bytes(), self.log.read_bytes())
        page.write_text(json.dumps(dict(id=PAGE, group='a'*20, stage='prepared')))
        with self.assertRaises(RuntimeError):
            backup.fingerprint(self.data)
        page.unlink()
        with self.assertRaises(RuntimeError):
            backup.fingerprint(self.data)

    def test_five_minutes_from_last_change_and_no_duplicate(self):
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
        self.assertEqual(self.service.status()['nextAt'], (self.now + 300) * 1000)
        self.advance(299)
        self.log.write_bytes(b'new scan')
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
        self.log.write_bytes(b'changed while closed')
        self.assertTrue(self.open().status()['dirty'])

    def test_default_and_legacy_preferences_never_upload_without_consent(self):
        for pref in (None, {'enabled': True}, {'enabled': True, 'confirmed': 1}):
            if pref:
                backup._write(self.service.state/'settings.json', pref)
            self.service = self.open()
            self.assertFalse(self.service.status()['enabled'])
            self.service.changed()
            self.advance(600)
            self.service.tick(exiting=True)
            self.assertFalse(self.jobs)
        self.repo.backup.side_effect = OSError('offline')
        self.service.action('backupNow', {'confirmed': True})
        self.assertTrue(self.finish()['error'])
        self.service = self.open()
        self.advance(600)
        self.service.tick(exiting=True)
        self.assertEqual(len(self.jobs), 1)

    def test_only_explicit_confirmation_allows_upload_or_opt_in(self):
        for value in (False, 1, 'true', None):
            with self.subTest(confirmed=value):
                with self.assertRaises(ValueError):
                    self.service.action('backupToggle', dict(enabled=True, confirmed=value))
                with self.assertRaises(ValueError):
                    self.service.action('backupNow', dict(confirmed=value))
                self.assertFalse(self.service.status()['enabled'])
                self.assertFalse(self.jobs)
        self.assertFalse(self.open().status()['enabled'])

    def test_toggle_persists_manual_still_works(self):
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
        self.service.action('backupToggle', dict(enabled=False))
        self.service = self.open()
        self.assertFalse(self.service.status()['enabled'])
        self.assertEqual(self.service.status()['nextAt'], 0)
        self.advance(600)
        self.service.tick(exiting=True)
        self.assertFalse(self.jobs)
        self.service.action('backupNow', {'confirmed': True})
        self.assertFalse(self.finish()['dirty'])
        self.service.action('backupNow', {'confirmed': True})  # explicit request even if unchanged
        self.finish()
        self.log.write_bytes(b'edited')
        self.service.changed()
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
        self.advance(299)
        self.assertEqual(len(self.jobs), 2)
        self.advance(1)
        self.assertEqual(len(self.jobs), 3)
        self.assertTrue(self.finish()['enabled'])

    def test_upload_is_private_copy_and_edits_stay_pending(self):
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
        (self.data/'session.json').touch()
        (self.data/'tools').mkdir()
        (self.data/'tools'/'secret').touch()
        self.service.action('backupNow', {'confirmed': True})
        with self.assertRaises(RuntimeError):
            self.service.action('backupNow', {'confirmed': True})
        state, ticket, _ = self.jobs[0]
        copy = state/(backup.PREFIX + ticket)
        self.assertEqual({f.name for f in copy.iterdir()}, {'archive.json', 'papers', '废纸篓'})
        self.assertEqual((copy/'废纸篓'/'deleted').read_bytes(), b'deleted')
        self.log.write_bytes(b'edited during upload')
        self.service.changed()
        self.assertEqual((copy/'papers'/PAGE/'scanner.log').read_bytes(), b'fixture')
        self.assertTrue(self.finish()['dirty'])
        self.advance(299)
        self.assertEqual(len(self.jobs), 1)
        self.advance(1)
        self.assertFalse(self.finish()['dirty'])
        self.assertEqual(self.repo.backup.call_count, 2)

    def test_failed_upload_retries_and_retention_failure_only_warns(self):
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
        self.repo.backup.side_effect = [OSError('PRIVATE'), SAVED]
        self.service.action('backupNow', {'confirmed': True})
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
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
        self.repo.backup.side_effect = [SAVED, OSError('offline'), SAVED]
        self.service.action('backupNow', {'confirmed': True})
        self.finish()
        self.service.action('backupNow', {'confirmed': True})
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
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
        self.service.tick(exiting=True)
        self.service.tick(exiting=True)
        self.assertEqual(len(self.jobs), 1)
        self.service = self.open()
        self.assertEqual(self.service.status()['phase'], 'backup')
        self.log.write_bytes(b'edit before closing')
        self.service.changed()
        self.service.tick(exiting=True)
        self.assertEqual(len(self.jobs), 2)
        self.finish(0)
        self.repo.backup.assert_not_called()
        self.finish(1)
        self.repo.backup.assert_called_once()
        self.assertFalse(self.open().status()['dirty'])

    def test_relaunch_detects_dead_child_and_retries(self):
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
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
        self.service.action('backupNow', {'confirmed': True})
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
        other.action('backupToggle', dict(enabled=True, confirmed=True))
        self.assertTrue(self.open(folder).status()['enabled'])

    def test_linked_and_incomplete_restores_never_published(self):
        self.remote('backupHistory')
        for kind in ('link', 'missing', 'extra'):
            def malformed(ident, stage):
                library(stage, 2)
                if kind == 'link':
                    (stage/'papers'/PAGE/'link').symlink_to(self.log)
                elif kind == 'missing':
                    (stage/'papers'/PAGE/'deepseek'/'review.json').unlink()
                else:
                    (stage/'tools').mkdir()
            self.repo.restore.side_effect = malformed
            status = self.remote('backupRestore', id=SAVED['id'])
            self.assertTrue(status['error'])
            self.assertIsNone(status['restored'])
            self.assertFalse(list(self.restore.iterdir()))
            self.assertEqual(self.log.read_bytes(), b'fixture')

    def test_linked_source_refused_and_retried_after_repair(self):
        self.service.action('backupToggle', dict(enabled=True, confirmed=True))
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

    def test_damaged_pages_never_replace_last_good_copy(self):
        self.service.action('backupNow', {'confirmed': True})
        self.finish()
        self.repo.reset_mock()
        page = self.log.parent
        for name in ('original.png','deepseek/review.json','deepseek/AI实卷校对.html',
                     'body.png','body-ocr.json','preview.jpg'):
            file = page/name
            original = file.read_bytes()
            with self.subTest(name=name):
                if name=='original.png':
                    file.unlink()
                    with self.assertRaises(RuntimeError):
                        self.service.action('backupNow', {'confirmed': True})
                    Image.new('RGB',(60,80),'red').save(file)
                else:
                    file.write_bytes(b'{')
                self.service.action('backupNow', {'confirmed': True})
                status = self.finish()
                self.assertEqual(status['last'],SAVED)
                self.assertTrue(status['error'] and status['dirty'])
                self.repo.backup.assert_not_called()
                self.repo.retain.assert_not_called()
                file.write_bytes(original)
        self.service.action('backupNow', {'confirmed': True})
        self.assertFalse(self.finish()['error'])
        self.repo.retain.assert_called_once()

    def test_archive_rollback_or_empty_replacement_keeps_previous_snapshot(self):
        self.service.action('backupNow', {'confirmed': True})
        self.finish()
        self.repo.reset_mock()
        path = self.data/'archive.json'
        clean = json.loads(path.read_bytes())
        for state in (dict(clean,rev=0),dict(rev=2,data={})):
            path.write_text(json.dumps(state))
            self.service.action('backupNow', {'confirmed': True})
            status = self.finish()
            self.assertEqual(status['last'],SAVED)
            self.assertTrue(status['dirty'] and status['error'])
            self.repo.backup.assert_not_called()
            self.repo.retain.assert_not_called()

    def test_corrupt_selections_preserved_but_excluded_from_backup(self):
        path = self.data/'archive.json'
        state = json.loads(path.read_bytes())
        entry = state['data']['pages'][PAGE]
        box = dict(id='1', key=1, x=0, y=0, w=10, h=10)
        for changes in (dict(id=3),dict(key=True),dict(studyId='bad'),dict(w=0),dict(poly=[0,1,2])):
            with self.subTest(fields=list(changes)):
                entry['boxes'] = [dict(box,**changes)]
                path.write_text(json.dumps(state))
                with self.assertRaises(RuntimeError):
                    backup.fingerprint(self.data)
                self.assertEqual(state,json.loads(path.read_bytes()))
        entry['boxes'] = [box,dict(box,key=2)]
        path.write_text(json.dumps(state))
        backup.fingerprint(self.data)
        for b in entry['boxes']:
            b['studyId'] = 'a'*32
        path.write_text(json.dumps(state))
        with self.assertRaises(RuntimeError):
            backup.fingerprint(self.data)

    def attach_pdf(self):
        root = self.data/'papers'/PAGE
        picture = Image.new('RGB',(60,80),'red')
        picture.save(root/'teacher.pdf',save_all=True,append_images=[Image.new('RGB',(60,80),'white')])
        for name in ('aligned.png','pdf.png'):
            picture.save(root/name)
        path = root/'page.json'
        meta = json.loads(path.read_bytes())
        meta['teacher'] = dict(number=1,count=2,version='first')
        path.write_text(json.dumps(meta))
        return root

    def test_pdf_legacy_cache_and_damaged_snapshot(self):
        root = self.attach_pdf()
        self.service.action('backupNow',{'confirmed': True})
        self.assertFalse(self.finish()['error'])
        self.repo.reset_mock()
        path = root/'teacher.pdf'
        path.write_bytes(path.read_bytes()[:128])
        with self.assertRaises(page_health.OriginalError):
            backup.fingerprint(self.data)
        self.service.action('backupNow',{'confirmed': True})
        status = self.finish()
        self.assertIn('重新关联原卷',status['error'])
        self.assertEqual(status['last'],SAVED)
        self.repo.backup.assert_not_called()
        self.repo.retain.assert_not_called()

    def test_shared_pdf_renders_referenced_pages_once_and_checks_mappings(self):
        root = self.attach_pdf()
        other = self.data/'papers'/('b'*20)
        shutil.copytree(root,other)
        path = other/'page.json'
        meta = dict(json.loads(path.read_bytes()),id=other.name,part=2)
        meta['teacher']['number'] = 2
        path.write_text(json.dumps(meta))
        cache = {}
        with patch.object(page_health,'_render_pdf',wraps=page_health._render_pdf) as render:
            backup.fingerprint(self.data,verified=cache)
            self.assertEqual(render.call_count,1)
            self.assertEqual(render.call_args.args[1],{1,2})
            backup.fingerprint(self.data,previous=cache)
            self.assertEqual(render.call_count,1)
        for changes in [dict(number=3),dict(count=1),dict(pdfSha='0'*64),
                        dict(half='center'),dict(rotation=45),dict(rotation=False)]:
            path.write_text(json.dumps(dict(meta,teacher=dict(meta['teacher'],**changes))))
            with self.assertRaises(page_health.OriginalError):
                backup.fingerprint(self.data,previous=cache)

    def test_question_and_review_loss_do_not_replace_last_good_snapshot(self):
        path = self.data/'archive.json'
        sid = 'a'*32
        box = dict(id='1', key=1, x=0, y=0, w=10, h=10, studyId=sid)
        old = dict(boxes=[box], printReviews={sid:dict(ai='stamp')})
        def send(entry,rev,approved=False):
            data = dict(pages={PAGE:entry})
            state = dict(rev=rev, data=data)
            if approved:
                state['selectionDigest'] = backup.archive_guard.content_digest(backup.archive_guard.selection_keys(data))
            path.write_text(json.dumps(state))
            self.service.action('backupNow',{'confirmed': True})
            return self.finish()
        good = send(old,1)
        self.assertEqual(good['summary'],dict(papers=1,pages=1,boxes=1,reviews=1,attachments=0))
        for entry,rev in [(dict(old,boxes=[]),1),(dict(boxes=[box]),1),
                          (dict(old,boxes=[dict(box,studyId='b'*32)]),2),(dict(old,boxes=[dict(box,x=1)]),1)]:
            failure = send(entry,rev)
            self.assertIn(backup.CHANGED,failure['error'])
            self.assertEqual(failure['summary'],good['summary'])
        self.repo.backup.assert_called_once()
        self.repo.retain.assert_called_once()
        cleared = dict(boxes=[])
        for edits in ([],['boxes/'+PAGE],['review/'+PAGE+'/'+sid+'/ai']):
            with self.assertRaises(ValueError):
                backup.archive_guard.validate_removals(dict(pages={PAGE:old}),dict(pages={PAGE:cleared}),edits)
        backup.archive_guard.validate_removals(dict(pages={PAGE:old}),dict(pages={PAGE:cleared}),
                                               ['review/'+PAGE+'/'+sid+'/ai','boxes/'+PAGE])
        self.assertFalse(send(cleared,2,True)['error'])
        self.assertEqual(self.repo.backup.call_count,2)

    def test_older_backup_recovers_same_revision_anchor_from_history(self):
        path = self.data/'archive.json'
        self.assertTrue(backup.archive_guard.remember(path))
        self.service.action('backupNow',{'confirmed': True})
        self.assertFalse(self.finish()['error'])
        state = self.service.state/'result.json'
        prior = json.loads(state.read_bytes())
        for k in ('archiveDigest','selectionKeys','summary'):
            prior.pop(k)
        backup._write(state,prior)
        changed = json.loads(path.read_bytes())
        changed['data']['pages'][PAGE]['boxes']=[dict(id='1',key=1,x=0,y=0,w=10,h=10)]
        path.write_text(json.dumps(changed))
        self.service.action('backupNow',{'confirmed': True})
        self.assertIn(backup.CHANGED,self.finish()['error'])
        self.repo.retain.assert_called_once()

    def test_replaced_valid_pdf_requires_explicit_relink(self):
        root = self.attach_pdf()
        cache = {}
        backup.fingerprint(self.data,verified=cache)
        picture = Image.new('RGB',(60,80),'blue')
        picture.save(root/'teacher.pdf',save_all=True,append_images=[picture])
        with self.assertRaises(page_health.OriginalError):
            backup.fingerprint(self.data,previous=cache)
        path = root/'page.json'
        meta = json.loads(path.read_bytes())
        meta['teacher'].update(version='relinked',pdfSha=hashlib.sha256((root/'teacher.pdf').read_bytes()).hexdigest())
        path.write_text(json.dumps(meta))
        backup.fingerprint(self.data,previous=cache)

    def test_print_reviews_are_optional_and_checked_without_rewriting_selections(self):
        path = self.data/'archive.json'
        state = json.loads(path.read_bytes())
        entry = state['data']['pages'][PAGE]
        sid = 'a'*32
        entry['boxes'] = [dict(id='1', key=1, x=0, y=0, w=10, h=10)]
        path.write_text(json.dumps(state))
        backup.fingerprint(self.data)
        entry['boxes'][0]['studyId'] = sid
        entry['printReviews'] = {sid:dict(ai='[1]',original='[2]')}
        path.write_text(json.dumps(state))
        backup.fingerprint(self.data)
        self.assertEqual(state,json.loads(path.read_bytes()))
        for invalid in ([], {'bad':dict(ai='[]')}, {sid:[]}, {sid:dict(ai=True)}, {sid:dict(extra='[]')}):
            with self.subTest(invalid=invalid):
                entry['printReviews'] = invalid
                path.write_text(json.dumps(state))
                with self.assertRaises(RuntimeError):
                    backup.fingerprint(self.data)
                self.assertEqual(state,json.loads(path.read_bytes()))

    def test_same_note_count_different_keys_keeps_cloud_snapshot(self):
        path=self.data/'archive.json'
        state=json.loads(path.read_bytes())
        for n in range(2):
            state['rev']+=1
            state['data']['notes']={PAGE+'/'+str(n):dict(note='保留原记录')}
            path.write_text(json.dumps(state))
            self.service.action('backupNow',{'confirmed': True})
            self.assertEqual(bool(self.finish()['error']),bool(n))
        self.repo.backup.assert_called_once()
        self.repo.retain.assert_called_once()

    def test_skip_only_unchanged_validated_pages(self):
        self.service.action('backupNow', {'confirmed': True})
        self.finish()
        with patch('page_health.ready_summary',side_effect=AssertionError):
            self.service.action('backupNow', {'confirmed': True})
            self.assertFalse(self.finish()['error'])

    def test_bad_archive_records_never_replace_good_snapshot_even_with_cached_page(self):
        self.service.action('backupNow',{'confirmed': True})
        self.assertFalse(self.finish()['error'])
        self.repo.reset_mock()
        path=self.data/'archive.json'
        box=dict(id='1',key=1,x=0,y=0,w=10,h=10)
        for change in [dict(boxes=[dict(key=1,id='1')]),dict(boxes=[dict(box,x=-1)]),
                       dict(boxes=[dict(box,y=1195)]),dict(boxes=[dict(box,id='9')]),
                       dict(boxes=[dict(box,poly=[[0,0],[1,0],[1,2]])]),
                       dict(notes={PAGE+'/1':dict(note=[],star=True)}),
                       dict(notes={PAGE+'/@study/bad':dict(note='x')}),
                       dict(corrections={PAGE+':9':dict(lines=['wrong'])}),
                       dict(corrections={PAGE+':1':dict(lines=[3])})]:
            with self.subTest(change=change):
                data=dict(pages={PAGE:dict(boxes=change.get('boxes',[box]))},
                          notes=change.get('notes',{}),corrections=change.get('corrections',{}))
                path.write_text(json.dumps(dict(rev=2,data=data)))
                with self.assertRaises(RuntimeError):
                    backup.fingerprint(self.data)
                self.service.action('backupNow',{'confirmed': True})
                self.assertTrue(self.finish()['error'])
                self.repo.backup.assert_not_called()
                self.repo.retain.assert_not_called()

    def test_unconfigured_never_launches(self):
        self.repo.configured.return_value = False
        self.service = self.open()
        self.service.changed()
        self.service.tick(exiting=True)
        self.assertFalse(self.service.status()['configured'])
        with self.assertRaises(RuntimeError):
            self.service.action('backupNow', {'confirmed': True})
        self.assertFalse(self.jobs)
