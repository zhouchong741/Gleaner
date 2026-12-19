"""Run from the paper project using a Python with Pillow and NumPy."""
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'ai'),str(ROOT/'shiti')]
import marks


class MarkReview(unittest.TestCase):
    def build(self, lines, current='unclear', others='unclear'):
        img=Image.new('RGB',(800,240),'white')
        pen=ImageDraw.Draw(img)
        for line in lines: pen.line(line,fill='#f02d50',width=4)
        items=[dict(id=str(x),x=x,y=0,w=200,h=220,mark=others) for x in [0,225,460]]
        items[0]['mark']=current
        marks.reclassify(items,[],img,[{'h':40}])
        return [q['status'] for q in items]

    def test_cross(self):
        self.assertEqual(self.build([(100,30,180,110),(180,30,100,110)]),['cross','none','none'])

    def test_check(self):
        self.assertEqual(self.build([(100,60,115,80),(115,80,185,35)]),['none']*3)

    def test_red_score(self):
        self.assertEqual(self.build([(142,30,134,140),(90,88,160,54)]),['none']*3)

    def test_slashed_check(self):
        self.assertEqual(self.build([(100,60,115,80),(115,80,185,35),(115,32,172,109)]),['cross','none','none'])

    def test_conflict(self):
        self.assertEqual(self.build([(100,30,180,110),(180,30,100,110)],'correct'),['uncertain','none','none'])

    def test_selective_doubt(self):
        self.assertEqual(self.build([],others='none'),['uncertain','none','none'])


if __name__=='__main__':
    unittest.main()
