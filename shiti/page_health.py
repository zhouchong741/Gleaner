"""Data-only validation. Also usable by the backup process without opening a library."""
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from html import unescape
from xml.etree import ElementTree as ET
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
    blank=drawing[drawing.index('<g id="blankSheet"'):]
    # Use the same direct SVG children as aiPrintItem. File timestamps and
    # the title live outside the printable question and cannot invalidate it.
    shapes=ET.fromstring(blank).findall('svg')
    for index,item in enumerate(questions):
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
        content=[item['instruction'],item['doubt'],q['lines'],q.get('tables',[])]
        stamp=hashlib.sha256(json.dumps(content,sort_keys=True).encode())
        if index<len(shapes):
            stamp.update(ET.tostring(shapes[index]))
        item['reviewDigest']=stamp.hexdigest()
    return dict(meta, height=height, questions=questions, blank=blank,
                blankDigest=hashlib.sha256(blank.encode()).hexdigest(),
                hasMatchFailure=(source.parent/'match-failure.json').is_file())


def valid_selections(entry, height=None, ids=None):
    if not isinstance(entry,dict):
        return False
    reviews=entry.get('printReviews',{})
    if not isinstance(reviews,dict) or any(
            not isinstance(sid,str) or not re.fullmatch('[0-9a-f]{32}',sid) or not isinstance(choices,dict)
            or any(mode not in ('ai','original') or not isinstance(stamp,str)
                   for mode,stamp in choices.items()) for sid,choices in reviews.items()):
        return False
    if entry.get('preparing'):
        return 'boxes' not in entry and entry.get('draft') is None
    def number(v):
        return type(v) is int and abs(v)<2**53 or type(v) is float and math.isfinite(v)
    for boxes in (entry.get('boxes'),entry.get('draft') if entry.get('draft') is not None else []):
        if not isinstance(boxes,list) or len(boxes)>5000:
            return False
        keys, identities = set(), set()
        for b in boxes:
            if (not isinstance(b,dict) or type(b.get('key')) is not int or
                    not 0<b['key']<2**53 or b['key'] in keys or
                    b.get('id') is not None and not isinstance(b['id'],str)):
                return False
            keys.add(b['key'])
            if (ids is not None and b.get('id') is not None and b['id'] not in ids or
                    'ok' in b and type(b['ok']) is not bool or
                    'kind' in b and b['kind'] not in ('manual','ai','uncertain')):
                return False
            if 'studyId' in b:
                sid = b['studyId']
                if not isinstance(sid,str) or not re.fullmatch('[0-9a-f]{32}',sid) or sid in identities:
                    return False
                identities.add(sid)
            # Same units and rounding tolerance as editor_live.safeDraft. A
            # legacy selection may lack studyId, but it still needs its crop.
            if (not all(number(b.get(k)) for k in ('x','y','w','h')) or
                    min(b['w'],b['h'])<=0 or min(b['x'],b['y'])<-.1 or
                    b['x']+b['w']>900.1 or height is not None and b['y']+b['h']>height+.1):
                return False
            poly = b.get('poly')
            if poly is not None and (not isinstance(poly,list) or len(poly)<3 or
                    any(not isinstance(p,list) or len(p)!=2 or
                        not all(number(v) and -.001<=v<=1.001 for v in p) for p in poly) or
                    len({tuple(p) for p in poly})<3):
                return False
    return True


def invalid_records(data):
    """Preserve legacy/unlinked notes. Study notes can outlive removed boxes."""
    from datetime import date
    for field,sep in (('notes','/'),('corrections',':')):
        for key,v in data.get(field,{}).items():
            page,_,suffix = key.partition(sep)
            bad = not isinstance(v,dict)
            if not bad and field=='notes':
                bad = (any(type(v[k]) is not bool for k in ('learned','star','reviewLegacy') if k in v)
                       or not isinstance(v.get('note',''),str)
                       or type(v.get('count',0)) is not int or v.get('count',0)<0
                       or suffix.startswith('@study/') and
                       (not re.fullmatch('@study/[a-f0-9]{32}',suffix) or page not in data.get('pages',{})))
                if 'date' in v and v['date']!='':
                    try:
                        date.fromisoformat(v['date'])
                    except (ValueError,TypeError):
                        bad=True
            elif not bad:
                bad = (not suffix or page not in data.get('pages',{}) or
                       not isinstance(v.get('lines',[]),list) or
                       any(not isinstance(s,str) for s in v.get('lines',[])) or
                       any(not isinstance(v.get(k,''),str) for k in ('answer','explain')))
            if bad:
                yield field,key


def valid_page_record(entry, height, ids, corrections):
    ids=set(ids)
    return (entry is None or valid_selections(entry,height,ids)) and ids.issuperset(corrections)


class OriginalError(RuntimeError):
    def __init__(self,page):
        title=str(page['title'])[:60]
        super().__init__(f'无法校验《{title}》第 {page["part"]} 页的原卷。请在「试卷管理 → 更多操作 → 管理原卷」重新关联原卷。')


def _render_pdf(path,numbers):
    # Keep PDFium away from the GUI, service locks and backup credentials.
    with path.open('rb') as stream,tempfile.TemporaryDirectory() as tmp:
        if not stream.read(1024).lstrip().startswith(b'%PDF-'):
            raise ValueError
        stream.seek(0)
        result=subprocess.run([sys.executable,'-I','-B',str(Path(__file__).resolve()),
                               '--check-pdf',json.dumps(sorted(numbers))],
                              stdin=stream,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              env={'PATH':'/usr/bin:/bin','TMPDIR':tmp,'LANG':'en_US.UTF-8'},
                              timeout=45,check=True)
    return int(result.stdout)


def check_originals(documents):
    # A multi-page upload can have many links and a snapshot can break those
    # links. Group by bytes, not path or inode. Check every mapping separately.
    for entries in documents.values():
        path,page=entries[0]
        try:
            numbers={p['teacher'].get('number',1) for _,p in entries}
            total=_render_pdf(path,numbers)
            for _,page in entries:
                teacher=page['teacher']
                if teacher.get('count',total)!=total or teacher.get('number',1)>total:
                    raise ValueError
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            raise OriginalError(page) from exc


def verify_page(root, previous, documents=None):
    """Check the private snapshot, never import engine or open the user's live home."""
    from PIL import Image

    page = metadata(root)
    stage = page['stage']
    hashes = {}
    for file in sorted(root.rglob('*')):
        if file.is_file():
            with file.open('rb') as stream:
                hashes[file.relative_to(root).as_posix()] = hashlib.file_digest(stream,'sha256').hexdigest()
    # Replacing a scan creates a new page. Re-cropping and linking a PDF
    # must never replace the original or silently discard the raw acquisition.
    originals = {k:v for k,v in hashes.items() if k=='original.png' or
                 k.startswith('originals/') and not k.endswith('/.DS_Store')}
    # Before acquisition finishes, only raw bytes are immutable. A recovery
    # may legitimately finish a partial original.png or select a new group.
    raw={k:v for k,v in originals.items() if k!='original.png'} or originals
    if previous and previous.get('unfinished'):
        if previous['originals']!=raw:
            raise ValueError('未完成扫描的原件缺失或变化。')
        previous=None
    if stage=='new':
        if previous:
            raise ValueError('已保存的扫描页状态异常。')
        return dict(unfinished=True,originals=raw) if raw else None
    if 'original.png' not in originals or previous and previous['originals']!=originals:
        raise ValueError('扫描原件缺失或变化。')
    if previous and (previous.get('group',page['group'])!=page['group'] or
                     previous.get('part',page['part'])!=page['part'] or
                     'questions' in previous and stage!='ready'):
        raise ValueError('试卷页序或识别状态异常。')
    digest = hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    checked = dict(version=3, digest=digest, originals=originals, group=page['group'],part=page['part'])
    if (previous and all(previous.get(k)==v for k,v in checked.items()) and
            (stage!='ready' or ('height' in previous and 'questions' in previous))):
        return previous

    def image(name):
        with Image.open(root/name) as im:
            im.load()
            return im.size

    image('original.png')
    image('original.jpg')
    shape = None
    if stage != 'local':
        body = hashes['body.png']
        ocr = json.loads((root/'body-ocr.json').read_bytes())
        if body != page['body'] or ocr['sha256'] != body or not isinstance(ocr['rows'],list):
            raise ValueError('试卷正文与文字记录不一致。')
        shape = image('body.png')
        image('preview.jpg')
    teacher = page.get('teacher')
    if teacher is not None:
        path=root/'teacher.pdf'
        sha=hashes.get('teacher.pdf')
        number,count=teacher.get('number',1),teacher.get('count',1)
        if (not sha or not 0<path.stat().st_size<=100*1024**2 or not teacher
                or type(number) is not int or number<1 or type(count) is not int or count<1
                or teacher.get('half','full') not in ('full','left','right')
                or type(teacher.get('rotation',0)) is not int or teacher.get('rotation',0) not in (0,90,180,270)
                or teacher.get('pdfSha',sha)!=sha
                or previous and previous.get('pdfSha') and previous.get('teacherVersion')==teacher.get('version')
                and previous['pdfSha']!=sha):
            raise OriginalError(page)
        checked.update(pdfSha=sha,teacherVersion=teacher.get('version'))
        if documents is None:
            check_originals({sha:[(path,page)]})
        else:
            documents.setdefault(sha,[]).append((path,page))
        image('pdf.png')
        pending=teacher.get('pendingAlignment') is True and stage in ('local','prepared')
        if (image('aligned.png')!=shape and not pending or
                teacher.get('alignedSha',hashes['aligned.png'])!=hashes['aligned.png']):
            raise ValueError('原卷对齐记录不一致。')
    if stage == 'ready':
        summary=ready_summary(page,root)
        checked.update(height=summary['height'],questions=[q['id'] for q in summary['questions']])
        prediction = root/'deepseek/prediction.json'
        if prediction.exists():
            result = json.loads(prediction.read_bytes())
            if result['run']['sha256']!=body or not isinstance(result['questions'],list):
                raise ValueError('本机识别结果不一致。')
    return checked


if __name__=='__main__' and sys.argv[1:2]==['--check-pdf']:
    import pypdfium2 as pdf
    with pdf.PdfDocument(sys.stdin.buffer) as document:
        for number in json.loads(sys.argv[2]):
            if not 1<=number<=len(document):
                continue  # Caller checks each mapping against the actual count.
            page=document[number-1]
            try:
                w,h=page.get_size()
                if not (1<w<30000 and 1<h<30000 and .08<w/h<12):
                    sys.exit(1)
                bitmap=page.render(scale=480/max(w,h),draw_annots=False,may_draw_forms=False,
                                   limit_image_cache=True)
                bitmap.close()
            finally:
                page.close()
        print(len(document))
