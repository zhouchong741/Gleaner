"""Optional, local-only teacher PDF rendering and scan registration.

Coordinates are normalized to the selected PDF page or half-page, origin
at top left. A weak automatic result should be reviewed before use.
"""
from __future__ import annotations

from math import ceil, isfinite, sqrt
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps


def _write(image, out):
    """Replace only complete PNGs, including when called for a retry."""
    path = Path(out)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
    try:
        image.save(tmp, 'PNG', compress_level=2)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _render_page(pdf_path, page_number, out, half, rotation=0):
    import pypdfium2 as pdf
    with pdf.PdfDocument(pdf_path) as doc:
        total = len(doc)
        if page_number > total:
            return -total
        page = doc[page_number - 1]
        w, h = page.get_size()
        if not (1 < w < 30000 and 1 < h < 30000 and .08 < w/h < 12):
            raise ValueError('PDF 页面比例或大小异常。')
        # PDFium applies this extra clockwise rotation before the render crop.
        # Left and right refer to the upright spread the user previewed.
        if rotation in (90, 270):
            w, h = h, w
        cut = w/2 if half != 'full' else 0
        scale = min(300/72, 4096/max(w-cut, h))
        crop = (cut if half == 'right' else 0, 0, cut if half == 'left' else 0, 0)
        bitmap = page.render(scale=scale, rotation=rotation, crop=crop, fill_color=(255, 255, 255, 255),
                             rev_byteorder=True, draw_annots=False, may_draw_forms=False,
                             limit_image_cache=True)
        try:
            _write(bitmap.to_pil().convert('RGB'), out)
        finally:
            bitmap.close()
            page.close()
        return total


def render(pdf_path, page_number, out_path, half='full', rotation=0):
    """Render a 1-based PDF page to RGB at up to 300 dpi. Return page count."""
    if type(page_number) is not int or not 1 <= page_number <= 1000000:
        raise ValueError('PDF 页码须为从 1 开始的整数。')
    if half not in ('full', 'left', 'right'):
        raise ValueError('请选择整页、左半页或右半页。')
    if type(rotation) is not int or rotation not in (0, 90, 180, 270):
        raise ValueError('请选择 PDF 页面旋转方向。')
    source = Path(pdf_path).resolve(strict=True)
    path = Path(out_path).resolve()
    if source == path or not source.is_file() or source.stat().st_size > 100*1024**2:
        raise ValueError('请提供 100 MB 以内的 PDF 文件。')
    # PDFium is not thread-safe. Bound each render in an isolated process so
    # bad pages cannot stall the web worker, and do not pass any API secrets.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        output = Path(tmp)/'render.png'
        try:
            result = subprocess.run(
                [sys.executable, '-I', '-B', str(Path(__file__).resolve()), str(source),
                 str(page_number), str(output), half, str(rotation)],
                env={'PATH':'/usr/bin:/bin', 'TMPDIR':tmp, 'LANG':'en_US.UTF-8'},
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=45)
        except subprocess.TimeoutExpired:
            raise ValueError('PDF 渲染超时，请单独导出这一页再试。') from None
        if result.returncode == 2:
            raise ValueError('本机缺少 PDF 渲染组件 pypdfium2。')
        if result.returncode != 0 or not result.stdout.strip().lstrip(b'-').isdigit():
            raise ValueError('无法读取 PDF，请确认文件完好且未加密。')
        count = int(result.stdout)
        if count <= 0:
            raise ValueError(f'该 PDF 共 {-count} 页，请重新选择页码。')
        output.replace(path)
        return count


def _ink(image, edge):
    # Red ink and faint graphite contribute little to the registration mask.
    r, g, b = image.split()
    ink = ImageChops.lighter(ImageChops.lighter(r, g), b)
    ink = ink.point(lambda x: min(255, max(0, (200-x)*2)))
    ink.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    return ink


def _integral(a):
    return np.pad(a.astype(float).cumsum(0).cumsum(1), ((1, 0), (1, 0)))


def _sum_boxes(integral, h, w):
    return (integral[h:, w:] - integral[:-h, w:] -
            integral[h:, :-w] + integral[:-h, :-w])


def _coarse(body, reference):
    """Search valid translations and scales using masked-ink correlations."""
    source = np.asarray(reference, dtype='float32')
    h, w = source.shape
    spectrum = np.fft.rfft2(source)
    sums = _integral(source)
    squares = _integral(source*source)
    best = (0., (0., 0., 1., 1.))
    scale = min(h/body.height, w/body.width)
    for size in range(100, 36, -1):
        tw, th = (max(2, round(x*scale*size/100)) for x in body.size)
        template = np.asarray(body.resize((tw, th), Image.Resampling.BILINEAR), dtype='float32')
        template -= template.mean()
        energy = np.sum(template*template, dtype=float)
        if energy < tw*th:
            continue
        # Only use positions where the full template fits. The wrapped
        # section of the circular correlation is discarded.
        product = spectrum * np.fft.rfft2(template, s=source.shape, axes=(0,1)).conj()
        numerator = np.fft.irfft2(product, s=source.shape, axes=(0,1))[:h-th+1, :w-tw+1]
        variance = _sum_boxes(squares, th, tw) - _sum_boxes(sums, th, tw)**2/(th*tw)
        scores = numerator / np.sqrt(energy*np.maximum(variance, th*tw))
        y, x = np.unravel_index(scores.argmax(), scores.shape)
        value = float(scores[y, x])
        if value > best[0]:
            best = value, (float(x/w), float(y/h), float((x+tw)/w), float((y+th)/h))
    return best


def _score(template, reference, box):
    test = np.asarray(reference.resize((template.shape[1],template.shape[0]),
                      Image.Resampling.BILINEAR, box=box), dtype='float32')
    test -= test.mean()
    return float(np.sum(template*test)/max(1., sqrt(float(np.sum(test*test)))))


def _refine(body, reference, rect, manual):
    """Fine-tune crop and small scanner rotation on a 520 pixel proxy."""
    template = np.asarray(body.filter(ImageFilter.GaussianBlur(.95)), dtype='float32')
    template -= template.mean()
    template /= max(1., sqrt(float(np.sum(template*template))))
    page = reference.filter(ImageFilter.GaussianBlur(.85))
    w, h = page.size
    dims = (w, h, w, h)
    # A scan may extend just past the middle of a folded sheet. Allow a
    # narrow empty margin there instead of stretching the PDF to fit it.
    pad = 0 if manual else min(10, round(min(w,h)*.03))
    if pad:
        page = ImageOps.expand(page, pad)
    box = tuple(n*v+pad for n,v in zip(rect,dims))
    score = _score(template, page, box)
    angle = 0.
    if not manual:
        for delta, step in ((2.5, .65), (2.5, .3), (1.2, .3), (.6, .15), (.3, .075)):
            angles = (angle, angle-step, angle+step)
            for a in angles:
                rotated = page.rotate(a, Image.Resampling.BILINEAR) if a else page
                value = _score(template, rotated, box)
                if value > score+.0001:
                    score, angle = value, a
            matched = page.rotate(angle, Image.Resampling.BILINEAR) if angle else page
            for k in (0,1,2,3):
                for offset in (-delta, delta):
                    trial = list(box)
                    trial[k] += offset
                    if 0 <= trial[k] <= dims[k]+2*pad:
                        value = _score(template, matched, trial)
                        if value > score:
                            score, box = value, trial
    return score, [float((v-pad)/n) for v,n in zip(box,dims)], angle


def _check_rect(rect):
    if (not isinstance(rect, (tuple, list)) or len(rect) != 4 or
        not all(type(x) in (int, float) and 0 <= x <= 1 and isfinite(x) for x in rect)
        or rect[2]-rect[0] < .02 or rect[3]-rect[1] < .02):
        raise ValueError('请在 PDF 页面内完整框选正文，左上角须在右下角之前。')
    return tuple(map(float, rect))


def align(body_path, rendered_path, out_path, rect=None):
    """Align to the exact dimensions of the OCR body. Never overwrite inputs."""
    if Path(out_path).resolve() in (Path(body_path).resolve(), Path(rendered_path).resolve()):
        raise ValueError('请为对齐结果指定独立文件。')
    manual = rect is not None
    if manual:
        rect = _check_rect(rect)
    with Image.open(body_path) as b, Image.open(rendered_path) as p:
        size = b.size
        body = _ink(b.convert('RGB'), 520)
        page = p.convert('RGB')
    ref = _ink(page, 640)
    if min(*body.size,*ref.size) < 12:
        raise ValueError('图像尺寸过小，无法对齐试卷正文。')
    if not manual:
        small = ref.copy()
        small.thumbnail((216,216), Image.Resampling.LANCZOS)
        coarse, rect = _coarse(body, small)
    score, rect, angle = _refine(body, ref, rect, manual)
    if angle:
        page = page.rotate(angle, Image.Resampling.BICUBIC, fillcolor='white')
    box = tuple(v*n for v,n in zip(rect, page.size*2))
    border = max(0, ceil(max(-box[0], -box[1], box[2]-page.width, box[3]-page.height)))
    if border:
        page = ImageOps.expand(page, border, fill='white')
        box = tuple(v+border for v in box)
    aligned = page.resize(size, Image.Resampling.LANCZOS, box=box)
    _write(aligned, out_path)
    score = min(1., max(0.,score))
    return {'rect':[min(1.,max(0.,v)) for v in rect], 'angle':round(angle,4), 'score':round(score,4),
            'reliable': bool(score >= .54 and (manual or coarse >= .4)),
            'method':'manual' if manual else 'auto'}


if __name__ == '__main__':
    os.umask(0o077)
    try:
        print(_render_page(sys.argv[1], int(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], int(sys.argv[5])))
    except ImportError:
        raise SystemExit(2)
