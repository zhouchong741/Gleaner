"""Offline verification of the app's cloud matching boundary and crop cache."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parent))
import engine
import source_ai


class SourceAI(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        home=Path(work.name)
        change=patch.multiple(engine,HOME=home,LIB=home/'papers',BIN=home/'tools')
        change.start()
        self.addCleanup(change.stop)
        self.root=engine.allocate('本地卷名不外发')
        self.id=self.root.name
        image=Image.new('RGB',(900,1280),'white')
        draw=ImageDraw.Draw(image)
        for y in [130,260,450]:draw.rectangle((100,y,700,y+35),fill='black')
        image.save(self.root/'aligned.png')
        engine.set_meta(self.root,stage='ready',teacher={'version':'v1'},body='abc',shape=[900,1280])
        (self.root/'deepseek').mkdir()
        engine.write(self.root/'deepseek/review.json',dict(run=dict(sha256='abc'),questions=[
            dict(id='q',answer='私密答案',lines=['印刷题目'],instruction='仔细阅读')]))
        self.params=dict(id=self.id,rev=2,pages=[dict(id=self.id,body='abc',version='v1',keys=[8])])
        self.archive=dict(rev=2,data=dict(pages={self.id:dict(boxes=[
            dict(key=8,x=40,y=50,w=520,h=200,id='q')])},notes=dict(private='私密笔记')))
        self.result=dict(matches=[dict(index=1,matched=True,first=2,last=3,left=0,right=1000,title='填空',instruction='',note='原图')],run={'model':'test','usage':{'total_tokens':22}})

    def test_match_and_cache(self):
        with patch.object(engine,'recognition_key',return_value='offline') as key,patch.object(source_ai.deepseek,'predict',return_value=self.result) as predict:
            args=(self.params,self.archive,lambda _:None,None)
            result=source_ai.run(*args)
            self.assertEqual(result,source_ai.run(*args))
            self.assertEqual(key.call_count,1)
            self.assertEqual(predict.call_count,1)
            prompt=predict.call_args.kwargs['prompt']
            self.assertIn('印刷题目',prompt)
            for text in ['本地卷名','私密答案','私密笔记',self.id]:self.assertNotIn(text,prompt)
            b=result['pages'][0]['items'][0]
            self.assertTrue(b['matched'])
            self.assertGreater(b['y'],210)
            self.assertGreater(b['y']+b['h'],484)
            self.assertEqual(self.archive['data']['pages'][self.id]['boxes'][0]['y'],50)

    def test_validate_before_request(self):
        with patch.object(engine,'recognition_key') as key:
            for k,v in [('keys',[77]),('version','other'),('body','stale')]:
                params={**self.params,'pages':[{**self.params['pages'][0],k:v}]}
                with self.assertRaises(ValueError):source_ai.run(params,self.archive,lambda _:None,None)
            key.assert_not_called()

    def test_no_charge_for_empty_cache(self):
        with patch.object(engine,'recognition_key') as key:
            self.assertIsNone(source_ai.run(self.params,self.archive,lambda _:None,None,cached_only=True))
            key.assert_not_called()

    def test_failed_match_status_belongs_to_current_selection(self):
        marker=self.root/'deepseek/match-failure.json'
        def preview():
            return source_ai.preview_sources(self.params,self.archive)
        args=(self.params,self.archive,lambda _:None,None)
        with patch.object(engine,'recognition_key',side_effect=ValueError('cancelled')):
            with self.assertRaises(ValueError):source_ai.run(*args)
            self.assertFalse(marker.exists())
        with patch.object(engine,'recognition_key',return_value='offline'),patch.object(
                source_ai.deepseek,'predict',side_effect=RuntimeError('private failure')) as model:
            with self.assertRaises(RuntimeError):source_ai.run(*args)
            self.assertEqual(preview()['failed'],[self.id])
            self.assertNotIn('private',marker.read_text())
            box=self.archive['data']['pages'][self.id]['boxes'][0]
            box['x']+=1
            self.assertNotIn('failed',preview())
            box['x']-=1
            self.assertEqual(model.call_count,1)
            model.side_effect=None
            model.return_value=self.result
            with self.assertRaisesRegex(ValueError,'再次计费'):
                source_ai.run(*args)
            self.assertEqual(model.call_count,1)
            self.params['pages'][0]['retry']=preview()['retries'][self.id]
            report=source_ai.run(*args)
            self.assertEqual(preview()['pages'],report['pages'])
            self.assertNotIn('failed',preview())
            self.assertFalse(marker.exists())
            self.assertEqual(model.call_count,2)

    def test_match_replays_after_interrupted_local_layout(self):
        args=(self.params,self.archive,lambda _:None,None)
        with patch.object(engine,'recognition_key',return_value='offline') as key,patch.object(
                source_ai.deepseek,'predict',return_value=self.result) as model:
            with patch.object(source_ai,'_page',side_effect=OSError('disk')):
                with self.assertRaises(OSError):
                    source_ai.run(*args)
            self.assertEqual(engine.ai_tasks.summary(self.root)['match']['state'],'received')
            self.assertTrue(source_ai.run(*args)['pages'])
            key.assert_called_once()
            model.assert_called_once()
            self.assertEqual(engine.ai_tasks.summary(self.root)['match']['state'],'done')

    def test_preview_sources_partial_hits_without_writes_or_keys(self):
        # Only the first page and the last page have usable 1.5 caches.
        for _ in range(3):
            root=engine.allocate(group=self.id)
            engine.set_meta(root,stage='ready',teacher={'version':'v1'},body='abc',shape=[900,1280])
            shutil.copyfile(self.root/'aligned.png',root/'aligned.png')
            shutil.copytree(self.root/'deepseek',root/'deepseek')
            self.params['pages'].append({**self.params['pages'][0],'id':root.name})
            self.archive['data']['pages'][root.name]=self.archive['data']['pages'][self.id]
        for p,root,*_,signature in source_ai._plan(self.params,self.archive):
            path=root/'deepseek'/('source-'+signature+'.json')
            if p['part']==3:path.write_bytes(b'not json')
            if p['part'] in (1,4):engine.write(path,self.result)
        self.params['pages'].reverse()
        with patch.object(engine,'recognition_key') as key,patch.object(source_ai.deepseek,'predict') as predict,patch.object(engine,'write') as write:
            preview=source_ai.preview_sources(self.params,self.archive)
            self.assertEqual([p['part'] for p in preview['pages']],[1,4])
            self.assertEqual(preview['pages'][0]['items'][0]['key'],8)
            self.params['pages'][0]['version']='stale'
            preview=source_ai.preview_sources(self.params,self.archive)
            self.assertEqual([p['part'] for p in preview['pages']],[1])
            key.assert_not_called()
            predict.assert_not_called()
            write.assert_not_called()

    def test_preview_sources_tracks_subpixel_edits_and_pdf_changes(self):
        with patch.object(engine,'recognition_key',return_value='offline'),patch.object(source_ai.deepseek,'predict',return_value=self.result):
            expected=source_ai.run(self.params,self.archive,lambda _:None,None)
        def lookup():
            return source_ai.preview_sources(self.params,self.archive)['pages']
        self.assertEqual(lookup(),expected['pages'])
        box=self.archive['data']['pages'][self.id]['boxes'][0]
        box['x']+=.01
        self.assertEqual(lookup(),[])
        box['x']=40
        engine.set_meta(self.root,teacher={'version':'v2'})
        self.params['pages'][0]['version']='v2'
        self.assertEqual(lookup(),[])
        self.params['rev']+=1
        with self.assertRaises(ValueError):lookup()

    def test_boundaries(self):
        spans=[[100,136],[187,240],[271,310]]
        self.assertEqual(source_ai._edges({'w':820},1200,spans,1,3,270,940,''),(1,3,0,1000))
        box={'w':205,'y':312,'h':75}
        self.assertEqual(source_ai._edges(box,1200,spans,1,3,660,932,'比较'),(3,3,660,932))

    def test_invalid_rows(self):
        self.result['matches'][0]['last']=90
        with patch.object(engine,'recognition_key',return_value='offline'),patch.object(source_ai.deepseek,'predict',return_value=self.result):
            page=source_ai.run(self.params,self.archive,lambda _:None,None)['pages'][0]
            self.assertFalse(page['items'][0]['matched'])
