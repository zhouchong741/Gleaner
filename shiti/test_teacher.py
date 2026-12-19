"""Offline teacher-PDF checks. No scan, personal files or cloud account required."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw
from reportlab.pdfgen.canvas import Canvas

try:
    from . import teacher
except ImportError:
    import teacher


class TeacherTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.scan, self.pdf = root/'scan.png', root/'teacher.pdf'
        self.rendered, self.output = root/'page.png', root/'aligned.png'
        teacher_body = root/'questions.png'
        img = Image.new('RGB', (540, 660), 'white')
        pen = ImageDraw.Draw(img)
        for i in range(7):
            y = 10+i*90
            pen.text((15, y), f'{i+1}.   {64-i} + {23+i} = (        )', fill='black', font_size=25)
            pen.rectangle((25+i*8, y+40, 215+i*14, y+64), outline='black', width=3)
        img.save(teacher_body)
        pen.line(((240, 10), (325, 78)), fill='red', width=7)
        pen.line(((325, 10), (240, 78)), fill='red', width=7)
        img.save(self.scan)
        c = Canvas(str(self.pdf), pagesize=(360, 450))
        c.drawImage(str(teacher_body), 36, 30, 270, 330)
        c.showPage()
        c.setPageSize((720, 450))
        c.drawImage(str(teacher_body), 396, 30, 270, 330)
        c.showPage()
        c.save()

    def test_registration_and_half_pages(self):
        for number, half in ((1,'full'), (2,'right')):
            with self.subTest(half=half):
                self.assertEqual(teacher.render(self.pdf, number, self.rendered, half), 2)
                fit = teacher.align(self.scan, self.rendered, self.output)
                self.assertTrue(fit['reliable'], fit)
                json.dumps(fit, allow_nan=False)
                for val, expected in zip(fit['rect'], (.1,.2,.85,420/450)):
                    self.assertAlmostEqual(val, expected, delta=.008)
                with Image.open(self.output) as out:
                    self.assertEqual(out.size, (540,660))
                    self.assertEqual(out.mode, 'RGB')
                    self.assertEqual(out.getchannel('G').tobytes(),out.getchannel('R').tobytes())
        teacher.render(self.pdf, 2, self.rendered, 'left')
        result = teacher.align(self.scan, self.rendered, self.output)
        self.assertFalse(result['reliable'])

    def test_manual_and_failures(self):
        teacher.render(self.pdf, 1, self.rendered)
        rect = [.1, .2, .85, 420/450]
        result = teacher.align(self.scan, self.rendered, self.output, rect)
        self.assertEqual(result['method'], 'manual')
        self.assertEqual(result['angle'], 0)
        for a,b in zip(result['rect'],rect):
            self.assertAlmostEqual(a,b)
        before = self.output.read_bytes()
        for bad in ([0,1,1,0], [0,0,1,1.1], [float('nan'),0,1,1], [], 'bad'):
            with self.assertRaises(ValueError):
                teacher.align(self.scan, self.rendered, self.output, bad)
        self.assertEqual(before, self.output.read_bytes())
        with self.assertRaises(ValueError):
            teacher.render(self.pdf, 0, self.output)
        with self.assertRaisesRegex(ValueError,'共 2 页'):
            teacher.render(self.pdf, 3, self.output)
        with self.assertRaises(ValueError):
            teacher.render(self.pdf, 1, self.output, 'bottom')
        with self.assertRaises(ValueError):
            teacher.render(self.pdf, 1, self.pdf)
        self.assertEqual(before, self.output.read_bytes())


if __name__ == '__main__':
    unittest.main()
