"""Match printed Han and numeral shapes independently, using local fonts only."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import os
from threading import Lock

import numpy as np
from PIL import Image, ImageFilter, ImageFont, ImageOps


HAN = ('Kaiti SC', 'Songti SC', 'STFangsong', 'Heiti SC', 'Yuanti SC')
DIGITS = ('Times New Roman', 'Kaiti SC', 'Songti SC', 'Arial', 'STFangsong', 'SimSong')
_FILES = {
    'Kaiti SC': 'Kaiti.ttc', 'Songti SC': 'Songti.ttc', 'STFangsong': 'STFANGSO.ttf',
    'Heiti SC': 'STHeiti Light.ttc', 'Yuanti SC': 'Yuanti.ttc', 'SimSong': 'SimSong.ttc',
    'Times New Roman': 'Times New Roman.ttf', 'Arial': 'Arial.ttf',
}
_face_lock = Lock()


@lru_cache(maxsize=1)
def _fonts():
    """Resolve installed system faces, including downloaded macOS font assets.

    Never assume the first TTC index is the Simplified Chinese regular face.
    No fonts are downloaded, copied into the archive, or sent with a print job.
    """
    if os.name == 'nt':
        base = Path(os.environ['WINDIR'])/'Fonts'
        faces = {'Kaiti SC':'simkai.ttf','Songti SC':'simsun.ttc','STFangsong':'simfang.ttf',
                 'Heiti SC':'simhei.ttf','Times New Roman':'times.ttf','Arial':'arial.ttf'}
        result = {}
        for name, filename in faces.items():
            try:
                result[name] = ImageFont.truetype(str(base/filename),68,layout_engine=ImageFont.Layout.BASIC)
            except OSError:
                continue
        return result
    base = Path('/System/Library')
    directories = [base/'Fonts', base/'Fonts/Supplemental']
    try:
        directories.extend((base/'AssetsV2').glob('com_apple_MobileAsset_Font*/*.asset/AssetData'))
    except OSError:
        pass
    result = {}
    for name, filename in _FILES.items():
        for directory in directories:
            try:
                path = directory/filename
                if not path.is_file():
                    continue
                for index in range(16):
                    font = ImageFont.truetype(str(path), 68, index, layout_engine=ImageFont.Layout.BASIC)
                    if font.getname() == (name, 'Light' if name == 'Heiti SC' else 'Regular'):
                        result[name] = font
                        break
            except (OSError, ValueError):
                continue
            if name in result:
                break
    return result


def _signature(ink):
    # Fit the *ink* into a square, leaving the original aspect ratio intact.
    # Slight blur suppresses antialiasing, halftone and scan-resolution noise.
    box = ink.point([0]*96+[255]*160).getbbox()
    if not box:
        return None
    glyph = ink.crop(box)
    w, h = glyph.size
    if w < 4 or h < 9 or not .10 <= w/h <= 2:
        return None
    scale = 26 / max(w, h)
    glyph = glyph.resize((round(w*scale), round(h*scale)), Image.Resampling.BILINEAR)
    tile = Image.new('L', (32, 32))
    tile.paste(glyph, ((32-glyph.width)//2, (32-glyph.height)//2))
    a = np.asarray(tile.filter(ImageFilter.GaussianBlur(.95)), dtype=np.float32)
    norm = np.sqrt((a*a).sum())
    return a / norm if norm else None


@lru_cache(maxsize=768)
def _template(name, char):
    try:
        # The local service may answer concurrent previews. A FreeType face
        # owns a mutable glyph slot, unlike the cached NumPy signatures.
        with _face_lock:
            mask = _fonts()[name].getmask(char, mode='L')
        if min(mask.size) == 0:
            return None
        return _signature(Image.frombytes('L', mask.size, bytes(mask)))
    except (OSError, ValueError):
        return None


def _score(char, image, names):
    sample = _signature(ImageOps.invert(image.convert('L')))
    if sample is None:
        return None
    templates = [_template(name, char) for name in names]
    if any(t is None for t in templates):
        return None
    # Best normalized correlation within a one-pixel registration tolerance.
    masks = np.stack(templates)[:, 1:-1, 1:-1]
    shifts = np.lib.stride_tricks.sliding_window_view(sample, (30, 30))
    scores = np.einsum('cij,xyij->cxy', masks, shifts).max(axis=(1, 2))
    return scores if scores.max() >= .70 else None


def _choose(cells, families):
    if len(cells) < 2:
        return None
    names = [name for name in families if name in _fonts()]
    if len(names) < 2:
        return None
    scores = []
    for char, images in cells.items():
        # The first occurrence of a digit may be part of a diagram or have
        # pencil marks. Give each distinct digit just one uncontaminated vote.
        options = (_score(char, image, names) for image in images)
        best = max((v for v in options if v is not None), key=np.max, default=None)
        if best is not None:
            scores.append(best)
    if len(scores) < 2:
        return None
    # Compare the same characters across faces. Trimming individual columns
    # would discard the most distinctive glyphs from competing families.
    means = np.mean(scores, axis=0)
    runner, best = means.argsort()[-2:]
    # Some macOS CJK faces have almost identical European numerals.
    # Abstain in a close race rather than override the text's own font.
    if means[best] < .82 or means[best]-means[runner] < .008:
        return None
    return names[best]


def choose_fonts(samples):
    """Return the closest available families or None for ambiguous samples.

    Each pair contains an OCR character and a tight dark-on-light Pillow crop.
    Bound work per page and avoid letting a repeated glyph decide the result.
    """
    han, digits = {}, {}
    for char, image in samples:
        if not isinstance(char, str) or len(char) != 1 or not isinstance(image, Image.Image):
            continue
        w, h = image.size
        if min(w, h) < 4 or h < 10 or max(w, h) > 512:
            continue
        if '0' <= char <= '9' and .16 <= w/h <= 1.1:
            group = digits.setdefault(char, [])
            if len(group) < 4:
                group.append(image)
        elif '\u4e00' <= char <= '\u9fff' and .55 <= w/h <= 1.6 and len(han) < 18:
            han.setdefault(char, [image])
    return {'han': _choose(han, HAN), 'digits': _choose(digits, DIGITS)}
