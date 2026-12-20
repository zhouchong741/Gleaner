"""Synthetic letterforms only. No access to a user's library is needed."""
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageOps

try:
    from . import print_fonts as fonts
except ImportError:
    import print_fonts as fonts


def render(name, text):
    face = fonts._fonts()[name].font_variant(size=42)
    for char in text:
        page = Image.new('L', (112, 112), 'white')
        ImageDraw.Draw(page).text((20, 20), char, font=face, fill=24)
        yield char, page.crop(ImageOps.invert(page).getbbox())


class FontTests(unittest.TestCase):
    def test_unavailable_and_unusable(self):
        blank = Image.new('L', (35, 42), 'white')
        unknown = {'han': None, 'digits': None}
        self.assertEqual(fonts.choose_fonts([]), unknown)
        self.assertEqual(fonts.choose_fonts((c, blank) for c in '学校题目123'), unknown)
        self.assertEqual(fonts.choose_fonts([(None, blank), ('1', None), ('++', blank)]), unknown)
        with patch.object(fonts, '_fonts', return_value={}):
            self.assertEqual(fonts.choose_fonts((c, blank) for c in '学校123'), unknown)

    def test_repeated_glyph_is_not_evidence_of_a_family(self):
        glyph = Image.new('L', (25, 39), 'white')
        ImageDraw.Draw(glyph).ellipse((0, 0, 24, 38), outline='black', width=3)
        self.assertIsNone(fonts.choose_fonts([('0', glyph)]*50)['digits'])

    def test_independent_families_at_a_different_size(self):
        installed = fonts._fonts()
        if not all(name in installed for name in fonts.HAN + fonts.DIGITS):
            self.skipTest('Requires the macOS comparison fonts')
        for index, name in enumerate(fonts.HAN):
            numbers = ('Times New Roman', 'SimSong', 'Arial')[index % 3]
            with self.subTest(name=name, digits=numbers):
                samples = list(render(name, '学校组织运动会元旦演出小猴子开车'))
                samples += list(render(numbers, '0123456789'))
                self.assertEqual(fonts.choose_fonts(samples), {'han': name, 'digits': numbers})


if __name__ == '__main__':
    unittest.main()
