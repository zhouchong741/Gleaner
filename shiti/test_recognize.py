"""Offline tests. Use a stub transport; never depend on API credentials."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

PROJECT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROJECT / d) for d in ('shiti', 'ai')]
import recognize
import analyze

QUESTION = {
    'id': '2', 'kind': 'text', 'mark': 'none', 'instruction': '翻译。',
    'lines': ['blue （　　　）'], 'tables': [], 'doubt': '',
    'left': 100, 'right': 500, 'top': 100, 'bottom': 250,
    'topic': '颜色', 'answer': '蓝色', 'explain': 'blue 表示蓝色。',
}


class Recognition(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.body = self.root / 'body.png'
        Image.new('RGB', (600,800), 'white').save(self.body)
        self.meta = dict(rows=[], bounds=[0,0,600,800], sha256=analyze.digest(self.body))
        analyze.write_json(self.root / 'body-ocr.json', self.meta)
        self.mock = patch('deepseek.http.client.HTTPSConnection')
        self.connection = self.mock.start().return_value
        self.addCleanup(self.mock.stop)

    def respond(self, items):
        response = self.connection.getresponse.return_value
        response.status = 200
        choice = dict(finish_reason='stop',message=dict(content=json.dumps(dict(questions=items))))
        response.read.return_value = json.dumps(dict(choices=[choice],usage=dict(total_tokens=21)))

    def test_one_request_and_private_answer(self):
        self.respond([QUESTION])
        sample_key = 'offline-test-credential'
        path = recognize.run(self.root, sample_key, '英语')
        self.connection.request.assert_called_once()
        _,endpoint,body,headers = self.connection.request.call_args.args
        self.assertEqual(endpoint, '/chat/completions')
        self.assertEqual(headers['Authorization'], 'Bearer '+sample_key)
        fields = json.loads(body)['messages'][0]['content']
        self.assertEqual(len(fields), 2)
        self.assertEqual(base64.b64decode(fields[-1]['image_url']['url'].split(',')[1]),
                         self.body.read_bytes())
        self.assertIn('英语', fields[0]['text'])
        self.assertIn('"answer"', fields[0]['text'])
        self.assertNotIn(QUESTION['answer'], path.read_text())
        report = json.loads((path.parent / 'review.json').read_text())
        q = report['questions'][0]
        for field in ('topic','answer','explain','lines'):
            self.assertEqual(q[field], QUESTION[field])
        self.assertEqual(report['run']['usage']['total_tokens'], 21)
        self.assertEqual(len(list(self.root.glob('deepseek-usage-*.json'))), 1)
        for item in self.root.rglob('*'):
            if item.is_file():
                self.assertNotIn(sample_key.encode(), item.read_bytes())
        # The same prediction can be replayed without any cloud request.
        recognize.run(self.root, '', '英语', cached=path.parent / 'prediction.json')
        self.connection.request.assert_called_once()

    def test_rejects_bad_shapes(self):
        for fields in (dict(id='2</script>'),dict(id=''),dict(top=999),dict(left=-10),
                       dict(lines=[]),dict(topic=['颜色']),dict(bottom=1001)):
            with self.subTest(fields=fields):
                self.respond([{**QUESTION,**fields}])
                with self.assertRaises(ValueError):
                    recognize.run(self.root, 'offline')
        self.respond([QUESTION, deepcopy(QUESTION)])
        with self.assertRaisesRegex(ValueError,'重复题号'):
            recognize.run(self.root, 'offline')

    def test_printed_ids_keep_context_and_survive_replay(self):
        pairs = [('第７题（２）','7-2'), ('二、３（１）','二-3-1'), ('8．2','8-2'),
                 ('9①','9-1'), ('（1）','1'), ('六 — 4','六-4'), ('二1','二-1'),
                 ('3.4','3.4'), (12,'12'), ('⑫','12'), ('3-2','3-2')]
        for label, expected in pairs:
            with self.subTest(label=label):
                self.assertEqual(recognize._number(label), expected)
        self.respond([{**QUESTION,'id':'第７题（２）'}])
        path = recognize.run(self.root, 'offline', '数学')
        raw = recognize.recovery(self.root, self.meta['sha256'], '数学')
        self.assertEqual(json.loads(raw.read_text())['questions'][0]['id'],'第７题（２）')
        self.assertIsNone(recognize.recovery(self.root, '0'*64, '数学'))
        self.assertIsNone(recognize.recovery(self.root, self.meta['sha256'], '英语'))
        recognize.run(self.root, '', '数学', cached=raw)
        self.assertEqual(json.loads((path.parent/'review.json').read_text())['questions'][0]['id'],'7-2')
        self.connection.request.assert_called_once()

    def test_separate_repeated_and_nonstandard_numbers_never_print_internal_ids(self):
        self.respond([{**QUESTION,'id':ident,'top':40+i*180,'bottom':170+i*180,'mark':'wrong'}
                      for i,ident in enumerate(['2（1）', '2-1', '选择题A', '第３题'])])
        path = recognize.run(self.root, 'offline')
        for _ in range(2):
            items = json.loads((path.parent/'review.json').read_text())['questions']
            self.assertEqual(len({q['id'] for q in items}), 4)
            self.assertEqual(items[-1]['id'], '3')
            drawing = path.read_text().split('<g id="blankSheet"',1)[1].split('</defs>',1)[0]
            for item in items[:-1]:
                self.assertIn('题号待核对',item['title'])
                self.assertNotIn(item['id'],drawing)
            recognize.run(self.root, '', cached=path.parent/'prediction.json')
        self.connection.request.assert_called_once()

    def test_invalid_payload_is_private_and_does_not_block_recropping(self):
        self.respond([{**QUESTION,'id':'2</script>'}])
        with self.assertRaisesRegex(ValueError, '无效字符'):
            recognize.run(self.root, 'offline')
        self.assertTrue((self.root/'deepseek/response.json').is_file())
        self.assertFalse((self.root/'deepseek/prediction.json').exists())
        self.assertIsNone(recognize.recovery(self.root, self.meta['sha256'], '数学'))

    def test_section_label_preserves_existing_box_associations(self):
        import editor_live
        self.respond([{**QUESTION,'id':'选择题-３','mark':'wrong'}])
        path = recognize.run(self.root, 'offline')
        html, items = editor_live.build(path)
        self.assertEqual(items[0]['title'], '选择题 · 第 3 题')
        self.assertIn('选择题 · 第 3 题',html)
        raw = path.with_name('response.json')
        response = json.loads(raw.read_text())
        response['run']['sha256'] = '0'*64
        analyze.write_json(raw,response)
        _, old = editor_live.build(path)
        self.assertIn('题号待核对',old[0]['title'])
        self.assertEqual(items[0]['id'],old[0]['id'])

    def test_input_hash_and_missing_key(self):
        with self.assertRaisesRegex(ValueError, 'API Key'):
            recognize.run(self.root, '')
        self.body.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'OCR'):
            recognize.run(self.root, 'offline')
        self.connection.request.assert_not_called()

    def test_comparisons(self):
        for expr,answer in [('34＋9○51','＜'),('25－8○32−15','＝'),('6○4','＞')]:
            self.assertEqual(recognize._comparison(expr)[0],answer)
        self.assertIsNone(recognize._comparison('4×6○27'))
        self.assertIsNone(recognize._comparison('9○3元'))

    def test_old_scan(self):
        old = PROJECT/'output/ai-test/optimized'
        if not (old/'deepseek/prediction.json').exists():
            self.skipTest('未提供旧样例')
        for name in ('body.png','body-ocr.json'):
            shutil.copyfile(old/name, self.root/name)
        path = recognize.run(self.root, '', cached=old/'deepseek/prediction.json')
        self.connection.request.assert_not_called()
        questions = json.loads((path.parent/'review.json').read_text())['questions']
        self.assertEqual(len(questions), 12)
        self.assertEqual([q['id'] for q in questions if q['status']!='none'],
                         ['3','4','7-3','7-6'])
        self.assertTrue(any(change['applied'] for q in questions for change in q['operatorChecks']))
        self.assertTrue(all(set(recognize.STUDY) <= set(q) for q in questions))


if __name__ == '__main__':
    unittest.main()
