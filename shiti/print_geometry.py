"""Read line and glyph locations from a local question crop.

All rectangles are [x, y, width, height] in crop pixels. Ink projections
provide coordinates, never text. In particular a student's scan may guide
spacing but must never supply pixels to the blank worksheet.
"""
from math import isfinite

import numpy as np


def _runs(active, gap):
    points = np.flatnonzero(active)
    if points.size:
        for run in np.split(points, np.flatnonzero(np.diff(points) > int(gap)+1)+1):
            yield int(run[0]), int(run[-1])+1


def _bounds(boxes):
    x = min(b[0] for b in boxes)
    y = min(b[1] for b in boxes)
    return [x, y, max(b[0]+b[2] for b in boxes)-x, max(b[1]+b[3] for b in boxes)-y]


def _join(a, b, em):
    """Join a separated radical or stroke; keep punctuation and digits apart."""
    gap = b[0] - a[0] - a[2]
    if gap > .16*em or b[0]+b[2]-a[0] > 1.09*em:
        return False
    short, tall = sorted((a, b), key=lambda r:r[3])
    if short[3] < .51*em:
        # Dots and commas sit at the baseline. Side strokes of 小 etc.
        # often float next to the middle of a much taller vertical.
        return (short[2] < .31*em and tall[2] < .64*em and
                tall[1] < short[1]+short[3]/2 < tall[1]+.79*tall[3])
    return gap <= .07*em and min(a[2], b[2]) < .40*em


def _row(mask, y, em):
    glyphs = []
    counts = mask.sum(axis=0)
    for start, end in _runs(counts >= (2 if em >= 32 else 1), .045*em):
        if end-start < .055*em:
            continue
        ys = np.flatnonzero(mask[:, start:end].any(axis=1))
        height = int(ys[-1]-ys[0])+1
        if max(height, end-start) < .14*em:
            continue
        box = [start, y+int(ys[0]), end-start, height]
        if glyphs and _join(glyphs[-1], box, em):
            box = _bounds([glyphs.pop(), box])
        glyphs.append(box)
    if glyphs:
        rect = _bounds(glyphs)
        if rect[3] >= .36*em:
            return {'rect':rect, 'glyphs':glyphs}


def _bands(mask, em):
    # Keep thin rules in the measured block, but ignore isolated dust.
    return _runs(mask.sum(axis=1) >= min(2, max(1, round(em*.042))), .16*em)


def _partition(band, top, em):
    """Find columns of sustained ink crossing the gaps between text lines.

    A side illustration often bridges several rows in the y projection.
    A wide gap alone is insufficient: blanks in fill-in questions can be
    several characters wide.
    """
    text = band.copy()
    parts = []
    # At low DPI a diagonal may contribute just one pixel per column.
    for x, stop in _runs(band.any(axis=0), .29*em):
        if stop-x < 1.25*em:
            continue
        spans = list(_bands(band[:, x:stop], em))
        if spans and max(b-a for a,b in spans) > 1.52*em:
            parts.append([x, top+spans[0][0], stop-x, spans[-1][1]-spans[0][0]])
            text[:, x:stop] = False
    if not parts:
        return [], []
    rows = []
    for a,b in _bands(text, em):
        if b-a <= 1.52*em:
            row = _row(text[a:b], top+a, em)
            if row:
                rows.append(row)
    # Include short labels, legends and captions in a standalone figure.
    # Require clear evidence of a text column before dividing the band.
    if sum(len(r['glyphs']) for r in rows) < 4:
        return [], [_bounds(parts+[r['rect'] for r in rows])]
    return rows, parts


def _label_below(row, figure, em):
    # A row of prices under several pictures should stay with them.
    x, y, width, height = figure
    rx, ry, rw, _ = row['rect']
    if not 0 <= ry-y-height < .7*em or rx < x-em or rx+rw > x+width+em:
        return False
    glyphs = row['glyphs']
    return sum(b[0]-a[0]-a[2] > em for a,b in zip(glyphs, glyphs[1:])) >= 2


def _scan_rows(gray, em):
    """Locate dark print through lighter pencil strokes and grading marks."""
    # Use the darkest one percent of this crop as a reference. A second,
    # looser threshold restores thin strokes once we have the row positions.
    histogram = np.bincount(gray.ravel(), minlength=256)
    dark = int(np.searchsorted(histogram.cumsum(), gray.size*.01))
    threshold = min(155, max(85, dark+23))
    core = gray < threshold
    detail = gray < min(155, threshold+25)
    # Exclude narrow, tall side illustrations from both projections. Without
    # a blank original we cannot reliably distinguish handwriting in a figure.
    for x, end in _runs(core.sum(axis=0) >= 2, .29*em):
        if (1.4*em < end-x < gray.shape[1]*.45 and
                any(b-a > 1.65*em for a,b in _bands(core[:, x:end], em))):
            core[:, x:end] = False
            detail[:, x:end] = False
    pad = round(.09*em)
    active = core.sum(axis=1) > max(em*.20, gray.shape[1]*.016)
    for top, bottom in _runs(active, .17*em):
        if .4*em < bottom-top <= 1.52*em:
            y = max(0, top-pad)
            row = _row(detail[y:bottom+pad], y, em)
            if row:
                yield row


def detect(image, em, lines, clean=True):
    """Separate printed rows from illustrations without modifying the input."""
    rows, figures = [], []
    result = {'rows':rows, 'figures':figures}
    if not isfinite(em) or em < 4 or min(image.size) < 4:
        return result
    gray = np.asarray(image if image.mode == 'L' else image.convert('L'))
    if not clean:
        rows.extend(_scan_rows(gray, em))
        return result
    mask = gray < 155
    for top, bottom in _bands(mask, em):
        band = mask[top:bottom]
        if bottom-top > em*1.52:
            text, blocks = _partition(band, top, em)
            rows.extend(text)
            figures.extend(blocks)
            continue
        row = _row(band, top, em)
        if not row:
            continue
        if figures and len(lines) <= 1 and _label_below(row, figures[-1], em):
            figures[-1] = _bounds([figures[-1], row['rect']])
        else:
            rows.append(row)
    # Leave a small fringe around antialiased contour edges.
    pad = max(1, round(.10*em))
    for box in figures:
        x, y, w, h = box
        left, top = max(0, x-pad), max(0, y-pad)
        box[:] = [left, top, min(image.width, x+w+pad)-left, min(image.height, y+h+pad)-top]
    return result
