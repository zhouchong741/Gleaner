"""Exercise the public transfer/restore paths on disposable libraries."""
import base64
from contextlib import nullcontext
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import backup
import backup_compact as compact
import teacher
from test_backup import library, PAGE, SAVED


class CompactTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.data = self.home/'data'
        self.root = self.home/'protected'/'restored'
        self.stage = self.home/(backup.PREFIX + 'a'*32)
        self.remote = self.home/'remote'
        library(self.data, 1)
        self.page = self.data/'papers'/PAGE
        raw = self.page/'originals'
        raw.mkdir()
        image = Image.new('RGB', (60, 80), 'white')
        image.save(raw/'scan.tiff')
        image.save(self.page/'preview.jpg', quality=90)
        image.rotate(-90, expand=True).save(self.page/'original.jpg', quality=90)
        meta = self.page/'page.json'
        meta.write_text(json.dumps(dict(json.loads(meta.read_bytes()), angle=90)))
        buf = io.BytesIO()
        image.save(buf, 'JPEG', quality=94, subsampling=0)
        html = self.page/compact.HTML
        html.write_bytes(html.read_bytes().replace(b'<image ', b'<image href="' + compact.EMBED +
                                                  base64.b64encode(buf.getvalue()) + b'" '))
        (self.page/'empty').mkdir()
        (self.page/'unknown.dat').write_bytes(b'preserve')
        self.repo = Mock(spec=backup.Repository)
        self.repo.restore.side_effect = lambda ident, stage: shutil.copytree(self.remote, stage, dirs_exist_ok=True,
                                                                             symlinks=True)

    def transfer(self):
        initial = backup.fingerprint(self.data)
        self.stage.mkdir()
        backup.prepare(self.data, self.stage, initial)
        backup._write(self.home/'pending.json', dict(ticket='a'*32, signature=initial))
        backup.transfer(self.home, 'a'*32, self.repo)
        self.assertFalse(self.stage.exists())
        self.assertEqual(backup.fingerprint(self.data), initial)
        return backup._read(self.home/'result.json')

    def test_full_roundtrip_including_shared_pdf_and_html(self):
        image = Image.new('RGB', (60, 80), 'red')
        image.save(self.page/'teacher.pdf')
        teacher.render(self.page/'teacher.pdf', 1, self.page/'pdf.png')
        image.save(self.page/'aligned.png')
        other = self.data/'papers'/('e'*20)
        shutil.copytree(self.page, other)
        for part, page in enumerate((self.page, other), 1):
            meta = page/'page.json'
            meta.write_text(json.dumps(dict(json.loads(meta.read_bytes()), id=page.name, part=part,
                                             teacher=dict(number=1, count=1))))
        before = compact.inventory(self.data)
        def store(stage):
            shutil.copytree(stage, self.remote)
            return SAVED
        self.repo.backup.side_effect = store
        result = self.transfer()
        self.assertFalse(result['error'])
        self.repo.retain.assert_called_once_with(SAVED['id'])
        self.assertEqual(result['summary']['attachments'], 2)
        self.assertEqual(len(list(self.remote.rglob('teacher.pdf'))), 1)
        for page in (self.remote/'papers').iterdir():
            for name in ('original.png', 'preview.jpg', 'original.jpg', 'pdf.png'):
                self.assertFalse((page/name).exists())
            self.assertIn(compact.TOKEN, (page/compact.HTML).read_bytes())
            for name in ('originals/scan.tiff', 'body.png', 'aligned.png', 'deepseek/review.json', 'unknown.dat'):
                self.assertEqual((page/name).read_bytes(), (self.page/name).read_bytes())
        restored = Path(backup.restore_copy(self.repo, SAVED['id'], self.root)['path'])
        self.assertEqual(compact.inventory(restored), before)
        self.assertEqual(compact.inventory(self.data), before)

    def test_mismatched_or_missing_inputs_leave_originals_intact(self):
        (self.page/'originals/scan.tiff').write_bytes(b'unknown')
        (self.page/'preview.jpg').write_bytes(b'legacy')
        (self.page/compact.HTML).write_bytes(b'custom template')
        (self.page/'original.jpg').write_bytes(b'other preview')
        shutil.copytree(self.data, self.stage)
        before = compact.inventory(self.stage)
        self.assertEqual(compact.pack(self.stage), before)
        self.assertFalse((self.stage/compact.MANIFEST).exists())
        compact.expand(self.stage)
        self.assertEqual(compact.inventory(self.stage), before)

    def test_unlinked_pdf_and_legacy_render_are_opaque(self):
        meta = self.page/'page.json'
        meta.write_text(json.dumps(dict(json.loads(meta.read_bytes()), teacher=None)))
        (self.page/'teacher.pdf').write_bytes(b'legacy file')
        (self.page/'pdf.png').write_bytes(b'legacy image')
        other = self.data/'papers'/('e'*20)
        shutil.copytree(self.page, other)
        path = other/'page.json'
        path.write_text(json.dumps(dict(json.loads(path.read_bytes()), id=other.name, part=2)))
        backup.fingerprint(self.data)
        shutil.copytree(self.data, self.stage)
        compact.pack(self.stage)
        self.assertEqual(len(list(self.stage.rglob('teacher.pdf'))), 2)
        self.assertEqual(len(list(self.stage.rglob('pdf.png'))), 2)
        compact.expand(self.stage)
        self.assertEqual(compact.inventory(self.stage), compact.inventory(self.data))

    def test_failed_rehearsal_stops_before_network(self):
        with patch.object(compact, '_expand', side_effect=ValueError):
            self.assertTrue(self.transfer()['error'])
        self.repo.backup.assert_not_called()
        self.repo.retain.assert_not_called()

    def test_incomplete_corrupt_or_unsafe_copy_is_never_published(self):
        shutil.copytree(self.data, self.stage)
        compact.pack(self.stage)
        for issue in ('version', 'page', 'name', 'source', 'html', 'digest', 'missing', 'extra', 'link', 'codec'):
            with self.subTest(issue=issue):
                shutil.copytree(self.stage, self.remote)
                marker = self.remote/compact.MANIFEST
                spec = json.loads(marker.read_bytes())
                page = self.remote/'papers'/PAGE
                if issue == 'version':
                    spec['version'] = 2
                elif issue == 'page':
                    spec['pages']['../escape'] = spec['pages'].pop(PAGE)
                elif issue == 'name':
                    spec['pages'][PAGE]['../../archive.json'] = True
                elif issue == 'source':
                    spec['pages'][PAGE]['teacher.pdf'] = '../escape'
                elif issue == 'html':
                    (page/compact.HTML).write_bytes(b'no placeholder')
                elif issue == 'digest':
                    spec['files']['papers/'+PAGE+'/original.png'] = '0'*64
                elif issue == 'missing':
                    (page/'unknown.dat').unlink()
                elif issue == 'extra':
                    (page/'extra').touch()
                elif issue == 'link':
                    (page/'original.png').symlink_to(self.page/'original.png')
                marker.write_text(json.dumps(spec))
                failure = patch.object(compact, '_encode', return_value=b'different')
                with failure if issue == 'codec' else nullcontext():
                    with self.assertRaises(RuntimeError):
                        backup.restore_copy(self.repo, SAVED['id'], self.root)
                self.assertFalse(list(self.root.iterdir()))
                shutil.rmtree(self.remote)

    def test_changed_staging_copy_cannot_trigger_retention(self):
        def changed(stage):
            (stage/compact.MANIFEST).unlink()
            return SAVED
        self.repo.backup.side_effect = changed
        self.assertTrue(self.transfer()['error'])
        self.repo.retain.assert_not_called()
