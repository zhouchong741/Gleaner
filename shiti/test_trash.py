"""Exercise deletion only against a temporary library and a local recovery folder."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_service
import engine
import server as web
import trash


class DeletePaper(unittest.TestCase):
    call = test_service.LocalLibrary.call

    def setUp(self):
        test_service.LocalLibrary.setUp(self)
        self.bin = self.home/'废纸篓'
        self.first = engine.allocate('一份/试卷', size='A3')
        self.second = engine.allocate(group=self.first.name)
        self.other = engine.allocate('一份/试卷', size='A3')
        for page in (self.first, self.second, self.other):
            engine.set_meta(page, stage='prepared')
            (page/'teacher.pdf').write_bytes(b'sample teacher data')
        ids = [self.first.name, self.second.name, self.other.name]
        self.data = dict(
            name='测试同学', space=48, pages={i:{'boxes':[1,2]} for i in ids},
            notes={i+'/custom-1/2/3':{'star':True, 'next':'2026-12-20'} for i in ids},
            corrections={i+':3':{'answer':'8'} for i in ids})
        self.call('save', dict(rev=0, data=self.data))
        self.request = dict(id=ids[1], rev=1, confirm=ids[0], ids=ids[:2])

    def intact(self):
        reply = self.call('library')
        self.assertEqual((reply['rev'],reply['data']), (1,self.data))
        self.assertEqual(len(reply['library']),3)
        for page in (self.first,self.second,self.other):
            self.assertTrue((page/'teacher.pdf').exists())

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
        self.assertFalse(self.bin.exists())

    def test_group_and_only_its_records_are_recoverable(self):
        result=self.call('deletePaper',self.request)
        self.assertEqual(result,dict(rev=2,count=2,destination='local'))
        batch,=self.bin.iterdir()
        saved=engine.read(batch/'错题记录.json')
        for page in (self.first, self.second):
            self.assertFalse(page.exists())
            self.assertTrue((batch/page.name/'teacher.pdf').is_file())
        live=self.call('library')
        self.assertEqual([p['id'] for p in live['library']], [self.other.name])
        self.assertEqual(live['data']['space'],48)
        for field in ('pages','notes','corrections'):
            kept=live['data'][field]
            self.assertEqual(len(kept),1)
            self.assertTrue(next(iter(kept)).startswith(self.other.name))
            self.assertEqual(len(saved['data'][field]),2)
            self.assertEqual({**kept,**saved['data'][field]},self.data[field])
        self.call('save',dict(rev=1,data=self.data),expected=409)
        self.call('deletePaper',self.request,expected=409)
        self.call('deletePaper',dict(id=self.other.name,rev=2,confirm=self.other.name))
        self.assertEqual(self.call('library')['library'],[])

    def test_disk_failure_rolls_back_and_allows_retry(self):
        write=engine.write
        def fail(path,value):
            if path==web.STATE:
                raise OSError('unavailable')
            write(path,value)
        with patch.object(engine,'write',fail):
            self.call('deletePaper',self.request,expected=400)
        self.intact()
        self.call('deletePaper',self.request)

    def test_system_trash_success_and_local_fallback_are_simulated(self):
        batch = self.home/'Library/Application Support/拾题/废纸篓/拾题-模拟'
        batch.mkdir(parents=True)
        with patch.object(trash.os, 'environ', {}), patch.object(Path,'home',return_value=self.home):
            with patch.object(trash.subprocess, 'run', side_effect=OSError('unavailable')):
                self.assertEqual(trash._destination(batch), 'local')
                self.assertTrue(batch.is_dir())
            def move(args, **_):
                self.assertEqual(args, ['/usr/bin/trash', str(batch)])
                batch.rename(self.home/'simulated-finder-trash')
            with patch.object(trash.subprocess, 'run', side_effect=move):
                self.assertEqual(trash._destination(batch), 'system')

    def test_recovery_at_both_sides_of_commit(self):
        write=engine.write
        def interrupted(path,value):
            if path!=web.STATE or commit:
                write(path,value)
            if path==web.STATE:
                raise KeyboardInterrupt
        for commit in (False, True):
            with patch.object(engine,'write',interrupted), self.assertRaises(KeyboardInterrupt):
                trash.delete_paper(web.STATE,web.archive(),self.request)
            trash.recover(web.STATE)
            if commit:
                self.assertEqual(self.call('library')['rev'],2)
                self.assertFalse(self.second.exists())
                self.assertTrue(next(self.bin.glob('*/错题记录.json')).exists())
            else:
                self.intact()
