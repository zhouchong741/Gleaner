"""Use local red-ink geometry to triage uncertain cloud detections."""
from __future__ import annotations

from statistics import median
import numpy as np

try:
    import ink
except ImportError:
    from ai import ink


def _strokes(mask, hit, em):
    """Count rings supporting a descending slash and all four diagonal rays.

    The existing ink.detect counts generic junctions, including hand-written
    scores. A crossing of a long near-vertical digit and a check is not an X.
    A check crossed out later can have a very short lower-left branch.
    """
    x, y = int(hit['x']), int(hit['y'])
    size = round(em * 1.1) + 5
    top, left = max(0, y-size), max(0, x-size)
    iy, ix = np.nonzero(mask[top:y+size+1, left:x+size+1])
    ix, iy = ix + left - x, iy + top - y
    r = np.hypot(ix, iy)
    # Reject horizontal/vertical ink within about ten degrees of an axis.
    legs = [(ix*dx > .18*r) & (iy*dy > .18*r)
            for dx, dy in ((1,1), (-1,-1), (1,-1), (-1,1))]
    slash = cross = 0
    for ratio in (.32, .48, .64, .80, .96):
        ring = abs(r - em*ratio) <= max(2, .065*em)
        votes = [np.count_nonzero(ring & leg) >= max(2, round(.1*em)) for leg in legs]
        slash += int(all(votes[:2]))
        cross += int(all(votes))
    return slash, cross


def _owner(hit, items, em):
    # Teacher crosses often sit slightly below the answer. Adjust the centre
    # before resolving shared edges, particularly a short line above a table.
    px, py = hit['x'], hit['y'] - .38*em
    def score(q):
        dx = max(q['x']-px, px-q['x']-q['w'], 0)
        dy = max(q['y']-py, py-q['y']-q['h'], 0)
        centre = abs(py-q['y']-q['h']/2) / max(em,q['h'])
        return np.hypot(dx,dy) + min(.24, centre*.23)*em
    owner = min(items, key=score)
    return owner if score(owner) <= .9*em else None


def reclassify(items, hits, page, rows):
    """Reassign crossings to the final boxes and update review status in place.

    'cross' denotes a strong *candidate*. The UI still requires confirmation.
    Preserve original model marks and rejected junctions for later review.
    """
    if not items:
        return
    em = median([r['h'] for r in rows if page.width/70 < r['h'] < page.width/18]
                or [page.width/30]) * .81
    em = min(64., max(18., em))
    mask = ink.red_mask(page if page.mode == 'RGB' else page.convert('RGB'))
    if not hits and mask.any():
        hits.extend(ink.detect(mask))
    for q in items:
        q['localCross'] = 0
    for hit in hits:
        hit.pop('question',None)
        hit.pop('rejected',None)
        slash, cross = _strokes(mask, hit, em)
        hit.update(slashRings=slash, crossRings=cross)
        if slash < 2:
            hit['rejected']='缺少贯穿的左上至右下斜线'
            continue
        q = _owner(hit, items, em)
        if q is None:
            hit['rejected']='交点在题目范围外'
            continue
        hit['question'] = q['id']
        strength = int(hit['support'])
        if cross < 3:
            strength = min(strength, 3)
        q['localCross'] = max(q['localCross'], strength)

    # If the model abstained for most of the page, its "unclear" is not an
    # independent reason to collect every exercise. Retain selective doubts.
    widespread = len(items)>=3 and sum(q['mark']=='unclear' for q in items) >= .6*len(items)
    for q in items:
        mark = q['mark']
        pending = q.get('numberPending') or any(not c['applied'] for c in q.get('operatorChecks',[]))
        if q['localCross']>=4 and mark in ('wrong','unclear') and not pending:
            status = 'cross'
        elif q['localCross'] or mark=='wrong' or (mark=='unclear' and not widespread):
            status = 'uncertain'
        else:
            status = 'none'
        q['status'] = status


def review(page, items, hits):
    """Entry point when there are no OCR rows available for scale estimation."""
    reclassify(items, hits, page, [])
