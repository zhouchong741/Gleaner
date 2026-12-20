"""Recover print layout from registered, local paper images without changing the archive."""
from __future__ import annotations

import base64
from difflib import SequenceMatcher
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
import math
import re
from statistics import median
from threading import Lock

from PIL import Image

from print_fonts import choose_fonts
from print_geometry import detect

_LOCK = Lock()
_HAN = re.compile('[一-龥]')
_DIGIT = re.compile('[0-9]')
_PUNCT = '，。；、：,.!！;:'
_BRACKETS = '（）()[]【】'


def _rect(q, scale=1):
    return tuple(float(q[k])*scale for k in ('x','y','w','h'))


def _region(q, box, width, height):
    # Recognition and the saved selection use different coordinate systems.
    # Prefer the confirmed bounds only when the same question still overlaps.
    x,y,w,h = _rect(q)
    if box:
        a,b,c,d = _rect(box,width/900)
        overlap = max(0,min(a+c,x+w)-max(a,x))*max(0,min(b+d,y+h)-max(b,y))
        if overlap >= .42*w*h and overlap >= .40*c*d:
            x,y,w,h = a,b,c,d
    return (max(0,round(x)),max(0,round(y)),min(width,round(x+w)),min(height,round(y+h)))


def _match_cost(ch, glyph, em):
    w,h = glyph[2]/em,glyph[3]/em
    if ch in _PUNCT:
        return abs(h-.24)+abs(w-.2)
    if ch in _BRACKETS or ch in '1Iil':
        return abs(w-.24)+abs(h-.78)
    if ch.isascii():
        return abs(w-.45)+abs(h-.71)
    if ch in '一二三小十人大丿':
        return abs(w-.8)+max(0,h-1)
    return abs(w-.86)+abs(h-.86)


def _align(text, glyphs, em, prefix):
    """Sequence alignment allows a printed number, split strokes and OCR errors.

    Every original character is retained. Missing boxes trigger line reflow
    instead of substituting pixels from the scanned answer sheet.
    """
    n,m = len(text),len(glyphs)
    if not n or not m or max(n,m)>480 or abs(n-m)>max(6,n*.38):
        return {}
    costs = [j*.16 if j<=prefix else prefix*.16+(j-prefix)*.89 for j in range(m+1)]
    back = []
    for i,ch in enumerate(text):
        row = [(i+1)*.9]
        path = bytearray(m)
        for j,g in enumerate(glyphs):
            a = costs[j]+_match_cost(ch,g,em)
            b,c = costs[j+1]+.9,row[j]+.89
            best = min(a,b,c)
            row.append(best)
            path[j] = 0 if best==a else 1 if best==b else 2
        costs = row
        back.append(path)
    pairs = {}
    i,j = n,m
    while i and j:
        step = back[i-1][j-1]
        if step==0:
            pairs[i-1]=j-1
        if step!=2:i-=1
        if step!=1:j-=1
    return pairs


def _positions(q, rows, base, samples, crop):
    """Map line breaks and ink centres to the already recognized characters."""
    text = ''.join(''.join(q['lines']).split())
    if not rows or not text:
        return []
    glyphs = [g for row in rows for g in row['glyphs']]
    sizes = [h for x,y,w,h in glyphs if .56*base<h<1.4*base and .54*base<w<1.45*base]
    em = median(sizes)/.88 if sizes else base
    prefix = min(6,len(str(q['id']))+1) if not q.get('numberPending') else 0
    pairs = _align(text,glyphs,em,prefix)
    if len(pairs)<.74*len(text):
        return []
    result = []
    start=offset=0
    for row in rows:
        end=offset+len(row['glyphs'])
        visible=[i for i,j in pairs.items() if offset<=j<end]
        offset=end
        if not visible:continue
        stop=max(visible)+1
        x,y,w,h = row['rect']
        if h>em*1.9 or h<em*.37: return []
        points=[]
        for i in range(start,stop):
            if i not in pairs:
                points.append(None)
                continue
            g=glyphs[pairs[i]]
            gx,gy,gw,gh=g
            char=text[i]
            if ((_HAN.fullmatch(char) and .50*em<=gw<=1.23*em and .55*em<=gh<=1.18*em) or
                (_DIGIT.fullmatch(char) and .15*em<=gw<=.64*em and .50*em<=gh<=1.1*em)):
                samples.append((char,crop.crop((gx,gy,gx+gw,gy+gh))))
            points.append(round(gx+gw/2,2))
        first=glyphs[pairs[min(visible)]]
        result.append(dict(count=len(points),x=round(max(0,first[0]-.06*em)),y=y,w=x+w-first[0],h=h,
                           centers=points,size=round(em,2)))
        start=stop
    if result and start<len(text):
        result[-1]['count']+=len(text)-start
        result[-1]['centers'] += [None]*(len(text)-start)
    return result


def _figure(source,rect):
    x,y,w,h=rect
    image=source.crop((x,y,x+w,y+h))
    image.thumbnail((1500,1500),Image.Resampling.LANCZOS)
    raw=BytesIO()
    image.save(raw,format='PNG')
    return dict(x=x,y=y,w=w,h=h,png=base64.b64encode(raw.getvalue()).decode('ascii'))


def _captions(lines, figures, origin, ocr):
    """Only omit an unchanged caption if the same words are in a retained picture."""
    if not figures or len(lines)<2:
        return []
    def words(s):
        return re.sub(r'[^0-9a-zA-Z一-龥]', '', s)
    labels=[]
    for r in ocr:
        x=r['x']+r['w']/2-origin[0]
        y=r['y']+r['h']/2-origin[1]
        if any(f['x']<=x<=f['x']+f['w'] and f['y']<=y<=f['y']+f['h'] for f in figures):
            labels.append((x,y,words(r['text'])))
    captions=[]
    for i,line in enumerate(lines[1:],1):
        text=words(line)
        if len(text)<3 or len(text)>80:continue
        for x,y,s in labels:
            # A speech bubble may span several OCR rows. Stay in its column
            # and require that every numeral agrees, in order.
            column=[(b,t) for a,b,t in labels if b>=y and abs(a-x)<max(110,len(s)*24)]
            candidate=''.join(t for _,t in sorted(column))[:len(text)]
            if text==candidate or (len(text)>=8 and
               re.findall(r'\d+',candidate)==re.findall(r'\d+',text) and
               SequenceMatcher(None,candidate,text).ratio()>=.87):
                captions.append(i)
                break
        else:
            tokens=[words(t) for t in line.split()]
            if len(tokens)>1 and all(t and any(t==s for _,_,s in labels) for t in tokens):
                captions.append(i)
    return captions


def _question(q, source, box, base, clean, samples, ocr=()):
    if q.get('tables') or q.get('kind')=='comparison':
        return None  # Existing vector objects and tables retain their cell boundaries.
    region=_region(q,box,*source.size)
    if region[2]-region[0]<10 or region[3]-region[1]<10:
        return None
    image=source.crop(region)
    gray=image.convert('L')
    observed=detect(gray,base,q['lines'],clean=clean)
    rows=_positions(q,observed['rows'],base,samples,gray)
    # Captions, speech balloons or a section heading can masquerade as lines.
    # If alignment is ambiguous, let the renderer keep the recognized wording
    # and reflow it separately from the retained illustrations.
    if any(None in r['centers'] for r in rows):
        rows=[]
    figures=[]
    if clean:
        for rect in observed['figures']:
            x,y,w,h=rect
            if 0<=x<x+w<=image.width and 0<=y<y+h<=image.height:
                figures.append(_figure(image,rect))
    lines=[''.join(line.split()).replace('－','−') for line in q['lines'] if line.strip()]
    captions={i:lines[i] for i in _captions([s for s in q['lines'] if s.strip()],figures,region,ocr)}
    return dict(id=q['id'],width=image.width,height=image.height,rows=rows,figures=figures,
                captions=captions,content=''.join(lines),base=round(base,2))


def _shared_figure(q, box, image, base, questions):
    # An enlarged manual selection may cover shared material *and* several
    # other subquestions. Only admit the ink above the first prompt. Never
    # include following exercises just because they fall inside the selection.
    if not box:
        return None
    x,y,w,h=_rect(q)
    a,b,c,d=_rect(box,image.width/900)
    if y-b<1.8*base or b+d<y+h*.6 or min(a+c,x+w)-max(x,a)<.6*w:
        return None
    top=max([b]+[r['y']+r['h'] for r in questions if r['y']<y and
                  r['x']<a+c and r['x']+r['w']>a])
    if y-top<1.8*base:
        return None
    left,right=max(0,round(a)),min(image.width,round(a+c))
    header=image.crop((left,round(top),right,round(y)))
    if not detect(header.convert('L'),base,[],clean=True)['figures']:
        return None
    return _figure(header,(0,0,header.width,header.height))

def _stamp(path):
    if path.is_symlink():
        raise ValueError('试卷文件路径无效')
    st=path.stat()
    return st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


@lru_cache(maxsize=24)
def _valid_master(path, stamp, expected):
    # Old attachments predate alignedSha. For newer ones bind the recovered
    # illustration to the registered master, even after restoring a backup.
    return not expected or sha256(path.read_bytes()).hexdigest()==expected


@lru_cache(maxsize=24)
def _page(root,clean,selections,stamp):
    # Do not write a migration, edited recognition result or cached scan.
    report=_read(root/'deepseek/review.json')
    # Some early imports have the reviewed words and scan but no OCR sidecar.
    # Its boxes are hints for font size and matching captions, never required.
    try:
        rows=_read(root/'body-ocr.json')['rows'] if len(stamp)==3 else []
        rows=[r for r in rows if isinstance(r,dict) and isinstance(r.get('text'),str)
              and all(isinstance(r.get(k),(int,float)) and math.isfinite(r[k]) for k in 'xywh')]
    except (OSError,KeyError,TypeError,ValueError):
        rows=[]
    boxes={i:dict(zip(('x','y','w','h'),rect)) for i,rect in selections}
    samples=[]
    result=[]
    with Image.open(root/('aligned.png' if clean else 'body.png')) as image:
        image.load()
        heights=[r['h'] for r in rows if image.width/70<r['h']<image.width/18]
        base=.81*median(heights or [image.width/30])
        for q in report['questions']:
            try:
                plan=_question(q,image,boxes.get(q['id']),base,clean,samples,rows)
                if plan and clean and not plan['figures']:
                    plan['shared']=_shared_figure(q,boxes.get(q['id']),image,base,report['questions'])
            except (KeyError,IndexError,TypeError,ValueError,ArithmeticError):
                continue
            if plan:
                result.append(plan)
    return dict(fonts=choose_fonts(samples),questions=result,clean=clean)


def layout(root, meta, selected):
    """Return a transient page plan. Key on the actual files, not just a page ID."""
    teacher=meta.get('teacher') or {}
    master=root/'aligned.png'
    clean=bool(teacher and teacher.get('reliable') is not False and master.is_file()
               and _valid_master(master,_stamp(master),teacher.get('alignedSha')))
    files=[root/'deepseek/review.json',root/('aligned.png' if clean else 'body.png')]
    if (root/'body-ocr.json').exists():
        files.append(root/'body-ocr.json')
    selections={}
    for b in selected:
        if b.get('id') and not b.get('poly'):
            key=b['id']
            selections[key]=_rect(b) if key not in selections else None
    shapes=tuple((k,v) for k,v in selections.items() if v and all(map(math.isfinite,v)))
    with _LOCK:
        stamp=tuple(map(_stamp,files))
        result=_page(root,clean,shapes,stamp)
        if stamp!=tuple(map(_stamp,files)):
            raise ValueError('试卷已更改，请重新打开预览。')
    return dict(result,body=meta.get('body'),version=teacher.get('version'))
