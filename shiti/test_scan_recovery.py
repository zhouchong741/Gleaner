"""Fault injection for unfinished acquisitions. Never start a driver or OCR."""
import base64
from pathlib import Path
from unittest.mock import patch
import unittest

from PIL import Image

import engine
import page_tx
import scan_recovery
import test_service


class InterruptedCapture(unittest.TestCase):
    call=test_service.LocalLibrary.call
    wait_job=test_service.LocalLibrary.wait_job

    def setUp(self):
        test_service.LocalLibrary.setUp(self)
        self.enterContext(patch.multiple(engine,HOME=self.home,BIN=self.home/'tools'))
        self.enterContext(patch.object(engine,'_capture',side_effect=AssertionError('no scan')))
        self.enterContext(patch.object(engine,'identify',side_effect=AssertionError('no AI')))
        self.first=engine.allocate('原卷')
        self.image=Image.new('RGB',(300,400),'green')
        self.image.save(self.first/'original.png')
        engine.set_meta(self.first,stage='local')
        self.page=engine.allocate(group=self.first.name)
        self.raw=self.page/'originals/scan.tif'
        self.image.save(self.raw)
        self.original=self.raw.read_bytes()

    def preview(self):
        return self.call('previewScan',dict(id=self.page.name))

    def params(self):
        return dict(id=self.page.name,version=self.preview()['version'],group=self.first.name,
                    part=2,allowDuplicate=True)

    def recover(self,params):
        return self.wait_job(self.call('recoverScan',params))

    def test_preview_and_append_preserve_raw_and_existing_page(self):
        before=test_service.snapshot(self.first)
        live=self.call('library')
        self.assertEqual(len(live['library']),1)
        self.assertEqual([p['id'] for p in live['unfinished']],[self.page.name])
        self.call('previewScan',dict(id=self.page.name),auth=False,expected=403)
        self.call('previewScan',dict(id='../bad'),expected=400)
        preview=self.preview()
        self.assertEqual(preview['duplicate']['part'],1)
        self.assertTrue(base64.b64decode(preview['image'].split(',')[1]).startswith(bytes([255,216])))
        params=self.params()
        self.assertEqual(self.recover(dict(params,allowDuplicate=False))['status'],'error')
        self.assertEqual(self.recover(dict(params,part=3))['status'],'error')
        self.assertEqual(self.recover(params)['status'],'done')
        self.assertEqual(self.recover(params)['status'],'error')
        self.assertEqual(test_service.snapshot(self.first),before)
        self.assertEqual(self.raw.read_bytes(),self.original)
        live=self.call('library')
        self.assertFalse(live['unfinished'])
        self.assertEqual(len(live['library']),2)
        meta=engine.read(self.page/'page.json')
        self.assertEqual((meta['stage'],meta['group'],meta['part']),('local',self.first.name,2))
        self.assertEqual(engine.next_part(self.first.name),3)

    def test_trash_restore_and_separate_paper_from_interrupted_import(self):
        self.raw=self.raw.rename(self.raw.with_name('import'))
        target=dict(id=self.page.name)
        self.call('trashScan',dict(target,trashed=True))
        self.assertTrue(self.call('library')['unfinished'][0]['trashed'])
        self.call('previewScan',target,expected=400)
        self.call('trashScan',dict(target,trashed=False))
        self.assertEqual(self.recover(dict(self.params(),group=None,part=1))['status'],'done')
        self.assertEqual(engine.read(self.page/'page.json')['group'],self.page.name)
        self.assertEqual(self.raw.read_bytes(),self.original)
        self.call('trashScan',dict(target,trashed=True),expected=400)

    def test_reject_unreadable_changed_multiple_and_symlinked_files(self):
        params=self.params()
        self.raw.write_bytes(b'truncated')
        self.assertEqual(self.recover(params)['status'],'error')
        self.call('previewScan',dict(id=self.page.name),expected=400)
        self.raw.write_bytes(self.original)
        extra=self.raw.with_name('second.png')
        self.image.save(extra)
        self.call('previewScan',dict(id=self.page.name),expected=400)
        extra.unlink()
        self.raw.unlink()
        self.raw.symlink_to(self.first/'original.png')
        self.call('previewScan',dict(id=self.page.name),expected=400)
        self.assertEqual(engine.read(self.page/'page.json')['stage'],'new')

    def test_interrupted_publish_rolls_back_and_retains_prior_files(self):
        prior=self.page/'original.png'
        prior.write_bytes(b'partial png')
        params=self.params()
        before=test_service.snapshot(self.page)
        replace=Path.replace
        def interrupt(src,dst):
            if dst.name=='page.json':raise SystemExit
            return replace(src,dst)
        with patch.object(Path,'replace',interrupt),self.assertRaises(SystemExit):
            scan_recovery.process(params)
        page_tx.recover(self.home)
        self.assertEqual(test_service.snapshot(self.page),before)
        self.assertEqual(self.recover(params)['status'],'done')
        self.assertEqual(self.raw.read_bytes(),self.original)
        self.assertEqual(next((self.home/'废纸篓').glob('*/original.png')).read_bytes(),b'partial png')

    def test_only_normalized_original_survives(self):
        self.raw.unlink()
        self.image.save(self.page/'original.png')
        original=(self.page/'original.png').read_bytes()
        self.assertEqual(self.recover(self.params())['status'],'done')
        self.assertEqual((self.page/'original.png').read_bytes(),original)
