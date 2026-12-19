"""Cross-check printed arithmetic signs using OCR and the local scan.

Only signs between a unique, matching pair of operands can be rewritten.
Never infer a sign from a child's answer, or from the expected calculation.
"""
from collections import defaultdict
import re

import numpy as np


# Translate one code point to one code point to preserve source offsets.
_FOLD = str.maketrans(
    '０１２３４５６７８９＋－−—–＊／',
    '0123456789+----*/',
)
_PAIR = re.compile(r'(?<![0-9])(?=([0-9]+)\s*([+\-×÷*/])\s*([0-9]+))')


def _pairs(text):
    for m in _PAIR.finditer(text.translate(_FOLD)):
        yield (m[1], m[3]), m.start(2), m[2].translate(str.maketrans('*/', '×÷'))


def _glyph(cut):
    """Conservative plus/minus classifier. Reject equals, dots and noisy patches."""
    height, width = cut.shape
    profile = cut.sum(axis=1)
    centre = int(profile.argmax())
    if profile[centre] < .82 * width or not .24 * height <= centre <= .76 * height:
        return None
    outside = np.abs(np.arange(height) - centre) > .14 * width
    if np.any(profile[outside] > .32 * width):
        return None
    dy = np.arange(max(2, round(width * .14)), round(width * .43))
    if not dy.size or centre - dy[-1] < 0 or centre + dy[-1] >= height:
        return None
    # Both arms must reach through the centre; faint printed ruling is thinner.
    strip = cut[:, round(width * .38):round(width * .62)]
    arms = [strip[centre + k * dy].sum(axis=1) for k in (-1, 1)]
    if all(np.mean(a > 0) >= .8 and a.mean() >= max(1.25, .04*width) for a in arms):
        return '+'
    if all(np.mean(a > 0) <= .12 for a in arms):
        return '-'
    return None


def _printed_sign(page, row, pos):
    # Approximate the glyph centre with CJK / Latin advances, then refine it
    # to a separated ink span. Ambiguous neighbours veto the replacement.
    x, y, w, h = (round(row[k]) for k in ('x', 'y', 'w', 'h'))
    if min(w, h) < 10 or page is None:
        return None
    widths = [1.0 if not c.isascii() or c in '+-*/' else .54 if c.isdigit() else .38
              for c in row['text'].translate(_FOLD)]
    unit = w / sum(widths)
    expected = (sum(widths[:pos]) + widths[pos]/2) * unit
    # Exclude red pen and pale graphite. Require genuinely dark ink across RGB.
    rgb = np.asarray(page.crop((x, y, x+w, y+h)).convert('RGB'))
    dark = rgb.max(axis=2) < 152
    occupied = dark.sum(axis=0) > 1
    edges = np.flatnonzero(np.diff(np.r_[False, occupied, False])).reshape(-1, 2)
    candidates = []
    for a, b in edges:
        if abs((a+b)/2 - expected) > .70*unit or not max(10, unit*.52) <= b-a <= unit*1.27:
            continue
        sign = _glyph(dark[:, a:b])
        if sign:
            candidates.append(sign)
    return candidates[0] if len(candidates) == 1 else None


def check_operators(q, rows, page):
    """Apply high-confidence corrections to q['lines']; return the audit trail."""
    local, predicted = defaultdict(list), defaultdict(list)
    for r in rows:
        if (q['x'] <= r['x']+r['w']/2 <= q['x']+q['w'] and
                q['y'] <= r['y']+r['h']/2 <= q['y']+q['h']):
            for pair, pos, sign in _pairs(r['text']):
                local[pair].append((r, pos, sign))
    for index, line in enumerate(q['lines']):
        for pair, pos, sign in _pairs(line):
            predicted[pair].append((index, pos, sign))
    changes = []
    for pair, entries in predicted.items():
        hits = local[pair]
        if not hits:
            continue
        for index, pos, original in entries:
            if any(op == original for _, _, op in hits):
                continue
            row, loc, candidate = hits[0]
            applied = False
            if len(hits) > 1 or len(entries) > 1:
                reason = '相同数字对重复出现，请核对原卷'
            elif {candidate, original} != {'+', '-'}:
                reason = '运算符与本地 OCR 不同，请核对原卷'
            elif _printed_sign(page, row, loc) != candidate:
                reason = '原卷笔画不足以确认本地 OCR 结果'
            else:
                reason = '两侧数字一致，原卷印刷笔画与本地 OCR 一致'
                applied = True
            line = q['lines'][index]
            before = line[pos]
            after = candidate.translate(str.maketrans('+-', '＋－')) if before in '＋－' else candidate
            if applied:
                q['lines'][index] = line[:pos] + after + line[pos+1:]
            changes.append(dict(before=before, after=after, reason=reason, applied=applied,
                                line=index, position=pos, operands=list(pair)))
    return changes
