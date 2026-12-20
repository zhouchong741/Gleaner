"""Data-only validation. Also usable by the backup process without opening a library."""
import json
import math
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


def compact_document(path):
    """Read the HTML header and tail without decoding the embedded multi-MB JPEG.
    Use the exact generator boundaries. Unknown/old templates take the full path.
    Only the sanitized blank layer is exposed, never this synthetic document.
    """
    start = b'href="data:image/jpeg;base64,'
    end = b'"/></g><g id="blankSheet"'
    with path.open('rb') as stream:
        head = stream.read(32768)
        offset = head.find(b'<defs id="art"><g id="markedSheet"><image ')
        first = head.find(start,offset) if offset>=0 else -1
        if first>=0:
            size = stream.seek(0,2)
            window = 65536
            while window<size:
                stream.seek(-window,2)
                tail = stream.read()
                last = tail.find(end)
                if last>=0 and size-window+last>first+len(start):
                    return (head[:first+len(start)]+tail[last:]).decode('utf-8')
                window *= 2
        stream.seek(0)
        return stream.read().decode('utf-8')


def ready_summary(meta, root, *, compact=False):
    import editor_live
    source = root/'deepseek/AI实卷校对.html'
    doc = compact_document(source) if compact else source.read_text(encoding='utf-8')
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
        for field in ('topic','answer','explain','mark','doubt'):
            value = q.get(field)
            if value is not None and not isinstance(value,str):
                raise ValueError('题目文字记录异常。')
            item[field] = value or ''
        if not isinstance(q['lines'],list):
            raise ValueError('题面文字记录异常。')
        item['keywords'] = ' '.join(q['lines'])+' '+json.dumps(q.get('tables',[]),ensure_ascii=False)
    return dict(meta, height=height, questions=questions, blank=drawing[drawing.index('<g id="blankSheet"'):],
                hasMatchFailure=(source.parent/'match-failure.json').is_file())


def valid_selections(entry):
    if not isinstance(entry,dict):
        return False
    if entry.get('preparing') and 'boxes' not in entry and entry.get('draft') is None:
        return True
    def number(v):
        return type(v) in (int,float) and math.isfinite(v)
    for boxes in (entry.get('boxes'),entry.get('draft') if entry.get('draft') is not None else []):
        if not isinstance(boxes,list):
            return False
        keys, identities = set(), set()
        for b in boxes:
            if (not isinstance(b,dict) or type(b.get('key')) is not int or
                    not 0<b['key']<2**53 or b['key'] in keys or
                    b.get('id') is not None and not isinstance(b['id'],str)):
                return False
            keys.add(b['key'])
            if 'studyId' in b:
                sid = b['studyId']
                if not isinstance(sid,str) or not re.fullmatch('[0-9a-f]{32}',sid) or sid in identities:
                    return False
                identities.add(sid)
            if any(k in b for k in ('x','y','w','h')):
                if not all(number(b.get(k)) for k in ('x','y','w','h')) or min(b['w'],b['h'])<=0:
                    return False
            poly = b.get('poly')
            if poly is not None and (not isinstance(poly,list) or len(poly)<3 or
                    any(not isinstance(p,list) or len(p)!=2 or not all(map(number,p)) for p in poly)):
                return False
    return True


def verify_page(root, previous):
    """Check the private snapshot, never import engine or open the user's live home."""
    import hashlib
    from PIL import Image

    page = metadata(root)
    stage = page['stage']
    if stage == 'new':
        return None
    hashes = {}
    for file in sorted(root.rglob('*')):
        if file.is_file():
            with file.open('rb') as stream:
                hashes[file.relative_to(root).as_posix()] = hashlib.file_digest(stream,'sha256').hexdigest()
    # Replacing a scan creates a new page. Re-cropping and linking a PDF
    # must never replace the original or silently discard the raw acquisition.
    originals = {k:v for k,v in hashes.items() if k=='original.png' or
                 k.startswith('originals/') and not k.endswith('/.DS_Store')}
    if 'original.png' not in originals or previous and previous['originals']!=originals:
        raise ValueError('扫描原件缺失或变化。')
    digest = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    checked = dict(version=1, digest=digest, originals=originals)
    if checked == previous:
        return checked

    def image(name):
        with Image.open(root/name) as im:
            im.load()
            return im.size

    image('original.png')
    image('original.jpg')
    if stage == 'local':
        return checked
    body = hashes['body.png']
    ocr = json.loads((root/'body-ocr.json').read_bytes())
    if body != page['body'] or ocr['sha256'] != body or not isinstance(ocr['rows'],list):
        raise ValueError('试卷正文与文字记录不一致。')
    shape = image('body.png')
    image('preview.jpg')
    teacher = page.get('teacher')
    if teacher:
        with (root/'teacher.pdf').open('rb') as pdf:
            if not pdf.read(1024).lstrip().startswith(b'%PDF-'):
                raise ValueError('原卷 PDF 无效。')
        image('pdf.png')
        if (image('aligned.png')!=shape or
                teacher.get('alignedSha',hashes['aligned.png'])!=hashes['aligned.png']):
            raise ValueError('原卷对齐记录不一致。')
    if stage == 'ready':
        ready_summary(page,root)
        prediction = root/'deepseek/prediction.json'
        if prediction.exists():
            result = json.loads(prediction.read_bytes())
            if result['run']['sha256']!=body or not isinstance(result['questions'],list):
                raise ValueError('本机识别结果不一致。')
    return checked
