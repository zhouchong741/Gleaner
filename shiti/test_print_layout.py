"""Synthetic checks for old recognition results. Never touch a user's library."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

import print_layout as layout


class LayoutTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.addCleanup(layout._page.cache_clear)
        self.root = root = Path(work.name)
        (root/'deepseek').mkdir()
        self.report = root/'deepseek/review.json'
        self.question = dict(id='8', x=15, y=20, w=540, h=120, lines=['人民币12元'])
        self.report.write_text(json.dumps(dict(questions=[self.question])))
        Image.new('L', (600, 800), 'white').save(root/'body.png')
        self.meta = dict(body='v1')

    def test_legacy_missing_sidecar_no_disk_migration_or_stale_cache(self):
        before = {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        first = layout.layout(self.root, self.meta, [])
        self.assertEqual(first['questions'][0]['content'], '人民币12元')
        self.assertEqual(before, {p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        (self.root/'body-ocr.json').write_text('{')
        self.question['lines'] = ['新题 25－3']
        self.report.write_text(json.dumps(dict(questions=[self.question])))
        second = layout.layout(self.root, self.meta, [])
        self.assertEqual(second['questions'][0]['content'], '新题25−3')
        self.assertIsNot(first['questions'], second['questions'])

    def test_line_positions_skip_only_printed_number(self):
        letters = [(x, 0, 17, 18) for x in (50,70,90)]
        numbers = [(0, 0, 9, 14), (12, 12, 4, 4)]
        last = [(50, 32, 6, 14), (60, 32, 10, 14), (75, 32, 17, 18)]
        rows = [dict(rect=(0,0,107,18), glyphs=numbers+letters),
                dict(rect=(50,32,42,18), glyphs=last)]
        samples = []
        plan = layout._positions(self.question, rows, 20, samples, Image.new('L',(120,60)))
        self.assertEqual([r['count'] for r in plan], [3, 3])
        self.assertEqual(plan[0]['centers'], [58.5, 78.5, 98.5])
        self.assertEqual(''.join(s for s,_ in samples), '人民币12元')

    def test_only_trusted_master_can_supply_graphics(self):
        Image.new('RGB', (600,800), 'red').save(self.root/'aligned.png')
        region = dict(rows=[], figures=[(12,4,50,50)])
        with patch.object(layout, 'detect', return_value=region):
            for link in [None,dict(reliable=False),dict(alignedSha='other')]:
                plan = layout.layout(self.root, dict(self.meta,teacher=link), [])
                self.assertFalse(plan['clean'])
                self.assertEqual(plan['questions'][0]['figures'], [])
            plan = layout.layout(self.root, dict(self.meta,teacher=dict(version='old')), [])
            self.assertTrue(plan['clean'])
            figure, = plan['questions'][0]['figures']
            self.assertTrue(figure['png'].startswith('iVBOR'))
            self.assertEqual((figure['w'],figure['h']), (50,50))

    def test_caption_only_deduplicates_with_matching_values_inside_illustration(self):
        lines = ['买了几件？', '每件12元', '每件21元', '另一件免费']
        ocr = [dict(x=60,y=25,w=40,h=10,text='每件12元'),
               dict(x=60,y=120,w=40,h=10,text='另一件免费')]
        self.assertEqual(layout._captions(lines,[dict(x=0,y=0,w=80,h=50)],(20,10),ocr), [1])

    def test_shared_chart_excludes_neighboring_questions(self):
        question = dict(x=0,y=200,w=900,h=50)
        box = dict(x=0,y=0,w=900,h=600)
        previous = dict(x=10,y=10,w=880,h=70)
        with patch.object(layout, 'detect', return_value=dict(figures=[(50,10,20,25)])):
            fig = layout._shared_figure(question, box, Image.new('L',(900,600)), 20, [previous,question])
            self.assertEqual(fig['h'],120)
            previous['h'] = 182
            self.assertIsNone(layout._shared_figure(question, box, Image.new('L',(900,600)), 20, [previous]))
