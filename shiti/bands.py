"""Geometry helpers for cloud-selected spans on the aligned blank PDF.

Nothing here chooses questions. Coordinates run from 0 to 1000 independently
along each axis. Endpoints are exclusive on the bottom and right.
"""
from math import ceil, floor, isfinite

import numpy as np
from PIL import Image


def _edges(mask, fraction):
    # A slanted trim mark touches almost every row in a small edge window.
    # A real table border occupies only a subsection of the page.
    height, width = mask.shape
    strip = max(1, round(width*fraction))
    span = max(2, round(width*.009))
    for edge in (mask[:, :strip], mask[:, -strip:]):
        sums = np.pad(edge.cumsum(axis=1, dtype=np.int32), ((0,0), (1,0)))
        coverage = np.count_nonzero(sums[:, span:] > sums[:, :-span], axis=0)
        for x in np.flatnonzero(coverage > .96*height):
            edge[:, x:x+span] = False


def _ink(path):
    with Image.open(path) as page:
        mask = np.asarray(page.convert('L')) < 155
    _edges(mask, .12)
    _edges(mask.T, .04)
    return mask


def _runs(active, gap):
    pos = np.flatnonzero(active)
    if not len(pos):
        return
    for xs in np.split(pos, np.flatnonzero(np.diff(pos)>gap)+1):
        yield int(xs[0]), int(xs[-1])+1, len(xs)


def find_bands(path):
    """Ordered y intervals of printed matter, independent of question semantics."""
    mask = _ink(path)
    h,w = mask.shape
    counts = mask.sum(axis=1)
    unit = min(h,w)
    spans = []
    for top,bottom,n in _runs(counts>=2, max(2, round(unit*.0045))):
        if n < max(2, unit*.002) and counts[top:bottom].max() < w*.08:
            continue
        spans.append([floor(top*1000/h), ceil(bottom*1000/h)])
    return spans


def snap_x(path, rect):
    """Fit x limits to the ink in a proposed y range without crossing gutters."""
    if (not isinstance(rect,(tuple,list)) or len(rect)!=4 or
            not all(type(v) in (int,float) and isfinite(v) and 0<=v<=1000 for v in rect)):
        raise ValueError('原题范围无效。')
    left,top,right,bottom = rect
    if not left<right or not top<bottom:
        raise ValueError('原题范围无效。')
    mask = _ink(path)
    h,w = mask.shape
    region = mask[floor(top*h/1000):ceil(bottom*h/1000)]
    x0,x1 = left*w/1000,right*w/1000
    counts = region.sum(axis=0)
    gap = max(2,round(w*.009))
    # Merge small intra-character gaps before looking for a column boundary.
    groups = [(a,b) for a,b,n in _runs(counts>=min(3,max(1,round(len(region)*.008))), gap)
              if n>=max(1,round(w*.0015)) or counts[a:b].max()>len(region)*.12]
    keep = []
    for i,(a,b) in enumerate(groups):
        overlap = min(x1,b)-max(x0,a)
        if overlap >= min(.35*(b-a), .40*(x1-x0), w*.018):
            keep.append(i)
    if not keep:
        return [floor(left),floor(top),ceil(right),ceil(bottom)]
    i,j = keep[0],keep[-1]
    a,b = groups[i][0],groups[j][1]
    # Keep at most half the white interval to the next column. If projection
    # spans a full-width rule, don't pull an unrelated column into the crop.
    pad = max(1,round(w*.008))
    lo = max(a-pad,(groups[i-1][1]+a)//2 if i else 0)
    hi = min(b+pad,(groups[j+1][0]+b+1)//2 if j+1<len(groups) else w)
    if lo < x0-w*.105 and hi-lo > 1.6*(x1-x0):
        lo = x0
    if hi > x1+w*.105 and hi-lo > 1.6*(x1-x0):
        hi = x1
    return [max(0,floor(lo*1000/w)),floor(top),min(1000,ceil(hi*1000/w)),ceil(bottom)]
