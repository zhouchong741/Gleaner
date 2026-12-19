"""Offline geometry checks; positions and arithmetic are synthetic."""
import unittest
from PIL import Image, ImageDraw
if __package__:
    from .layout import refine
else:
    from layout import refine


class BoundsTests(unittest.TestCase):
    def setUp(self):
        self.image=Image.new('RGB',(800,400),'white')
        self.pair=dict(id='9-2',kind='comparison',x=375,y=104,w=233,h=76,lines=['16＋17○31'])
        self.rows=[dict(text='16+17',x=284,y=116,w=78,h=35),
                   dict(text='31',x=425,y=116,w=35,h=35)]

    def test_pair_starts_outside_the_model_box(self):
        refine([self.pair],self.rows,self.image,32)
        self.assertLess(self.pair['x'],284)
        self.assertGreater(self.pair['x']+self.pair['w'],460)
        self.assertEqual(self.pair['alignment'],'paired-ocr')

    def test_wrong_line_no_match(self):
        self.rows[1]['y']+=75
        refine([self.pair],self.rows,self.image,32)
        self.assertEqual(self.pair['alignment'],'model-ocr')
        self.assertEqual(self.pair['x'],375)

    def test_duplicate_ocr_rejected(self):
        refine([self.pair],self.rows*2,self.image,32)
        self.assertEqual(self.pair['alignment'],'model-ocr')

    def test_different_column(self):
        self.rows[1]['x']=671
        refine([self.pair],self.rows,self.image,32)
        self.assertEqual(self.pair['alignment'],'model-ocr')

    def test_numbered_lines_exclude_next(self):
        d=ImageDraw.Draw(self.image)
        rows=[]
        for n,y in enumerate((80,146,222)):
            d.rectangle((56,y,571,y+28),fill='black')
            rows.append(dict(text=['8.填空','接上行','9.口算'][n],x=56,y=y,w=516,h=28))
        q=dict(id='8',kind='text',x=72,y=96,w=615,h=156,lines=['填空','接上行'])
        refine([q],rows,self.image,32)
        self.assertEqual(q['alignment'],'numbered-lines')
        self.assertLess(q['x'],56)
        self.assertGreater(q['y']+q['h'],174)
        self.assertLess(q['y']+q['h'],222)
