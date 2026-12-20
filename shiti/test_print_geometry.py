"""Offline fixtures for local, handwriting-safe worksheet layout detection."""
import unittest

from PIL import Image, ImageDraw, ImageOps

try:
    from .print_geometry import detect
except ImportError:
    from print_geometry import detect


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.crop = Image.new('L', (550, 230), 255)
        self.draw = ImageDraw.Draw(self.crop)

    def stamp(self, left, top, count):
        for x in range(left, left+36*count, 36):
            self.draw.rectangle((x, top, x+28, top+27), outline=20, width=3)

    def test_side_diagram_spanning_lines(self):
        self.stamp(16, 18, 9)
        self.stamp(16, 83, 8)
        self.stamp(16, 148, 4)
        self.draw.rectangle((374, 10, 531, 210), outline=0, width=1)
        self.draw.ellipse((395, 34, 495, 128), outline=45, width=2)
        for mirrored in (False, True):
            base = ImageOps.mirror(self.crop) if mirrored else self.crop
            for scale in (1, 2):
                with self.subTest(mirrored=mirrored, scale=scale):
                    image = base.resize((550*scale, 230*scale), Image.Resampling.NEAREST)
                    before = image.tobytes()
                    found = detect(image, 32*scale, ['根据示意图填空'])
                    self.assertEqual([len(row['glyphs']) for row in found['rows']], [9,8,4])
                    self.assertEqual(len(found['figures']), 1)
                    x,y,w,h = found['figures'][0]
                    self.assertLessEqual(y, 10*scale)
                    self.assertGreaterEqual(y+h, 211*scale)
                    if mirrored:
                        self.assertLessEqual(x, 18*scale)
                        self.assertGreaterEqual(x+w, 176*scale)
                        self.assertLess(x+w, found['rows'][0]['rect'][0])
                    else:
                        self.assertLessEqual(x, 374*scale)
                        self.assertGreaterEqual(x+w, 532*scale)
                        self.assertGreater(x, (16+36*9)*scale)
                    self.assertEqual(before, image.tobytes())

    def test_standalone_illustrations_above_and_below(self):
        self.draw.rectangle((32, 0, 115, 61), fill=25)
        self.draw.rectangle((215, 1, 356, 61), fill=38)
        self.stamp(12, 96, 12)
        self.draw.rectangle((410, 142, 549, 229), outline=0, width=4)
        found = detect(self.crop, 32, ['请回答问题'])
        self.assertEqual(len(found['rows']), 1)
        self.assertEqual(found['rows'][0]['rect'][1], 96)
        self.assertEqual(len(found['figures']), 2)
        self.assertEqual(found['figures'][0][1], 0)
        x,y,w,h = found['figures'][1]
        self.assertEqual((x+w, y+h), self.crop.size)

    def test_detached_price_labels_stay_with_figure(self):
        for x in (20, 220, 410):
            self.draw.rectangle((x, 10, x+67, 72), outline=0, width=3)
            self.stamp(x, 85, 2)
        self.stamp(20, 170, 11)
        found = detect(self.crop, 32, ['一共需要多少钱？'])
        self.assertEqual([row['rect'][1] for row in found['rows']], [170])
        _,top,_,height = found['figures'][0]
        self.assertGreaterEqual(top+height, 113)
        self.assertLess(top+height, 170)

    def test_letter_boxes_preserve_digits_punctuation_and_blanks(self):
        self.stamp(12, 40, 1)
        # Detached side strokes of a character like 小.
        for bounds in [(48, 49, 52, 57), (56, 40, 63, 67), (68, 48, 72, 55),
                       (86, 43, 99, 66), (104, 43, 117, 66), (122, 60, 128, 67),
                       (141, 43, 148, 67), (277, 43, 284, 67)]:
            self.draw.rectangle(bounds, fill=0)
        self.stamp(305, 40, 2)
        self.stamp(12, 125, 9)
        found = detect(self.crop, 32, ['大小13，（　　　）十七'])
        self.assertFalse(found['figures'])
        self.assertEqual([len(row['glyphs']) for row in found['rows']], [9,9])
        self.assertEqual([g[0] for g in found['rows'][0]['glyphs']],
                         [12, 48, 86, 104, 122, 141, 277, 305, 341])

    def test_a_scan_never_supplies_original_pixels(self):
        self.stamp(16, 18, 9)
        self.stamp(16, 83, 8)
        self.draw.rectangle((374, 10, 531, 210), outline=0, width=3)
        # A pencil stroke bridges both lines.
        self.draw.line((20, 19, 235, 135), fill=130, width=4)
        found = detect(self.crop.convert('RGB'), 32, ['参考右侧示意图'], clean=False)
        self.assertEqual(found['figures'], [])
        self.assertEqual([len(row['glyphs']) for row in found['rows']], [9,8])

    def test_noise_and_bad_scale(self):
        self.draw.point((48, 12), fill=0)
        self.draw.line((0, 82, 549, 82), fill=204)
        for em in (0, float('nan'), 30):
            self.assertEqual(detect(self.crop, em, []), {'rows':[], 'figures':[]})
