"""Whole-paper checks with synthetic crops, a disposable catalog and no network."""
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batch
import engine
import recognize
import server
import source_ai


class WholePaper(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        for mock in (patch.object(engine,'HOME',home), patch.object(engine,'LIB',home/'papers'),
                     patch.object(engine,'BIN',home/'tools'),
                     patch.object(engine,'prompt_key',side_effect=AssertionError('unexpected prompt')),
                     patch.dict(engine.os.environ,{'DEEPSEEK_API_KEY':''})):
            mock.start()
            self.addCleanup(mock.stop)
        self.keys = self.enterContext(patch.object(engine,'desktop_key',return_value='key-test-fixture'))
        self.predict = self.enterContext(patch.object(recognize.deepseek, 'predict', side_effect=self.fake))
        self.channel = object()
        self.pages = []
        self.events = []
        for i in range(4):
            page = engine.allocate('样卷','数学','A3',group=self.pages[0].name if i else None)
            self.pages.append(page)
            Image.new('RGB',(720,880),(255-i,255,255)).save(page/'body.png')
            (page/'teacher.pdf').write_bytes(b'teacher copy')
            (page/'original.png').write_bytes(b'unchecked original')
            sha = engine.analyze.digest(page/'body.png')
            engine.write(page/'body-ocr.json',dict(bounds=[0,0,720,880],sha256=sha,rows=[]))
            engine.set_meta(page,stage='prepared',body=sha,shape=[720,880],source='本地样例')
        self.params = dict(group=self.pages[0].name, pages=[
            dict(id=p.name,sha=engine.read(p/'page.json')['body']) for p in reversed(self.pages)])

    def fake(self, body, **kw):
        return dict(run=dict(provider='deepseek',model='test',usage={},elapsed=0,
                             sha256=engine.analyze.digest(body)),
                    questions=[dict(id='1',left=70,top=120,right=700,bottom=230,kind='text',
                                    lines=['15 + 5 = （　　　）'],instruction='计算。',tables=[],
                                    mark='wrong',doubt='',topic='加法',answer='20',explain='个位进一。')])

    def run_batch(self):
        return batch.identify_group(self.params,self.events.append,key_channel=self.channel)

    def test_validate_only_affected_group(self):
        other=engine.allocate('另卷')
        engine.set_meta(other,stage='local')
        (other/'page.json').write_bytes(b'{')
        self.assertTrue(batch._checked_pages(self.params))
        (self.pages[-1]/'page.json').write_bytes(b'{')
        with self.assertRaises(ValueError):
            self.run_batch()
        self.predict.assert_not_called()

    def approve(self,index,legacy=False):
        root=self.pages[index]
        image=Image.new('RGB',(720,880),'white')
        ImageDraw.Draw(image).rectangle((50,120,570,145),fill='black')
        image.save(root/'aligned.png')
        teacher=dict(version='v'+str(index))
        if not legacy:
            teacher['alignedSha']=engine.analyze.digest(root/'aligned.png')
        page=engine.summary(engine.set_meta(root,teacher=teacher))
        item=next(p for p in self.params['pages'] if p['id']==root.name)
        item.update(originalVersion=teacher['version'],originalSha=page['teacher']['alignedSha'])
        return item

    def cloud(self,body,**kw):
        if kw['schema']==source_ai.SCHEMA:
            self.assertEqual(body.name,'sheet.png')
            self.assertTrue(body.is_file())
            self.assertIn('15 + 5',kw['prompt'])
            for private in ['个位进一','样卷','正确题面','key-test-fixture','"answer"']:
                self.assertNotIn(private,kw['prompt'])
            return dict(run={'model':'test','usage':{},'elapsed':1}, matches=[
                dict(index=1,matched=True,first=1,last=1,left=0,right=1000,title='加法',instruction='',note='')])
        result=self.fake(body)
        result['questions'].append(dict(result['questions'][0],id='2',top=400,bottom=500,
                                         lines=['正确题面'],mark='correct'))
        return result

    def single(self,item):
        with patch.object(server,'key_channel',self.channel):
            return server.perform('recognize',item,None,self.events.append)

    def test_automatic_single_page_reuses_credential_cache_and_snapshot(self):
        item=self.approve(0,legacy=True)
        self.predict.side_effect=self.cloud
        root=self.pages[0]
        page=self.single(item)
        view=engine.summary(engine.read(root/'page.json'))
        match=view['autoMatch']
        self.assertEqual((match['body'],match['version']),(item['sha'],item['originalVersion']))
        self.assertEqual(len(match['items']),1)
        self.assertTrue(match['items'][0]['matched'])
        original=match['items'][0]['from']
        self.assertEqual(original,dict(key=1,**{k:view['questions'][0][k] for k in ('id','x','y','w','h')}))
        self.assertEqual(view['questions'][0]['status'],'uncertain')
        self.assertTrue(any(getattr(e,'stage',None)=='compare' for e in self.events))
        self.assertEqual(self.predict.call_count,2)
        self.assertEqual(page,self.single(item))
        engine.set_meta(root,stage='prepared',autoMatch=None)
        self.assertEqual(self.single(item)['autoMatch'],match)
        self.assertEqual(self.predict.call_count,2)
        self.keys.assert_called_once_with(self.channel)
        self.assertFalse((engine.HOME/'archive.json').exists())
        self.assertNotIn('autoMatch',engine.detach_pdf(root.name))

    def test_auto_compare_preflight_checks_entire_batch(self):
        item=self.approve(-1)
        original=self.pages[-1]/'aligned.png'
        for k in ['originalVersion','originalSha']:
            old=item[k]
            item[k]='changed'
            with self.assertRaisesRegex(ValueError,'第 4 页原版正文'):
                self.run_batch()
            item[k]=old
        original.write_bytes(b'replaced')
        with self.assertRaisesRegex(ValueError,'第 4 页原版正文'):
            self.run_batch()
        original.unlink()
        with self.assertRaisesRegex(ValueError,'第 4 页原版正文'):
            self.single(item)
        self.predict.assert_not_called()
        self.keys.assert_not_called()

    def test_auto_compare_rechecks_after_scan(self):
        item=self.approve(0)
        def change(body,**kw):
            (self.pages[0]/'aligned.png').write_bytes(b'replaced')
            return self.fake(body)
        self.predict.side_effect=change
        result=self.single(item)
        self.assertEqual(result['stage'],'ready')
        self.assertTrue(result['autoMatch']['failed'])
        self.assertEqual(self.predict.call_count,1)

    def test_auto_compare_partial_failure_continues_batch_and_keeps_recognition(self):
        self.approve(0)
        self.approve(2)
        self.approve(3)
        def fail_first(body,**kw):
            if kw['schema']==source_ai.SCHEMA and self.predict.call_count==2:
                raise RuntimeError('private text key-test-fixture')
            result=self.cloud(body,**kw)
            if body.parent==self.pages[-1]:
                result['questions'][0]['mark']='correct'
            return result
        self.predict.side_effect=fail_first
        self.assertEqual(self.run_batch()['completed'],4)
        pages=[engine.read(p/'page.json') for p in self.pages]
        self.assertEqual([p['stage'] for p in pages],['ready']*4)
        self.assertTrue(pages[0]['autoMatch']['failed'])
        self.assertNotIn('autoMatch',pages[1])
        self.assertTrue(pages[2]['autoMatch']['items'][0]['matched'])
        self.assertNotIn('autoMatch',pages[3])
        self.assertEqual({e['part'] for e in self.events if e['stage']=='compare'},{1,3})
        self.assertNotIn('key-test-fixture',json.dumps([pages,self.events]))
        self.assertEqual(self.run_batch()['completed'],4)
        self.keys.assert_called_once_with(self.channel)
        self.assertEqual(self.predict.call_count,6)

    def test_last_page_then_whole_paper_skips_both_saved_requests(self):
        items = [self.approve(i) for i in range(4)]
        self.predict.side_effect = self.cloud
        self.single(items[-1])
        self.assertEqual(self.predict.call_count, 2)
        self.assertEqual(self.predict.call_args_list[0].args[0], self.pages[-1]/'body.png')
        self.predict.reset_mock()
        self.events.clear()
        # The UI includes ready pages for membership checks, without new match approval.
        self.params['pages'][0] = {k: items[-1][k] for k in ('id', 'sha')}
        self.assertEqual(self.run_batch()['completed'], 4)
        calls = self.predict.call_args_list
        self.assertEqual([c.args[0] for c in calls[::2]], [p/'body.png' for p in self.pages[:3]])
        self.assertEqual([c.kwargs['schema'] for c in calls[1::2]], [source_ai.SCHEMA]*3)
        saved = [(e['part'], e['completed']) for e in self.events if e['message']=='本页识别结果已保存']
        self.assertEqual(saved, [(1, 2), (2, 3), (3, 4)])

    def test_linked_original_alone_does_not_grant_cloud_consent(self):
        item=self.approve(0)
        self.assertNotIn('autoMatch',self.single(dict(id=item['id'],sha=item['sha'])))
        self.single(item)  # Already ready pages do not trigger retroactive billing.
        self.assertEqual(self.predict.call_count,1)

    def test_many_candidates_share_one_comparison_and_manual_cache(self):
        item=self.approve(0)
        def mixed(body,**kw):
            if kw['schema']==source_ai.SCHEMA:
                self.assertIn('9 + 4',kw['prompt'])
                return dict(run={'model':'test'},matches=[
                    dict(index=2,matched=False,note='图形不符'),
                    dict(index=1,matched=True,first=1,last=1,left=0,right=1000)])
            result=self.cloud(body,**kw)
            result['questions'].append(dict(result['questions'][0],id='3',top=620,bottom=810,
                                             lines=['9 + 4 =（ ）']))
            return result
        self.predict.side_effect=mixed
        page=self.single(item)
        matches=page['autoMatch']['items']
        self.assertEqual([(m['key'],m['from']['id'],m['matched']) for m in matches],
                         [(1,'1',True),(2,'3',False)])
        ident=page['id']
        boxes=[m['from'] for m in matches]
        request=dict(id=ident,rev=5,pages=[dict(id=ident,body=item['sha'],version=item['originalVersion'],keys=[1,2])])
        archive=dict(rev=5,data=dict(pages={ident:dict(draft=boxes)}))
        lookup=source_ai.preview_sources(request,archive)
        self.assertEqual(lookup['pages'][0]['items'][1]['note'],'图形不符')
        self.assertEqual(self.predict.call_count,2)

    def test_order_crop_only_single_key_and_fresh_run_skip(self):
        self.assertEqual(self.run_batch(),dict(id=self.pages[0].name,completed=4,total=4))
        self.assertEqual([c.args[0] for c in self.predict.call_args_list],
                         [p/'body.png' for p in self.pages])
        self.assertTrue(all(c.kwargs['key']=='key-test-fixture' for c in self.predict.call_args_list))
        self.keys.assert_called_once_with(self.channel)
        self.assertEqual(sorted(set(e['completed'] for e in self.events)),list(range(5)))
        self.assertEqual([e['part'] for e in self.events if e['message']=='本页识别结果已保存'],[1,2,3,4])
        self.assertTrue(all(e['stage']=='recognize' and e['total']==4 for e in self.events))
        self.assertNotIn('key-test-fixture',json.dumps(self.events))
        for item in engine.LIB.rglob('*'):
            if item.is_file():
                self.assertNotIn(b'key-test-fixture',item.read_bytes())
        # Local replay of an interrupted layout and three fully ready pages.
        engine.set_meta(self.pages[2],stage='prepared')
        self.assertEqual(self.run_batch()['completed'],4)
        self.assertEqual(self.run_batch()['completed'],4)
        self.assertEqual(self.predict.call_count,4)
        self.assertEqual(self.keys.call_count,1)

    def test_all_pages_checked_before_any_request(self):
        pages = self.params['pages']
        for bad in [[],pages[:-1],[pages[1]]+pages[1:],
                    [dict(pages[0],sha='0'*64)]+pages[1:],
                    [dict(pages[0],id='0'*20)]+pages[1:]]:
            with self.subTest(count=len(bad)),self.assertRaises(ValueError):
                batch.identify_group(dict(self.params,pages=bad),self.events.append,self.channel)
        last = self.pages[-1]
        engine.set_meta(last,stage='local')
        with self.assertRaisesRegex(ValueError,'第 4 页'):
            self.run_batch()
        engine.set_meta(last,stage='prepared')
        (last/'body.png').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'第 4 页'):
            self.run_batch()
        self.keys.assert_not_called()
        self.predict.assert_not_called()

    def test_stop_and_resume(self):
        def fail_third(body, **kw):
            if body.parent==self.pages[2]:
                raise RuntimeError('unexpected private text '+kw['key'])
            return self.fake(body)
        self.predict.side_effect=fail_third
        with self.assertRaisesRegex(RuntimeError,'第 3 页.*2/4') as raised:
            self.run_batch()
        self.assertNotIn('key-test-fixture',str(raised.exception))
        self.assertEqual(self.predict.call_count,3)
        self.assertEqual([engine.read(p/'page.json')['stage'] for p in self.pages],
                         ['ready','ready','prepared','prepared'])
        self.predict.reset_mock()
        self.predict.side_effect=self.fake
        with self.assertRaisesRegex(ValueError,'再次计费'):
            self.run_batch()
        self.predict.assert_not_called()
        root=self.pages[2]
        page,_=engine.indexed_page(root,engine.page_version(root))
        self.assertEqual(page['aiTasks']['recognize']['state'],'unknown')
        self.assertNotIn('key-test-fixture',(root/engine.ai_tasks.FILE).read_text())
        item=next(p for p in self.params['pages'] if p['id']==root.name)
        item['retry']=page['retryAI']
        self.assertEqual(self.run_batch()['completed'],4)
        self.assertEqual(engine.ai_tasks.summary(root)['recognize']['count'],2)
        self.assertEqual([c.args[0].parent for c in self.predict.call_args_list],self.pages[2:])
        self.assertEqual(self.keys.call_count,2)

    def test_cancel_before_first_new_request(self):
        self.keys.side_effect=ValueError('已取消识别。')
        with self.assertRaisesRegex(RuntimeError,'第 1 页.*已取消.*0/4'):
            self.run_batch()
        self.predict.assert_not_called()
        self.assertTrue(all(engine.read(p/'page.json')['stage']=='prepared' for p in self.pages))

    def test_paid_response_replays_after_interrupted_layout(self):
        with patch.object(recognize.editor, 'build', side_effect=OSError('offline')):
            with self.assertRaisesRegex(RuntimeError,'第 1 页'):
                self.run_batch()
        self.assertEqual(self.predict.call_count,1)
        self.assertFalse((self.pages[0]/'deepseek/prediction.json').exists())
        root=self.pages[0]
        page,_=engine.indexed_page(root,engine.page_version(root))
        self.assertTrue(page['recoverAI'])
        self.assertNotIn('retryAI',page)
        self.assertEqual(page['aiTasks']['recognize']['state'],'received')
        self.assertEqual(self.run_batch()['completed'],4)
        self.assertEqual(self.predict.call_count,4)
        self.assertEqual([c.args[0] for c in self.predict.call_args_list],
                         [p/'body.png' for p in self.pages])
        self.assertTrue(all(engine.read(p/'page.json')['stage']=='ready' for p in self.pages))

    def test_disappeared_local_result_cannot_turn_into_paid_request(self):
        self.params['pages'][0]['recoverAI']=True
        with self.assertRaisesRegex(ValueError,'没有发送'):
            self.run_batch()
        self.predict.assert_not_called()
        self.keys.assert_not_called()

    def test_receipt_lost_twice_requires_fresh_confirmation(self):
        root=self.pages[0]
        item=self.params['pages'][-1]
        def interrupted(body,**kw):
            kw['on_usage'](dict(usage={'total_tokens':175},elapsed=1.2))
            raise OSError('test disconnect')
        self.predict.side_effect=interrupted
        for attempt in (1,2):
            with self.assertRaises(RuntimeError):
                self.run_batch()
            with self.assertRaisesRegex(ValueError,'再次计费'):
                self.run_batch()
            page,_=engine.indexed_page(root,engine.page_version(root))
            self.assertEqual(page['aiTasks']['recognize']['tokens'],175*attempt)
            self.assertEqual(page['aiTasks']['recognize']['elapsed'],1.2*attempt)
            item['retry']=page['retryAI']
        self.assertEqual(self.predict.call_count,2)


if __name__ == '__main__':
    unittest.main()
