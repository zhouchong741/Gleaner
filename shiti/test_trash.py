"""Exercise reversible deletion and pre-upgrade recovery in disposable libraries."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_desktop
import test_service
import engine
import server as web
import trash


class DeletePaper(unittest.TestCase):
    call = test_service.LocalLibrary.call
    launch = test_desktop.DesktopBackend.launch
    hello = test_desktop.DesktopBackend.hello
    desktop_call = test_desktop.DesktopBackend.request

    def setUp(self):
        test_service.LocalLibrary.setUp(self)
        for change in (patch.dict(os.environ, SHITI_HOME=str(self.home)),
                       patch.multiple(engine, HOME=self.home, BIN=self.home/'tools')):
            change.start()
            self.addCleanup(change.stop)
        self.bin = self.home/'废纸篓'
        self.first = engine.allocate('一份/试卷', size='A3')
        self.second = engine.allocate(group=self.first.name)
        self.other = engine.allocate('一份/试卷', size='A3')
        for page in (self.first, self.second, self.other):
            engine.set_meta(page, stage='prepared')
            (page/'teacher.pdf').write_bytes(b'sample teacher data')
            (page/'body.png').write_bytes(b'sample body')
            (page/'originals'/'scan.tif').write_bytes(b'sample scan')
        ids = [self.first.name, self.second.name, self.other.name]
        self.data = dict(
            name='测试同学', space=48,
            pages={i:dict(boxes=[dict(id='3', key=1, x=0,y=0,w=20,h=30, ok=True), dict(key=2,x=30,y=40,w=50,h=60, ok=True)],
                          draft=[dict(id='4', key=3,x=1,y=2,w=10,h=20, ok=False)]) for i in ids},
            notes={i+'/custom-2/30/40/50/60':dict(note='检查单位', star=True, next='2026-12-20') for i in ids},
            corrections={i+':3':dict(answer='8', explain='检查竖式') for i in ids})
        self.call('save', dict(rev=0, data=self.data))
        self.request = dict(id=ids[1], rev=1, confirm=ids[0], ids=ids[:2])
        self.restore = dict(group=ids[0], rev=2)
        self.before = test_service.snapshot(self.library)
        self.parents = {p:p.stat().st_ino for p in self.library.iterdir()}

    def unchanged_files(self):
        self.assertEqual(test_service.snapshot(self.library), self.before)
        self.assertEqual({p:p.stat().st_ino for p in self.library.iterdir()}, self.parents)
        self.assertFalse(self.bin.exists())
        self.assertFalse((self.home/'.pending-delete.json').exists())

    def intact(self, rev=1):
        reply = self.call('library')
        self.assertEqual((reply['rev'],reply['data']), (rev,self.data))
        self.assertEqual(len(reply['library']),3)
        self.assertEqual(reply['deleted'], [])
        self.unchanged_files()

    def test_requires_confirmation_and_fresh_view(self):
        for bad in [dict(confirm=None), dict(confirm=self.other.name), dict(ids=[self.first.name]),
                    dict(id='../other'), dict(id='a'*20)]:
            self.call('deletePaper',{**self.request, **bad},expected=400)
        for rev in (None,0,True):
            self.call('deletePaper',{**self.request,'rev':rev},expected=409)
        self.call('deletePaper',self.request,extra={'X-Shiti':'0'},expected=403)
        self.call('deletePaper',self.request,auth=False,expected=403)
        self.call('deletePaper',expected=404)
        with patch.object(web,'current',{'status':'busy'}):
            self.call('deletePaper',self.request,expected=409)
        self.intact()

    def test_delete_and_restore_hide_only_this_group_without_moving_files(self):
        self.srv.backups = Mock()
        first = engine.read(self.first/'page.json')
        web.jobs['prior'] = dict(status='done', result=first)
        self.assertEqual(self.call('deletePaper', self.request), dict(rev=2, count=2))
        self.call('job/prior', expected=404)
        self.assertEqual(engine.read(web.STATE)['data'], self.data)
        self.srv.backups.changed.assert_called_once_with()
        self.unchanged_files()
        live = self.call('library')
        self.assertEqual([p['id'] for p in live['library']], [self.other.name])
        self.assertEqual(live['data']['space'], 48)
        deleted, = live['deleted']
        datetime.fromisoformat(deleted['deletedAt'].replace('Z', '+00:00'))
        self.assertEqual(deleted, dict(group=self.first.name, title=first['title'], subject='数学',
                                       date=first['date'], deletedAt=deleted['deletedAt'], count=2, wrong=4))
        for field in ('pages', 'notes', 'corrections'):
            expected = {k:v for k,v in self.data[field].items() if k.startswith(self.other.name)}
            self.assertEqual(live['data'][field], expected)
        self.call('save', dict(rev=1, data=self.data), expected=409)
        self.call('deletePaper', self.request, expected=409)
        self.call('deletePaper', dict(self.request, rev=2), expected=400)
        self.srv.backups.changed.assert_called_once_with()
        self.assertEqual(self.call('restorePaper', self.restore), dict(rev=3, count=2))
        self.assertEqual(self.srv.backups.changed.call_count, 2)
        self.intact(3)

    def test_two_deleted_groups_with_identical_titles_restore_independently(self):
        self.call('deletePaper', self.request)
        self.call('deletePaper', dict(id=self.other.name, rev=2, confirm=self.other.name))
        hidden = self.call('library')
        self.assertEqual(hidden['library'], [])
        self.assertEqual({p['group']:p['count'] for p in hidden['deleted']},
                         {self.first.name:2, self.other.name:1})
        for field in ('pages', 'notes', 'corrections'):
            self.assertEqual(hidden['data'][field], {})
        self.call('save', dict(rev=3, data=hidden['data']))
        self.call('restorePaper', dict(self.restore, rev=4))
        one = self.call('library')
        self.assertEqual({p['id'] for p in one['library']}, set(self.request['ids']))
        self.assertEqual([p['group'] for p in one['deleted']], [self.other.name])
        self.call('restorePaper', dict(rev=5, group=self.other.name))
        self.intact(6)

    def test_save_and_restart_preserve_hidden_records_and_visible_edits(self):
        self.call('deletePaper', self.request)
        live = self.call('library')
        data = live['data']
        data['space'] = 72
        data['pages'][self.other.name]['draft'] = None
        data['notes'][self.other.name+'/3'] = dict(note='更新的笔记')
        self.call('save', dict(rev=2, data=data))
        self.srv.shutdown()
        self.srv.server_close()
        self.env = dict(SHITI_HOME=str(self.home), SHITI_REQUIRE_HOME='1', HOME=str(self.home),
                        PYTHONUTF8='1', PATH='/usr/bin:/bin')
        proc = self.launch(test_desktop.APP + ['--desktop'])
        info = self.hello(proc)
        restarted = self.desktop_call(info, 'library')
        self.assertEqual(restarted['deleted'], live['deleted'])
        self.assertEqual(restarted['data'], data)
        self.desktop_call(info, 'restorePaper', dict(self.restore, rev=3))
        restored = self.desktop_call(info, 'library')
        self.desktop_call(info, 'quit', {})
        self.assertEqual(proc.wait(timeout=4), 0)
        expected = dict(self.data, space=72)
        for key in ('pages', 'notes', 'corrections'):
            expected[key] = {**self.data[key], **data[key]}
        self.assertEqual(restored['data'], expected)
        self.assertEqual(restored['deleted'], [])
        self.unchanged_files()

    def test_restore_requires_authentication_fresh_revision_and_deleted_group(self):
        self.call('deletePaper', self.request)
        before = self.call('library')
        self.call('restorePaper', expected=404)
        self.call('restorePaper', self.restore, auth=False, expected=403)
        self.call('restorePaper', self.restore, extra={'X-Shiti':'0'}, expected=403)
        self.call('restorePaper', self.restore, extra={'Origin':'https://example.org'}, expected=403)
        for rev in (None, 1, True, 2.0, '2'):
            self.call('restorePaper', dict(self.restore, rev=rev), expected=409)
        for group in (None, '../other', 'f'*20, self.second.name, self.other.name):
            self.call('restorePaper', dict(self.restore, group=group), expected=400)
        with patch.object(web, 'current', {'status':'busy'}):
            self.call('restorePaper', self.restore, expected=409)
        self.assertEqual(self.call('library'), before)
        self.call('restorePaper', self.restore)
        self.call('restorePaper', dict(self.restore, rev=3), expected=400)
        self.intact(3)

    def test_save_cannot_overwrite_or_create_records_on_deleted_pages(self):
        self.call('deletePaper', self.request)
        before = self.call('library')
        for field, suffix in [('pages', ''), ('notes', '/new'), ('corrections', ':3')]:
            data = deepcopy(before['data'])
            data[field][self.second.name+suffix] = {}
            self.call('save', dict(rev=2, data=data), expected=400)
        self.assertEqual(self.call('library'), before)
        self.call('restorePaper', self.restore)
        self.intact(3)

    def test_deleted_pages_cannot_be_read_edited_or_extended(self):
        self.call('deletePaper', self.request)
        with patch.object(engine, 'scan', side_effect=AssertionError('unexpected scan')) as scan:
            for ident in self.request['ids']:
                self.call('file/'+ident+'/body.png', expected=400)
                self.call('editor/'+ident, expected=400)
                self.call('rename', dict(id=ident, title='改名'), expected=400)
                self.call('detach', dict(id=ident), expected=400)
                self.call('scan', dict(group=ident, scanner='a'*64), expected=400)
            scan.assert_not_called()
        self.assertFalse(web.jobs)
        self.call('restorePaper', self.restore)
        self.intact(3)

    def test_interrupted_scan_is_protected_but_does_not_inflate_page_count(self):
        partial = engine.allocate(group=self.first.name)
        image = partial/'originals'/'capture.tif'
        image.write_bytes(b'unfinished scan')
        self.assertEqual(self.call('deletePaper', self.request), dict(rev=2, count=2))
        deleted, = self.call('library')['deleted']
        self.assertEqual((deleted['count'], deleted['wrong']), (2, 4))
        with self.assertRaises(ValueError):
            engine.get_root(partial.name)
        self.assertEqual(self.call('restorePaper', self.restore), dict(rev=3, count=2))
        self.assertEqual(engine.get_root(partial.name), partial)
        self.assertEqual(image.read_bytes(), b'unfinished scan')
        self.assertEqual(len(self.call('library')['library']), 3)

    def test_damaged_metadata_isolated_by_last_validated_group(self):
        self.call('library')
        page=self.second/'page.json'
        page.write_bytes(b'{')
        live=self.call('library')
        self.assertEqual([p['id'] for p in live['issues']],[self.second.name])
        self.assertEqual(engine.next_part(self.other.name),2)
        engine.rename(self.other.name,'仍可编辑')
        with self.assertRaises(ValueError):
            engine.next_part(self.first.name)
        with self.assertRaises(ValueError):
            engine.rename(self.first.name,'不能改一半')
        self.call('deletePaper',dict(rev=1,id=self.first.name,confirm=self.first.name),expected=400)
        self.call('deletePaper',dict(rev=1,id=self.other.name,confirm=self.other.name))
        self.call('restorePaper',dict(rev=2,group=self.other.name))
        self.assertEqual(page.read_bytes(),b'{')
        self.assertEqual(self.call('library')['data'],self.data)
        page.unlink()
        with self.assertRaises(ValueError):
            engine.next_part(self.first.name)
        self.assertEqual(engine.next_part(self.other.name),2)
        (self.home/'.page-index.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):
            engine.next_part(self.other.name)

    def test_unrelated_damaged_selection_is_not_erased_by_save(self):
        snapshot=engine.read(web.STATE)
        entry=snapshot['data']['pages'][self.second.name]
        entry['boxes'][0]=dict(key=1,id='3')
        engine.write(web.STATE,snapshot)
        new=self.call('library')['data']
        new['name']='仍可保存'
        self.call('save',dict(rev=1,data=new))
        self.assertEqual(engine.read(web.STATE)['data']['pages'][self.second.name],entry)
        del new['pages'][self.second.name]
        self.call('save',dict(rev=2,data=new),expected=400)

    def test_restore_rejects_missing_replaced_or_mismatched_page_without_partial_commit(self):
        self.call('deletePaper', self.request)
        archive = web.STATE.read_bytes()
        saved = self.home/'saved'
        self.second.rename(saved)
        self.call('restorePaper', self.restore, expected=400)
        self.second.symlink_to(saved, target_is_directory=True)
        self.call('restorePaper', self.restore, expected=400)
        self.second.unlink()
        saved.rename(self.second)
        engine.set_meta(self.second, group=self.other.name)
        self.call('restorePaper', self.restore, expected=400)
        self.assertEqual(web.STATE.read_bytes(), archive)
        self.assertEqual([p['id'] for p in self.call('library')['library']], [self.other.name])
        engine.set_meta(self.second, group=self.first.name)
        self.assertEqual(self.call('restorePaper', self.restore), dict(rev=3, count=2))
        self.assertEqual(self.call('library')['data'], self.data)

    def test_incomplete_recognition_does_not_break_the_active_library(self):
        self.call('deletePaper', self.request)
        engine.set_meta(self.second, stage='ready')  # missing the recognized question files
        self.call('restorePaper', self.restore, expected=400)
        state = self.call('library')
        self.assertEqual([p['id'] for p in state['library']], [self.other.name])
        self.assertEqual((state['rev'], len(state['deleted'])), (2, 1))
        engine.set_meta(self.second, stage='prepared')
        self.call('restorePaper', self.restore)
        self.assertEqual(len(self.call('library')['library']), 3)

    def test_disk_failure_rolls_back_and_allows_retry(self):
        self.srv.backups = Mock()
        for operation, payload in [('deletePaper', self.request), ('restorePaper', self.restore)]:
            self.srv.backups.changed.reset_mock()
            before = self.call('library')
            archive = web.STATE.read_bytes()
            with patch.object(os, 'replace', side_effect=OSError('disk full')):
                self.call(operation, payload, expected=400)
            self.assertEqual(web.STATE.read_bytes(), archive)
            self.assertEqual(self.call('library'), before)
            self.srv.backups.changed.assert_not_called()
            self.unchanged_files()
            self.call(operation, payload)
            self.srv.backups.changed.assert_called_once_with()
        self.intact(3)

    def test_legacy_interrupted_move_before_and_after_commit(self):
        # Recreate the old on-disk transaction directly. New deletes never move pages.
        ledger = self.home/'.pending-delete.json'
        batch = self.bin/'拾题-旧版'
        records = {}
        remaining = deepcopy(self.data)
        for field in ('pages', 'notes', 'corrections'):
            records[field] = {k:remaining[field].pop(k) for k in self.data[field]
                              if not k.startswith(self.other.name)}
        tx = dict(folder=batch.name, ids=self.request['ids'], rev=1, data=records)
        for committed in (False, True):
            batch.mkdir(parents=True)
            engine.write(ledger, tx)
            self.first.rename(batch/self.first.name)
            if committed:
                self.second.rename(batch/self.second.name)
                engine.write(web.STATE, dict(rev=2, data=remaining))
            trash.recover(web.STATE)
            self.assertFalse(ledger.exists())
            if committed:
                self.assertEqual(engine.read(batch/'错题记录.json'), tx)
                self.assertEqual(self.call('library')['data'], remaining)
                for ident in tx['ids']:
                    self.assertTrue((batch/ident/'teacher.pdf').is_file())
            else:
                self.assertFalse(batch.exists())
                self.assertEqual(test_service.snapshot(self.library), self.before)
                self.assertEqual(self.call('library')['data'], self.data)
