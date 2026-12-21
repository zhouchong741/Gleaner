"""Offline checks of the browser endpoints with a private temporary library."""
from pathlib import Path
from tempfile import TemporaryDirectory
import base64
import hashlib
import http.client
import io
import json
import os
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image
import engine
import server as web
import recognize


def snapshot(root):
    return {p:(p.stat().st_mtime_ns,p.read_bytes()) for p in root.rglob('*') if p.is_file()}


class LocalLibrary(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name)
        self.library=self.home/'papers'
        self.library.mkdir()
        patchers=[patch.object(engine,'LIB',self.library),
                  patch.object(web,'STATE',self.home/'archive.json'),
                  patch.object(web,'current',None),patch.dict(web.jobs,clear=True)]
        for p in patchers:
            p.start()
            self.addCleanup(p.stop)
        self.srv=web.ThreadingHTTPServer(('127.0.0.1',0),web.Handler)
        t=threading.Thread(target=self.srv.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
        t.start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def call(self,path,data=None,extra=None,auth=True,expected=200):
        conn=http.client.HTTPConnection('127.0.0.1',self.srv.server_port,timeout=5)
        conn.request('GET' if data is None else 'POST',('/'+web.TOKEN if auth else '')+'/'+path,
                     body=json.dumps(data) if data is not None else None,
                     headers={'X-Shiti':'1',**(extra or {})})
        response=conn.getresponse()
        raw=response.read()
        conn.close()
        self.assertEqual(response.status,expected)
        return json.loads(raw)

    def test_origin_and_revision(self):
        self.call('library',auth=False,expected=403)
        self.call('library',extra={'Origin':'https://example.org'},expected=403)
        self.call('library',extra={'Host':'example.org'},expected=403)
        self.call('save',{},extra={'X-Shiti':'0'},expected=403)
        initial=self.call('library')
        self.assertEqual(initial['library'],[])
        payload={'rev':initial['rev'],'data':{'pages':{},'corrections':{},'notes':{'a':{'note':'竖式对齐'}}}}
        self.assertEqual(self.call('save',payload)['rev'],1)
        self.call('save',payload,expected=409)
        self.assertEqual(self.call('library')['data'],payload['data'])
        if sys.platform == 'win32':
            self.assertTrue(engine.host.private(web.STATE))
        else:
            self.assertEqual(web.STATE.stat().st_mode&0o777,0o600)

    def wait_job(self,job):
        for _ in range(200):
            status=self.call('job/'+job['job'])
            if status['status']!='busy':return status
            time.sleep(.02)
        self.fail('Job did not return')

    def test_save_replay_and_conflict_copy(self):
        packet=dict(rev=0,operationId='a'*32,data=dict(pages={},corrections={},notes={},name='A'))
        self.call('save',dict(packet,operationId='../'),expected=400)
        self.assertEqual(self.call('save',packet),dict(rev=1))
        committed=web.STATE.stat().st_ino
        self.assertEqual(self.call('save',packet),dict(rev=1))
        self.assertEqual(web.STATE.stat().st_ino,committed)
        self.call('save',dict(packet,data=dict(packet['data'],name='B')),expected=409)
        self.call('save',dict(packet,rev=1),expected=409)
        self.call('save',dict(packet,rev=1,data=dict(packet['data'],name='C'),operationId='b'*32))
        self.call('save',packet,expected=409)
        copy=self.call('preserveEdits',packet)
        self.assertEqual(engine.read(Path(copy['path']))['data'],packet['data'])
        self.assertEqual(self.call('library')['data']['name'],'C')
        self.assertEqual(len(self.call('localHistory')),2)

    def test_record_removal_needs_explicit_edit_and_corruption_is_not_promoted(self):
        root=engine.allocate('保护历史')
        engine.set_meta(root,stage='prepared')
        sid='f'*32
        box=dict(key=1,x=0,y=0,w=10,h=10,studyId=sid)
        entry=dict(boxes=[box],printReviews={sid:{'ai':'stamp'}})
        data=dict(pages={root.name:entry},notes={},corrections={})
        self.call('save',dict(rev=0,data=data))
        saved=engine.read(web.STATE)
        self.assertTrue(web.archive_guard.receipt_matches(saved))
        cleared=dict(data,pages={root.name:dict(boxes=[])})
        self.call('save',dict(rev=1,data=cleared),expected=400)
        self.assertEqual(engine.read(web.STATE),saved)
        engine.write(web.STATE,dict(saved,data=cleared))
        self.assertFalse(web.archive_guard.remember(web.STATE))
        self.call('save',dict(rev=1,data=dict(cleared,name='新名字')),expected=409)
        self.assertEqual(len(self.call('localHistory')),1)
        engine.write(web.STATE,saved)
        self.call('save',dict(rev=1,data=cleared,edits=['boxes/'+root.name,f'review/{root.name}/{sid}/ai']))
        self.assertTrue(web.archive_guard.receipt_matches(engine.read(web.STATE)))
        self.assertEqual(len(self.call('localHistory')),2)

    def test_scanner_queries_are_authenticated_exclusive_and_read_only(self):
        item=dict(id='a'*64,name='模拟平板',transport='network')
        with patch.object(engine,'scanner_query',return_value=[item]) as query:
            self.call('scanners',{},auth=False,expected=403)
            self.call('scanners',{},extra={'X-Shiti':'0'},expected=403)
            self.call('scanners',expected=404)
            self.call('checkScanner',{},expected=400)
            with web.SCANNER_QUERY:
                self.call('scanners',{},expected=409)
                self.call('scan',{'scanner':item['id']},expected=409)
            with patch.object(web,'current',dict(status='busy',kind='scan')):
                self.call('checkScanner',{'scanner':item['id']},expected=409)
            query.assert_not_called()
            self.assertEqual(self.call('scanners',{}),[item])
            query.assert_called_once_with(preferred=None)
            self.assertEqual(self.call('scanners',{'preferred':item['id']}),[item])
            query.assert_called_with(preferred=item['id'])
            query.return_value=dict(item,dpi=300,depth=8)
            self.assertEqual(self.call('checkScanner',{'scanner':item['id']}),query.return_value)
            query.assert_called_with(item['id'])
        self.assertFalse(web.STATE.exists())
        self.assertFalse(web.jobs)
        self.assertFalse(engine.catalog())

    def test_preview_sources_is_read_only_and_revision_bound(self):
        params={'id':'0'*20,'rev':0,'pages':[]}
        self.call('previewSources',params,auth=False,expected=403)
        self.call('previewSources',params,extra={'X-Shiti':'0'},expected=403)
        self.call('previewSources',{**params,'rev':1},expected=409)
        self.assertEqual(self.call('previewSources',params),{'pages':[]})
        self.assertFalse(web.STATE.exists())
        self.assertFalse(web.jobs)

    def test_preview_original_reads_only_requested_unrotated_page(self):
        root=engine.allocate('预览合成页')
        red=Image.new('RGB',(420,640),'red')
        spread=Image.new('RGB',(800,400),'green')
        spread.paste('blue',(400,0,800,400))
        red.save(root/'teacher.pdf', save_all=True, append_images=[spread])
        linked=dict(count=2,number=1,rotation=90,half='right',version='v1',kind='images')
        engine.set_meta(root,stage='ready',body='scan',teacher=linked,autoMatch={'version':'v1'})
        params=dict(id=root.name,number=2,version='v1')
        before=snapshot(root)
        self.call('previewOriginal',params,auth=False,expected=403)
        self.call('previewOriginal',params,extra={'X-Shiti':'0'},expected=403)
        self.call('previewOriginal',expected=404)
        for invalid in (dict(version=None),dict(version='old'),dict(id='../'),dict(number=3),
                        dict(number=True),dict(number=0),dict(number='1'),dict(number=1.5)):
            self.call('previewOriginal',{**params,**invalid},expected=400)
        with patch.object(engine,'prompt_key') as ask:
            result=self.call('previewOriginal',params)
            ask.assert_not_called()
        self.assertEqual(list(result),['src'])
        prefix,encoded=result['src'].split(',',1)
        self.assertEqual(prefix,'data:image/jpeg;base64')
        with Image.open(io.BytesIO(base64.b64decode(encoded,validate=True))) as image:
            self.assertEqual(image.format,'JPEG')
            self.assertEqual(image.size,(1800,900))
            self.assertGreater(image.getpixel((450,450))[1],100)
            self.assertGreater(image.getpixel((1350,450))[2],240)
        self.assertEqual(before,snapshot(root))
        self.assertFalse(web.STATE.exists())
        self.assertFalse(web.jobs)
        self.assertIsNone(web.current)
        engine.set_meta(root,teacher=None)
        self.call('previewOriginal',params,expected=400)

    def test_realign_requires_current_version_and_keeps_unchanged_matches(self):
        root=engine.allocate('重对齐合成页')
        Image.new('RGB',(360,480),'white').save(root/'body.png')
        Image.new('RGB',(180,240),'red').save(root/'teacher.pdf')
        engine.set_meta(root,stage='ready',body='scan')
        rect=[.1,.2,.9,.8]
        linked=engine.attach_pdf(root.name,rect=rect)['teacher']
        engine.set_meta(root,autoMatch={'version':linked['version']})
        params=dict(id=root.name,number=1,rotation=0,half='full')
        before=snapshot(root)
        for invalid in (params,dict(params,version='old')):
            self.assertEqual(self.wait_job(self.call('pdf',invalid))['status'],'error')
        params.update(version=linked['version'])
        for unchanged in (params,dict(params,rect=rect)):
            status=self.wait_job(self.call('pdf',unchanged))
            self.assertEqual(status['status'],'done',status)
            self.assertEqual(status['result'],engine.read(root/'page.json'))
        self.assertEqual(before,snapshot(root))
        status=self.wait_job(self.call('pdf',dict(params,rect=[0,0,1,1])))
        self.assertEqual(status['status'],'done',status)
        self.assertNotEqual(status['result']['teacher']['version'],linked['version'])
        self.assertNotIn('autoMatch',status['result'])
        self.assertEqual(self.wait_job(self.call('pdf',params))['status'],'error')

    def test_approved_page_to_editor(self):
        root=engine.allocate('验收页','英语','A3')
        Image.new('RGB',(720,880),'white').save(root/'body.png')
        sha=hashlib.sha256((root/'body.png').read_bytes()).hexdigest()
        engine.write(root/'body-ocr.json',dict(bounds=[0,0,720,880],sha256=sha,rows=[]))
        engine.set_meta(root,stage='prepared',body=sha)
        req={'id':root.name,'sha':sha}
        fake=dict(run={'provider':'deepseek','model':'deepseek-flash','sha256':sha,'elapsed':1,'usage':{'total_tokens':56}},
                  questions=[dict(id='1',left=70,top=120,right=700,bottom=230,kind='text',
                                  lines=['blue （　　　）'],instruction='翻译下列词语。',tables=[],mark='wrong',
                                  doubt='',topic='颜色',answer='蓝色',explain='blue 表示蓝色。')])
        with patch.dict(os.environ,{'DEEPSEEK_API_KEY':''}), patch.object(engine,'prompt_key',return_value='local-test-credential') as ask, patch.object(recognize.deepseek,'predict',return_value=fake) as predict:
            bad=self.wait_job(self.call('recognize',{**req,'sha':'wrong'}))
            self.assertEqual(bad['status'],'error')
            ask.assert_not_called()
            done=self.wait_job(self.call('recognize',req))
            self.assertEqual(done['status'],'done',done)
            self.wait_job(self.call('recognize',req))
            self.assertEqual(predict.call_count,1)
            self.assertEqual(predict.call_args.args[0],root/'body.png')
        self.assertIn('parent.paperCommit',self.call('editor/'+root.name)['html'])
        self.assertEqual(self.call('library')['library'][0]['questions'][0]['answer'],'蓝色')
        for f in root.rglob('*'):
            if f.is_file():self.assertNotIn(b'local-test-credential',f.read_bytes())
        second=engine.allocate(group=root.name)
        self.assertEqual(engine.read(second/'page.json')['part'],2)
        self.assertEqual(engine.read(second/'page.json')['subject'],'英语')
        self.assertEqual(engine.read(second/'page.json')['size'],'A3')
        engine.set_meta(second,stage='local')
        pages=self.call('library')['library']
        ids={p['id']:p['pageVersion'] for p in pages}
        self.assertTrue(all('blank' not in p for p in pages))
        layers={'pages':[dict(id=root.name,pageVersion=ids[root.name])]}
        self.assertEqual(self.call('layers',layers)[root.name],
                         engine.summary(engine.read(root/'page.json'))['blank'])
        with patch.object(engine.page_health,'ready_summary',side_effect=AssertionError):
            engine.set_meta(second,title='改名')
            delta=self.call('library',dict(known=ids))['library']
            self.assertEqual([p['id'] for p in delta if p.get('unchanged')],[root.name])
            self.assertEqual([p['title'] for p in delta if not p.get('unchanged')],['改名'])
        engine.set_meta(root,title='已修改')
        self.call('layers',layers,expected=400)
        saved=dict(pages={root.name:dict(boxes=[dict(id='1',key=1,x=1,y=2,w=30,h=20)],draft=None)},
                   notes={root.name+'/1':dict(note='保留')},corrections={})
        self.call('save',dict(rev=0,data=saved))
        (root/'deepseek/review.json').write_bytes(b'{')
        state=self.call('library')
        self.assertEqual([p['id'] for p in state['library']],[second.name])
        self.assertTrue(state['issues'][0]['repair'])
        self.assertEqual(state['data'],saved)
        with patch.object(recognize.deepseek,'predict') as cloud:
            for fallback in (False,True):
                if fallback:
                    (root/'deepseek/prediction.json').write_bytes(b'{')
                job=self.wait_job(self.call('repairPage',dict(id=root.name)))
                self.assertEqual(job['status'],'done',job)
                state=self.call('library')
                self.assertFalse(state['issues'])
                self.assertEqual(state['data'],saved)
                self.assertEqual(len(state['library']),2)
                self.assertEqual(engine.read(root/'deepseek/prediction.json')['run']['sha256'],sha)
                (root/'deepseek/AI实卷校对.html').unlink()
            self.assertIn(b'{',[f.read_bytes() for f in (self.home/'废纸篓').glob('*/prediction.json')])
            for leaf in ('prediction.json','response.json'):
                (root/'deepseek'/leaf).unlink()
            self.assertEqual(self.wait_job(self.call('repairPage',dict(id=root.name)))['status'],'error')
            cloud.assert_not_called()
        self.assertIn(b'{',[f.read_bytes() for f in (self.home/'废纸篓').glob('*/review.json')])
        (second/'page.json').write_bytes(b'{')
        self.assertEqual(len(self.call('library')['issues']),2)

if __name__=='__main__':
    unittest.main()
