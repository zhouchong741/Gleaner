"""Synthetic PDF mapping and replacement tests. No scanner or network required."""
import base64
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw
from reportlab.pdfgen.canvas import Canvas

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine
import teacher_batch


class TeacherBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = root = Path(tmp.name)
        change = patch.multiple(engine, HOME=root, LIB=root/'papers', BIN=root/'tools')
        change.start()
        self.addCleanup(change.stop)
        first = engine.allocate('合成样题')
        self.roots = [first, engine.allocate(group=first.name), engine.allocate()]
        rows = []
        pdf = io.BytesIO()
        doc = Canvas(pdf, pagesize=(180, 240))
        for i, folder in enumerate(self.roots):
            im = Image.new('RGB', (360, 480), 'white')
            pen = ImageDraw.Draw(im)
            for k in range(6):
                y = 20 + k * 68
                pen.text((22, y), f'{k+1}.    {10+i} + {k} = (       )', fill='black', font_size=21)
                pen.rectangle((30, y+27, 95+13*k, y+43), outline='black', width=2)
            im.save(folder/'sample.png')
            pen.line((70, 20, 170, 90), fill='red', width=5)
            im.save(folder/'body.png')
            sha = hashlib.sha256((folder/'body.png').read_bytes()).hexdigest()
            engine.set_meta(folder, stage='ready' if i == 0 else 'prepared', body=sha, selected=2)
            if i < 2:
                rows.append(dict(id=folder.name, number=1+i, half='full' if i==0 else 'right', sha=sha))
                doc.setPageSize((180*(i+1), 240))
                doc.drawImage(str(folder/'sample.png'), 180*i, 0, 180, 240)
                doc.showPage()
        doc.save()
        self.raw = pdf.getvalue()
        self.params = dict(id=first.name, mappings=rows)
        self.events = []

    def test_preview_and_attach(self):
        result = teacher_batch.inspect_pdf(self.raw)
        self.assertEqual(result['count'], 2)
        self.assertEqual([(p['width'],p['height']) for p in result['pages']], [(180,240),(360,240)])
        for page in result['pages']:
            kind, encoded = page['thumb'].split(',')
            self.assertEqual(kind, 'data:image/jpeg;base64')
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as thumb:
                self.assertLessEqual(thumb.width, 200)
                self.assertLessEqual(thumb.height, 280)
                self.assertLess(thumb.getextrema()[0][0], 100)
        before = [engine.read(p/'page.json') for p in self.roots]
        response = teacher_batch.attach(self.params, self.raw, self.events.append)
        self.assertEqual(response, dict(id=self.roots[0].name, linked=2))
        self.assertIn('2/2', self.events[-1])
        for i, folder in enumerate(self.roots):
            page = engine.read(folder/'page.json')
            if i < 2:
                pdf = page.pop('teacher')
                self.assertEqual((pdf['number'], pdf['count'], pdf['half']),
                                 (1+i, 2, 'full' if not i else 'right'))
                self.assertTrue(pdf['version'])
                self.assertEqual(pdf['alignedSha'],engine.analyze.digest(folder/'aligned.png'))
                self.assertEqual((folder/'teacher.pdf').read_bytes(), self.raw)
                with Image.open(folder/'aligned.png') as aligned:
                    self.assertEqual(aligned.size, (360,480))
            self.assertEqual(page, before[i])
        # The second page's source must survive detaching the first page.
        engine.detach_pdf(self.roots[0].name)
        self.assertEqual((self.roots[1]/'teacher.pdf').read_bytes(), self.raw)
        self.assertFalse((self.home/'archive.json').exists())

    def test_invalid_image_boundaries(self):
        for sizes in (None, [], [3], [True, 1], [-1, 3], [0, 2], ['2'], [1]*201):
            with self.subTest(sizes=sizes), patch.object(engine, 'native') as native:
                with self.assertRaises(ValueError):
                    teacher_batch.images_pdf(b'12', sizes)
                native.assert_not_called()

    def test_preview_and_save_reject_version_change_during_render(self):
        root = self.roots[0]
        params = dict(id=root.name, number=2, version='first')
        (root/'teacher.pdf').write_bytes(self.raw)
        first = dict(number=1, count=2, half='full', version='first')
        latest = dict(first, version='latest')
        def replace_source(*args, **kwargs):
            engine.set_meta(root, teacher=latest)
            return {}
        for preview in (True, False):
            engine.set_meta(root, teacher=first)
            with self.subTest(preview=preview), self.assertRaisesRegex(ValueError, '已变化'):
                if preview:
                    with patch.object(teacher_batch, '_inspect', side_effect=replace_source):
                        teacher_batch.preview_original(params)
                else:
                    with patch.object(teacher_batch.teacher, 'align', side_effect=replace_source):
                        engine.attach_pdf(root.name, number=2, version='first')
            self.assertEqual(engine.read(root/'page.json')['teacher'], latest)
            self.assertFalse((root/'pdf.png').exists())
            self.assertFalse((root/'aligned.png').exists())

    @unittest.skipUnless(sys.platform in ('darwin','win32'), 'Requires a desktop image converter')
    def test_image_order_rotation_and_replacement(self):
        pictures = []
        for name, size, color in [('PNG', (240, 360), 'red'), ('JPEG', (400, 240), 'blue')]:
            image = Image.new('RGB', size, color)
            buffer = io.BytesIO()
            image.save(buffer, name)
            pictures.append(buffer.getvalue())
        raw = teacher_batch.images_pdf(b''.join(pictures), list(map(len, pictures)))
        result = teacher_batch.inspect_pdf(raw)
        self.assertEqual(result['count'], 2)
        for index, item in enumerate(result['pages']):
            self.assertEqual(item['width'] < item['height'], index == 0)
            with Image.open(io.BytesIO(base64.b64decode(item['thumb'].split(',', 1)[1]))) as thumb:
                r, _, b = thumb.getpixel((10, 10))
                self.assertGreater(r if index == 0 else b, 230)
        teacher_batch.attach(dict(self.params, kind='images'), raw, self.events.append)
        root = self.roots[0]
        saved = engine.attach_pdf(root.name, 2, 'left', rotation=90)
        self.assertEqual(saved['teacher']['kind'], 'images')
        self.assertEqual(saved['teacher']['alignedSha'],engine.analyze.digest(root/'aligned.png'))
        self.assertEqual(saved['teacher']['number'], 2)
        before = (root/'page.json').read_bytes()
        with self.assertRaisesRegex(ValueError, '第 2 张'):
            teacher_batch.images_pdf(pictures[0]+b'bad', [len(pictures[0]), 3])
        self.assertEqual(before, (root/'page.json').read_bytes())
        self.assertEqual(raw, (root/'teacher.pdf').read_bytes())
        teacher_batch.attach(self.params, self.raw, self.events.append)
        self.assertNotEqual(engine.read(root/'page.json')['teacher'].get('kind'), 'images')

    def test_invalid_or_stale_mapping(self):
        first, second = self.params['mappings']
        bad = [[], [first, first], [dict(second, id=self.roots[2].name)],
               [dict(second, number=True)], [dict(second, half='bad')], [dict(first, rotation=False)],
               [dict(first, rotation=-90)], [dict(first, rotation=45)], [dict(first, rotation='90')],
               [dict(second, sha='wrong')], [dict(first, id='../')]]
        for rows in bad:
            with self.assertRaises(ValueError):
                teacher_batch.attach(dict(self.params, mappings=rows), self.raw, self.events.append)
        (self.roots[1]/'body.png').write_bytes(b'stale body')
        with self.assertRaisesRegex(ValueError, '已变化'):
            teacher_batch.attach(self.params, self.raw, self.events.append)
        self.assertEqual(self.events, [])

    def test_clockwise_rotation_before_page_split(self):
        # A portrait PDF with red at top, blue at bottom. Turn it clockwise
        # to put blue on the left, red on the right before selecting halves.
        buf = io.BytesIO()
        doc = Canvas(buf, pagesize=(180, 480))
        for y, color in [(0, (0,0,1)), (240, (1,0,0))]:
            doc.setFillColorRGB(*color)
            doc.rect(0, y, 180, 240, fill=1, stroke=0)
        doc.showPage()
        doc.save()
        for row, half in zip(self.params['mappings'], ('left','right')):
            row.update(number=1, half=half, rotation=90)
        teacher_batch.attach(self.params, buf.getvalue(), self.events.append)
        for folder, color in zip(self.roots, ((0,0,255), (255,0,0))):
            self.assertEqual(engine.read(folder/'page.json')['teacher']['rotation'], 90)
            with Image.open(folder/'pdf.png') as page:
                self.assertEqual(page.size, (1000,750))
                self.assertEqual(page.getpixel((500,375)), color)
        result = engine.attach_pdf(self.roots[0].name, 1, 'left', rotation=270)
        self.assertEqual(result['teacher']['rotation'], 270)
        with Image.open(self.roots[0]/'pdf.png') as page:
            self.assertEqual(page.getpixel((500,375)), (255,0,0))

    def test_bad_pdf_and_render_failure_keep_previous_attachments(self):
        for bad in (b'not PDF', b'%PDF-broken'):
            with self.assertRaises(ValueError):
                teacher_batch.inspect_pdf(bad)
        for name in ('teacher.pdf', 'pdf.png', 'aligned.png'):
            (self.roots[0]/name).write_bytes(b'old content')
        before = self.contents()
        self.params['mappings'][1]['number'] = 3
        with self.assertRaisesRegex(ValueError, '共 2 页'):
            teacher_batch.attach(self.params, self.raw, self.events.append)
        self.assertEqual(self.contents(), before)

    def test_write_failure_rolls_back_every_page(self):
        for name in ('teacher.pdf', 'pdf.png', 'aligned.png'):
            (self.roots[0]/name).write_bytes(b'old content')
        before = self.contents()
        original = Path.replace
        def fail(source, target):
            if target == self.roots[1]/'page.json':
                raise OSError('simulated disk failure')
            return original(source, target)
        with patch.object(Path, 'replace', fail), self.assertRaises(OSError):
            teacher_batch.attach(self.params, self.raw, self.events.append)
        self.assertEqual(self.contents(), before)

    def contents(self):
        return {p:p.read_bytes() for p in self.home.rglob('*') if p.is_file()}
