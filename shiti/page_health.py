"""Data-only validation. Also usable by the backup process without opening a library."""
import json
import re
from html import unescape
from xml.etree.ElementTree import ParseError

BROKEN = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError,
          OverflowError, RecursionError, ParseError)
RESULTS = ('review.json', 'AI实卷校对.html')


def metadata(root):
    page = json.loads((root/'page.json').read_bytes())
    if (page['id'] != root.name or page['stage'] not in ('new','local','prepared','ready')
            or not re.fullmatch('[0-9a-f]{20}', page['group'])
            or type(page['part']) is not int or page['part'] < 1
            or not all(isinstance(page[k],str) for k in ('created','date','title','subject'))
            or page.get('teacher') is not None and not isinstance(page['teacher'],dict)):
        raise ValueError('试卷页信息有误。')
    return page


def ready_summary(meta, root):
    import editor_live
    source = root/'deepseek/AI实卷校对.html'
    doc = source.read_text(encoding='utf-8')
    drawing, height = editor_live._drawing(doc, None)
    questions = editor_live._questions(doc, height)
    report = json.loads((source.parent/'review.json').read_bytes())
    editor_live.section_titles(questions, source, report)
    rows = {q['id']:q for q in report['questions']}
    if (not questions or len(rows) != len(report['questions']) or len(rows) != len(questions)
            or report.get('run',{}).get('sha256',meta.get('body')) != meta.get('body')):
        raise ValueError('校对内容与本页不一致。')
    for item in questions:
        q = rows[item['id']]
        item['instruction'] = unescape(item['instruction'])
        item.update({k:q.get(k,'') for k in ['topic','answer','explain','mark','doubt']})
        item['keywords'] = ' '.join(q['lines'])+' '+json.dumps(q.get('tables',[]),ensure_ascii=False)
    return dict(meta, height=height, questions=questions, blank=drawing[drawing.index('<g id="blankSheet"'):],
                hasMatchFailure=(source.parent/'match-failure.json').is_file())


def valid_selections(entry):
    for boxes in (entry.get('boxes'),entry.get('draft') if entry.get('draft') is not None else []):
        if not isinstance(boxes,list) or any(not isinstance(b,dict) or type(b.get('key')) is not int for b in boxes):
            return False
        if len({b['key'] for b in boxes})!=len(boxes):
            return False
    return True
