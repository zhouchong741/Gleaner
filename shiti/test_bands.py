"""Synthetic projection tests. No page labels, OCR, or model calls required."""
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

try:
    from . import bands
except ImportError:
    import bands


class BandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'reference.png'
        self.page = Image.new('L', (1000, 1000), 255)
        self.pen = pen = ImageDraw.Draw(self.page)
        for i in range(0, 1000, 25):
            pen.line((0,i,999,i),fill=220)
            pen.line((i,0,i,999),fill=196)
        pen.line((940,0,935,999),fill=0,width=3)
        pen.line((0,3,999,4),fill=0,width=2)

    def test_table_and_figure(self):
        self.pen.rectangle((100,90,249,129),fill=0)
        self.pen.rectangle((102,133,220,141),fill=0)
        self.pen.rectangle((75,201,799,520),outline=0)
        self.pen.line((75,320,799,320),fill=0)
        self.pen.line((343,201,343,520),fill=0)
        self.pen.ellipse((230,640,560,870),outline=0,width=2)
        self.page.save(self.path)
        self.assertEqual(bands.find_bands(self.path), [[90,142],[201,521],[640,871]])

    def test_column_snap(self):
        for x in (32,275,518,761):
            for k in range(7):
                self.pen.rectangle((x+30*k,233,x+30*k+22,273),fill=0)
        self.pen.rectangle((0,314,980,380),fill=0)
        self.page.save(self.path)
        for x0,x1 in ((281,465), (230,520), (270,478)):
            left,top,right,bottom = bands.snap_x(self.path, [x0,225,x1,285])
            self.assertEqual((top,bottom), (225,285))
            self.assertTrue(235 < left < 275)
            self.assertTrue(477 < right < 518)
        self.assertEqual(bands.snap_x(self.path, [0,225,1000,285]), [24,225,972,285])

    def test_empty_and_invalid(self):
        self.page.save(self.path)
        self.assertFalse(bands.find_bands(self.path))
        self.assertEqual(bands.snap_x(self.path, [80,50,425,215]), [80,50,425,215])
        for rect in (None, [], [500,30,500,850], [0,1,1001,999], [0,1,None,999]):
            with self.assertRaises(ValueError):
                bands.snap_x(self.path, rect)


if __name__ == '__main__':
    unittest.main()
