"""Register question rows to local OCR anchors when a model's page scale drifts."""
from __future__ import annotations

import re
from statistics import median
import unicodedata

import numpy as np

from layout import bands, center, compare_box, printed_questions
from marks import reclassify
from operators import check_operators
from rebuild import retype


def _fold(text):
    text = unicodedata.normalize('NFKC', text)
    return re.sub(r'[^a-z0-9一-龥]', '', text.lower())


def _matches(text, local):
    """Require ink spelling as well as a row number to move a distant prediction."""
    a, b = _fold(text), _fold(local)
    if min(len(a), len(b)) < 3:
        return False
    return any(a[i:i+3] in b for i in range(len(a)-2))


def _child(row):
    m = re.match(r'^\s*[(（]\s*(\d{1,3})\s*[)）]',row['text'])
    return m.group(1) if m else None


def _snap_text(q, anchors, rows, spans, mask, em):
    height, width = mask.shape
    indices = re.split('[-.]', q['id'])
    if len(indices) > 2:
        return None
    candidates = [r for n,r in anchors if n == indices[0] and abs(r['x'] - q['x']) < 4*em]
    if len(candidates) != 1:
        return None
    start = candidates[0]
    col = [r for _,r in anchors if abs(r['x']-start['x']) < 2*em]
    if len(col) < 2:
        return None
    x = median(r['x'] for r in col)
    # Do not combine print bands from different columns.
    if any(abs(r['x']-x) > 4*em and abs(center(r)-center(start)) < 2*em
           for _,r in anchors):
        return None
    stop = min((center(r) for r in col if center(r) > center(start)+em), default=height)
    if len(indices) == 2:
        children = [r for r in rows if _child(r) and
                    center(start)+em < center(r) < stop and abs(r['x']-x) < 3*em]
        candidates = [r for r in children if _child(r) == indices[1]]
        if len(candidates) != 1:
            return None
        start = candidates[0]
        stop = min([stop] + [center(r) for r in children if center(r) > center(start)+em])
        x = start['x']
    text = ''.join(q['lines'])
    if (abs(start['y']-q['y']) > max(height*.22, 3*em)
            or not _matches(text, start['text'])):
        return None

    # Bracket by actual lines of print instead of trusting model line breaks.
    first = next((i for i,(t,b) in enumerate(spans)
                  if t-.3*em <= center(start) <= b+.3*em), None)
    if first is None:
        return None
    last = first
    while last+1 < len(spans):
        top, bottom = spans[last+1]
        if (top+bottom)/2 >= stop-.68*em or top-spans[last][1] > 2*em:
            break
        if stop == height and last-first+1 >= len(q['lines']):
            break
        last += 1
    if last-first+1 < len(q['lines']) or (last == first and q['kind']=='table'):
        return None
    if last-first+1 > len(q['lines'])+1 and q['kind']!='table':
        return None
    left = max(0, round(x-.46*em))
    limit = min(width,round(q['x']+q['w']+2.4*em))
    right = left
    for t,b in spans[first:last+1]:
        runs = bands(mask[t:b,left:limit].sum(axis=0)>max(2,.06*em), .85*em, .12*em)
        if runs:
            right = max(right,left+runs[-1][1])
    if right-left < max(2*em,q['w']*.32):
        return None
    t, b = spans[first][0], spans[last][1]
    if first:
        upper = max(t-.56*em, (spans[first-1][1]+t)//2+1)
    else:
        upper = t-.56*em
    lower = b+.61*em
    if last+1 < len(spans):
        lower = min(lower, (b+spans[last+1][0])//2)
    return left, upper, right+.78*em, lower


def _reflow(q, rows, em):
    """Restore a merged final line only if the OCR suffix matches the source."""
    if len(q['lines']) != 1 or q['kind'] != 'text' or q['h'] < 3*em:
        return
    suffixes = [r for r in rows if q['y']+q['h']*.55 < center(r) < q['y']+q['h']
                and 0 < r['x']-q['x'] < 3*em]
    if len(suffixes) != 1:
        return

    def normalize(text):
        text = unicodedata.normalize('NFKC', text)
        return re.sub(r'\([ /]*\)', '()', re.sub(r'\s+', '', text))
    tail = normalize(suffixes[0]['text'])
    line = q['lines'][0]
    if len(tail) < 4 or not normalize(line).endswith(tail):
        return
    for split in range(len(line)-1, 0, -1):
        if normalize(line[split:]) == tail:
            q['lines'] = [line[:split],line[split:]]
            return


def adjust(items, hits, page, rows, source=None):
    """Update rectangles, recheck operators, rebuild SVGs and rematch red ink."""
    if not rows or not items:
        return reclassify(items,hits,page,rows)
    width, height = page.size
    em = .81*median([r['h'] for r in rows if width/70 < r['h'] < width/18] or [width/30])
    mask = np.asarray(page.convert('RGB')).max(axis=2) < 143
    spans = bands(mask.sum(axis=1)>max(.30*em, width*.008), em*.21, em*.38)
    anchors = printed_questions(rows)
    for q in items:
        if q['kind'] == 'comparison':
            # Re-read both operands. A telltale neighbour overlap may have pinched
            # this region before the neighbour's registration was repaired.
            box = compare_box(q,rows,mask,em)
            method = 'paired-ocr'
        else:
            box = _snap_text(q,anchors,rows,spans,mask,em)
            method = 'anchored-subrow' if re.search('[-.]',q['id']) else 'anchored-print'
        if not box:
            continue
        x,y,end,stop = map(round,box)
        x,y,end,stop = max(0,x),max(0,y),min(width,end),min(height,stop)
        if end-x < em or stop-y < .6*em:
            continue
        q.update(x=x, y=y, w=end-x, h=stop-y, alignment=method)
        q['ocrBlocks'] = sum(x <= r['x']+r['w']/2 <= end and y <= center(r) <= stop for r in rows)

    # Split the gutters between comparison rows without including adjacent print.
    for a in items:
        if a['kind'] != 'comparison':
            continue
        for b in items:
            if b['kind'] != 'comparison' or b['y'] <= a['y']:
                continue
            overlap = min(a['x']+a['w'],b['x']+b['w']) - max(a['x'],b['x'])
            intrusion = a['y']+a['h']-b['y']
            if overlap > em and 0 <= intrusion < min(a['h'],b['h'])*.5:
                shift = int(intrusion/2)+1
                a['h'] -= shift
                b['y'] += intrusion-shift+1
                b['h'] -= intrusion-shift+1

    for q in items:
        if source is not None:
            q['lines'] = list(source[q['id']]['lines'])
            _reflow(q,rows,em)
            q['operatorChecks'] = check_operators(q,rows,page)
        q['svg'] = retype(q,em)
    reclassify(items,hits,page,rows)
