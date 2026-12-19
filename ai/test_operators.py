"""Synthetic local tests. No client scans or network requests required."""
import unittest
from PIL import Image, ImageDraw

if __package__:
    from .operators import check_operators
else:
    from operators import check_operators


class OperatorTests(unittest.TestCase):
    def fixture(self, symbol='+', ocr='２６＋４７', prediction='26－47'):
        page = Image.new('RGB', (200, 70), 'white')
        pen = ImageDraw.Draw(page)
        pen.line((78, 35, 122, 35), 'black', 4)
        if symbol == '+':
            pen.line((100, 13, 100, 57), 'black', 4)
        if symbol == '=':
            pen.line((78, 49, 122, 49), 'black', 4)
        if symbol == 'red':
            pen.line((100, 13, 100, 57), 'red', 4)
        r = dict(x=0, y=0, w=200, h=70)
        return dict(**r, lines=[prediction]), [dict(**r, text=ocr)], page

    def test_replaces_only_mistaken_sign(self):
        q, rows, page = self.fixture(prediction='先算26－47，再填（　　　）')
        log = check_operators(q, rows, page)
        self.assertEqual(q['lines'], ['先算26＋47，再填（　　　）'])
        self.assertEqual((log[0]['before'],log[0]['after'],log[0]['applied']), ('－','＋',True))
        self.assertEqual(check_operators(q, rows, page), [])

    def test_minus_and_unicode(self):
        for dash in ('−', '—', '-', '－'):
            q, rows, page = self.fixture('-', '26'+dash+'47', '26+47')
            self.assertTrue(check_operators(q, rows, page)[0]['applied'])
            self.assertEqual(q['lines'], ['26-47'])

    def test_veto_for_ambiguous_pixels(self):
        for symbol in ('-', '=', 'red'):
            q, rows, page = self.fixture(symbol)
            self.assertFalse(check_operators(q, rows, page)[0]['applied'])
            self.assertEqual(q['lines'], ['26－47'])

    def test_leave_disputed_multiplication_for_review(self):
        q, rows, page = self.fixture(prediction='26×47')
        self.assertFalse(check_operators(q, rows, page)[0]['applied'])
        self.assertEqual(q['lines'], ['26×47'])

    def test_duplicate_operands(self):
        q, rows, page = self.fixture()
        self.assertFalse(check_operators(q, rows*2, page)[0]['applied'])
        self.assertEqual(q['lines'], ['26－47'])

    def test_no_matching_numbers_or_outside_box(self):
        q, rows, page = self.fixture(ocr='126＋47')
        self.assertEqual(check_operators(q, rows, page), [])
        rows[0].update(text='26+47', y=75)
        self.assertEqual(check_operators(q, rows, page), [])
        self.assertEqual(q['lines'], ['26－47'])

    def test_no_handwritten_answer_reconstruction(self):
        q, rows, page = self.fixture(prediction='26○47，26＋（　）＝47')
        self.assertEqual(check_operators(q, rows, page), [])
        self.assertEqual(q['lines'], ['26○47，26＋（　）＝47'])


if __name__ == '__main__':
    unittest.main()
