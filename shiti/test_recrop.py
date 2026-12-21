"""A linked original must survive a new crop, including a failed alignment."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import engine
import page_health
import teacher


class Recrop(unittest.TestCase):
    def setUp(self):
        home=Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.multiple(engine,HOME=home,LIB=home/'papers',BIN=home/'tools'))
        self.enterContext(patch.object(engine,'native',return_value=Path(__file__).resolve()))
        self.ocr=self.enterContext(patch.object(engine.analyze,'prepare',side_effect=self.prepare))
        self.root=root=engine.allocate('裁切测试')
        self.image=Image.new('RGB',(500,700),'white')
        self.image.save(root/'original.png')
        self.image.save(root/'teacher.pdf')
        engine.prepare(root)
        self.render=self.enterContext(patch.object(teacher,'render',side_effect=self.draw))
        self.align=self.enterContext(patch.object(teacher,'align',side_effect=self.resize))
        self.original=engine.attach_pdf(root.name,rect=[0,0,1,1])['teacher']
        self.files={k:(root/k).read_bytes() for k in ('teacher.pdf','pdf.png','aligned.png')}
        self.before=page_health.verify_page(root,None)

    def draw(self,source,number,path,*args):
        self.image.save(path)
        return 1

    def resize(self,body,pdf,path,rect=None):
        with Image.open(body) as image:
            image.save(path)
        return dict(reliable=True,rect=rect or [0,0,1,1])

    def prepare(self,source,out,*args):
        with Image.open(source) as image:
            image.save(out/'body.png')
            engine.write(out/'body-ocr.json',dict(bounds=[0,0,*image.size],rows=[{},{}],
                         sha256=engine.analyze.digest(out/'body.png')))

    def test_same_crop_retains_version_and_match_then_rotation_realigns(self):
        engine.set_meta(self.root,autoMatch={'saved':True})
        same=engine.prepare(self.root,[0,0,1,1])
        self.assertEqual(same['teacher'],self.original)
        self.assertTrue(same['autoMatch']['saved'])
        self.assertEqual(self.align.call_count,1)
        new=engine.prepare(self.root,[0,0,.8,1],90)
        self.assertNotIn('autoMatch',new)
        self.assertEqual(new['teacher']['rotation'],90)
        self.assertNotEqual(new['teacher']['version'],self.original['version'])
        self.assertEqual(page_health.verify_page(self.root,self.before)['pdfSha'],self.before['pdfSha'])

    def test_uncertain_alignment_keeps_old_files_until_explicit_manual_alignment(self):
        self.align.side_effect=None
        self.align.return_value=dict(reliable=False)
        pending=engine.prepare(self.root,[0,0,.8,1])
        self.assertTrue(pending['teacher']['pendingAlignment'])
        with self.assertRaisesRegex(ValueError,'重新对齐'):
            engine.identify(self.root.name,pending['body'],key_provider=self.fail)
        with self.assertRaisesRegex(ValueError,'手动框选'):
            engine.attach_pdf(self.root.name,version=self.original['version'])
        for k,raw in self.files.items():
            self.assertEqual((self.root/k).read_bytes(),raw)
        page_health.verify_page(self.root,self.before)
        self.align.side_effect=self.resize
        linked=engine.attach_pdf(self.root.name,rect=[0,0,1,1],version=self.original['version'])
        self.assertNotIn('pendingAlignment',linked['teacher'])
        page_health.verify_page(self.root,self.before)

    def test_ocr_failure_retains_attachment_and_checks_bytes(self):
        self.ocr.side_effect=ValueError('定位失败')
        pending=engine.prepare(self.root,angle=90)
        self.assertTrue(pending['teacher']['pendingAlignment'])
        self.assertEqual(page_health.verify_page(self.root,self.before)['pdfSha'],self.before['pdfSha'])
        (self.root/'teacher.pdf').write_bytes(b'broken')
        with self.assertRaises(page_health.OriginalError):
            page_health.verify_page(self.root,self.before)
