"""Correct approximate vision-model regions using the page's own OCR and ink.

No model selection, answer labels or previous crops are used for alignment.
"""
import re
import unicodedata
from statistics import median
import numpy as np


def bands(active, gap, minimum):
    pixels = np.flatnonzero(active)
    if not len(pixels):
        return []
    groups = np.split(pixels, np.where(np.diff(pixels) > gap)[0] + 1)
    return [(int(g[0]), int(g[-1]+1)) for g in groups if len(g) >= minimum]


def center(row):
    return row['y'] + row['h']/2


def operands(text):
    # Let the independent operator check resolve sign disagreements.
    return re.findall(r'\d+', unicodedata.normalize('NFKC', text))


def match_pair(q, rows, em):
    """Associate OCR tokens with BOTH expressions, even outside the old box."""
    halves = re.split('[○〇◯]', ''.join(q['lines']))
    if len(halves) != 2 or not all(operands(t) for t in halves):
        return None
    a,b = map(operands, halves)
    near = [r for r in rows if abs(center(r)-center(q)) < max(1.6*em, .8*q['h'])]
    choices=[]
    for left in near:
        if operands(left['text'])!=a:
            continue
        for right in near:
            if operands(right['text'])!=b or abs(center(right)-center(left))>.65*em:
                continue
            gap = right['x']-left['x']-left['w']
            if not .25*em<gap<5*em:
                continue
            x1,x2 = left['x'],right['x']+right['w']
            dx=abs((x1+x2)/2-(q['x']+q['w']/2))
            if dx>max(.8*q['w'],3*em):
                continue
            diff=abs(center(q)-(center(left)+center(right))/2)
            choices.append((dx+2*diff, left,right))
    if not choices:
        return None
    choices.sort(key=lambda c:c[0])
    if len(choices)>1 and choices[1][0]-choices[0][0]<.4*em:
        return None
    return choices[0][1:]


def compare_box(q, rows, mask, em):
    match=match_pair(q,rows,em)
    if not match:
        return None
    left,right=match
    x=left['x']
    end=right['x']+right['w']
    mid=(center(left)+center(right))/2
    # Follow the outline of the answer circle, usually taller than printed digits.
    a=max(0,int(mid-1.5*em))
    b=int(mid+1.5*em)
    strip=mask[a:b,max(0,x):end]
    spans=bands(strip.sum(axis=1)>max(3,em*.10), em*.18, em*.4)
    start=min(left['y'],right['y'])
    stop=max(left['y']+left['h'],right['y']+right['h'])
    for t,u in spans:
        if t+a<=mid<=u+a:
            start=min(start,t+a)
            stop=max(stop,u+a)
    return x-.48*em, start-.52*em, end+.52*em, stop+.62*em


def printed_questions(rows):
    # Marginal binding marks occasionally share an OCR block with the question.
    found=[]
    for r in rows:
        m=re.match(r'^\s*[①-⑳◎●•]?\s*([0-9]{1,3})[.．、]', r['text'])
        if m:
            found.append((m.group(1),r))
    return found


def numbered_box(q, anchors, lines, mask, em):
    options=[r for n,r in anchors if n==q['id'] and
             abs(r['y']-q['y'])<2.5*em and abs(r['x']-q['x'])<4*em]
    if len(options)!=1:
        return None
    row=options[0]
    column=[r for _,r in anchors if abs(r['x']-row['x'])<2*em]
    if len(column)<2:
        return None
    x0=median(r['x'] for r in column)
    next_y=min([center(r) for r in column if center(r)>center(row)+em]+[mask.shape[0]+em])
    stop=min(next_y-.72*em, q['y']+q['h']+em)
    chosen=[(y,z) for y,z in lines if center(row)-.7*em<=(y+z)/2<stop]
    if not chosen or abs(chosen[0][0]-row['y'])>em:
        return None
    # The number of model lines suppresses stray pencil calculations and
    # headings. Table borders span a single dense band and must be kept.
    if q['kind']=='text':
        if len(chosen)<len(q['lines']):
            return None
        chosen=chosen[:len(q['lines'])]
    left=max(0,round(x0-.35*em))
    right=min(mask.shape[1],round(q['x']+q['w']+em))
    ends=[]
    for y,z in chosen:
        runs=bands(mask[y:z,left:right].sum(axis=0)>max(2,.06*em), .85*em, .12*em)
        if runs:
            ends.append(left+runs[-1][1])
    if not ends:
        return None
    end=max(ends)
    top=chosen[0][0]
    bottom=chosen[-1][1]
    if q['kind']=='table':
        if bottom<q['y']+q['h']-em:
            return None
    if end-x0<.40*q['w'] or bottom-top<.32*q['h']:
        return None
    return x0-.42*em,top-.56*em,end+.78*em,bottom+.61*em


def refine(regions,rows,page,em):
    if not rows:
        return
    W,H=page.size
    # Dark in all channels: suppress red pen, paper texture and light pencil.
    mask=np.asarray(page.convert('RGB')).max(axis=2)<143
    lines=bands(mask.sum(axis=1)>max(em*.30, W*.008),em*.21,em*.38)
    anchors=printed_questions(rows)
    for q in regions:
        if q['kind']=='comparison':
            box=compare_box(q,rows,mask,em)
            method='paired-ocr'
        else:
            box=numbered_box(q,anchors,lines,mask,em)
            method='numbered-lines'
        q['alignment']='model-ocr'
        if box is None:
            continue
        x,y,r,b=map(round,box)
        x=max(0,x); y=max(0,y); r=min(W,r); b=min(H,b)
        if r-x<em or b-y<.6*em:
            continue
        q.update(x=x,y=y,w=r-x,h=b-y,alignment=method)
