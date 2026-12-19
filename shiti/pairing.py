"""Propose PDF pages by printed ink alone. Never modify an attachment or a scan."""
import base64
from io import BytesIO

from PIL import Image, ImageStat

import engine
import teacher


MAX_SCANS = 8
# PDFium previews already have antialiased text at thumbnail size. Boost light
# ink rather than thresholding the many characters that are a pixel tall.
_LIGHT_INK = [round(255 * ((255 - v) / 255) ** .7) for v in range(256)]


def _thumbnail(item):
    encoded = item['thumb'].split(',', 1)[1]
    with Image.open(BytesIO(base64.b64decode(encoded, validate=True))) as image:
        if max(image.size) > 1024 or min(image.size) < 32:
            raise ValueError
        return image.convert('L').point(_LIGHT_INK)


def _references(pages, split, rotation):
    for number, page in enumerate(pages, 1):
        upright = page.rotate(-rotation, expand=True)
        mid = upright.width // 2
        sections = [('left', 0, mid), ('right', mid, upright.width)] if split else [('full', 0, upright.width)]
        for half, left, right in sections:
            ref = upright.crop((left, 0, right, upright.height))
            ref.thumbnail((72, 72), Image.Resampling.LANCZOS)
            if min(ref.size) >= 18 and ImageStat.Stat(ref).stddev[0] > 3:
                yield rotation, number, half, ref


def _scan(page):
    root = engine.get_root(page['id'])
    image = root / 'preview.jpg'
    if not image.is_file():
        image = root / 'body.png'
    if root.is_symlink() or image.is_symlink():
        raise ValueError
    with Image.open(image) as scan:
        ink = teacher._ink(scan.convert('RGB'), 216)
    if min(ink.size) < 36 or ImageStat.Stat(ink).stddev[0] < 3:
        raise ValueError
    return ink


def _choose(scan, choices):
    # OCR crops omit headers and margins. Search scale and translation for
    # each candidate, rejecting tiny coincidental matches and near ties.
    scores = []
    for rotation, number, half, ref in choices:
        score, (x0, y0, x1, y1) = teacher._coarse(scan, ref)
        if (x1 - x0) * (y1 - y0) >= .24:
            scores.append((score, rotation, number, half))
    scores.sort(reverse=True)
    if not scores or scores[0][0] < .58 or (len(scores) > 1 and scores[0][0] - scores[1][0] < .07):
        return None
    return scores[0]


def suggest(ident, inspection):
    """Return one unambiguous mapping, or None to leave the manual picker alone.

    Rotation is clockwise; half refers to the PDF after rotation. The first scan
    determines orientation, then all other scans must agree on a one-to-one
    assignment. No page is inferred purely from its position or by elimination.
    """
    try:
        root = engine.get_root(ident)
        if root.is_symlink() or (root/'page.json').is_symlink():
            return None
        group = engine.read(root/'page.json')['group']
        scans = sorted((p for p in engine.catalog() if p['group'] == group and p['stage'] != 'new'),
                       key=lambda p: p['part'])
        n, count = len(scans), inspection['count']
        if not (1 <= n <= MAX_SCANS and count == len(inspection['pages']) and n in (count, 2*count)):
            return None
        if not any(p['id'] == ident for p in scans) or not all(p.get('body') for p in scans):
            return None
        split = n == 2*count
        pages = [_thumbnail(item) for item in inspection['pages']]
        choices = [ref for angle in (0, 90, 180, 270) for ref in _references(pages, split, angle)]
        matches = []
        used = set()
        for i, page in enumerate(scans):
            choice = _choose(_scan(page), choices)
            if choice is None:
                return None
            _, rotation, number, half = choice
            if not i:
                choices = [ref for ref in choices if ref[0] == rotation]
            if (number, half) in used:
                return None
            used.add((number, half))
            matches.append(dict(id=page['id'], number=number, half=half))
        layout = 'spread' if split else 'full'
        if split and n == 4 and [(m['number'], m['half']) for m in matches] == [
                (1, 'right'), (2, 'left'), (2, 'right'), (1, 'left')]:
            layout = 'book'
        return dict(rotation=rotation, layout=layout, matches=matches)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, Image.DecompressionBombError):
        # A missing preview or corrupt scan must not prevent manual mapping.
        return None
