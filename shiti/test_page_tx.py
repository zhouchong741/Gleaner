"""Interrupted page writes must be recoverable independently of any staging folder."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))

import backup
import engine
import page_tx


class PageWrites(TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.multiple(engine, HOME=self.home, LIB=self.home/'papers', BIN=self.home/'tools'))
        self.first = engine.allocate('原名称')
        self.second = engine.allocate(group=self.first.name)
        for page in (self.first,self.second):
            engine.set_meta(page,stage='local')
        self.files = ['teacher.pdf','pdf.png','aligned.png']
        for name in self.files:
            (self.first/name).write_bytes(b'old')
        self.before = self.snapshot()

    def snapshot(self):
        return {p:p.read_bytes() for p in engine.LIB.rglob('*') if p.is_file()}

    def fail(self, error):
        replace = Path.replace
        def interrupt(src,dst):
            if dst.name=='page.json' and (dst.parent==self.second or not self.renaming):
                raise error
            return replace(src,dst)
        self.renaming = False
        return patch.object(Path,'replace',interrupt)

    def test_single_attach_detach_and_rename(self):
        import teacher
        def render(source,number,dest,*args):
            dest.write_bytes(b'new')
            return 1
        def align(body,pdf,dest,*args):
            dest.write_bytes(b'new')
            return {}
        engine.set_meta(self.first,body='scan')
        self.before = self.snapshot()
        with self.fail(OSError('full')),patch.object(teacher,'render',render),patch.object(teacher,'align',align):
            with self.assertRaises(OSError):
                engine.attach_pdf(self.first.name,upload=b'%PDF-new')
            self.assertEqual(self.before,self.snapshot())
            with self.assertRaises(OSError):
                engine.detach_pdf(self.first.name)
            self.assertEqual(self.before,self.snapshot())
            self.renaming = True
            with self.assertRaises(OSError):
                engine.rename(self.second.name,'更新')
            self.assertEqual(self.before,self.snapshot())
        self.assertFalse((self.home/page_tx.ACTIVE).exists())

    def test_restart_after_interruption_and_interrupted_rollback(self):
        with self.fail(SystemExit()), self.assertRaises(SystemExit):
            with TemporaryDirectory(dir=self.home) as tmp:
                stage = Path(tmp)
                (stage/'body.png').write_bytes(b'new')
                engine.publish(self.first,stage,['body.png'],remove=self.files,stage='prepared')
        self.assertTrue((self.first/'body.png').exists())
        self.assertFalse((self.first/'teacher.pdf').exists())
        with self.assertRaises(RuntimeError):
            backup.fingerprint(self.home,allow_new=True)
        with patch('page_tx.os.replace',side_effect=OSError()),self.assertRaises(OSError):
            page_tx.recover(self.home)
        self.assertTrue((self.home/page_tx.ACTIVE).is_dir())
        page_tx.recover(self.home)
        page_tx.recover(self.home)
        self.assertEqual(self.before,self.snapshot())
        self.assertFalse((self.home/page_tx.ACTIVE).exists())

    def test_invalid_manifest_cannot_delete_unrelated_file(self):
        undo = self.home/page_tx.ACTIVE
        undo.mkdir()
        (undo/'files.json').write_text('[["papers/' + self.first.name + '/../../archive.json",false]]')
        archive = self.home/'archive.json'
        archive.write_bytes(b'old')
        with self.assertRaises(ValueError):
            page_tx.recover(self.home)
        self.assertEqual(archive.read_bytes(),b'old')
