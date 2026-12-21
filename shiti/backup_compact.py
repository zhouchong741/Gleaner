"""Version 1 of the cloud representation. Only operate on private staging trees.

Keep these codecs independent of the live editor and its evolving templates.
Omit a file only after reproducing its exact bytes from the retained inputs.
"""
import base64
import hashlib
import io
import platform_io as host
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

from PIL import Image, ImageOps

MANIFEST = 'gleaner-compact.json'
INVALID = '精简备份校验失败，未能还原全部文件。请使用与备份时相同版本的拾题重试。'
HTML = 'deepseek/AI实卷校对.html'
EMBED = b'data:image/jpeg;base64,'
TOKEN = b'__GLEANER_MARKED_JPEG_V1__'
# PDF and original.png must be restored before their derivatives.
ORDER = ('teacher.pdf', 'original.png', 'original.jpg', 'preview.jpg', 'pdf.png', HTML)
MAX_PDF = 100 * 1024**2


def inventory(folder):
    """Include empty directories and unknown files. Never follow a link."""
    entries = {}
    def visit(path):
        if host.redirected(path):raise ValueError
        mode = path.lstat().st_mode
        name = path.relative_to(folder).as_posix()
        if stat.S_ISDIR(mode):
            entries[name] = None
            for item in path.iterdir():
                visit(item)
        elif stat.S_ISREG(mode):
            with path.open('rb') as stream:
                entries[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        else:
            raise ValueError
    if folder.is_symlink():
        raise ValueError
    for path in folder.iterdir():
        visit(path)
    return entries


def _encode(page, name, meta):
    buf = io.BytesIO()
    if name == 'original.png':
        sources = [f for f in (page/'originals').iterdir() if f.is_file() and
                   (f.name == 'import' or f.suffix.lower() in ('.tiff', '.tif', '.png', '.jpg', '.jpeg', '.webp'))]
        if len(sources) != 1:
            raise ValueError
        with Image.open(sources[0]) as src:
            if (src.format not in ('TIFF', 'PNG', 'JPEG', 'WEBP') or getattr(src, 'n_frames', 1) != 1
                    or max(src.size) > 12000 or src.width*src.height > 45000000):
                raise ValueError
            image = ImageOps.exif_transpose(src).convert('RGB')
        image.info.clear()
        image.save(buf, 'PNG')
    elif name == 'pdf.png':
        # Use the same isolated PDFium worker as the original attachment.
        import teacher
        doc = meta['teacher']
        with tempfile.TemporaryDirectory() as work:
            output = Path(work)/'page.png'
            teacher.render(page/'teacher.pdf', doc.get('number', 1), output,
                           doc.get('half', 'full'), doc.get('rotation', 0))
            return output.read_bytes()
    else:
        with Image.open(page/('original.png' if name == 'original.jpg' else 'body.png')) as src:
            if name == HTML:
                src.convert('RGB').save(buf, 'JPEG', quality=94, subsampling=0)
                return base64.b64encode(buf.getvalue())
            angle = meta.get('angle', 0) if name == 'original.jpg' else 0
            if angle not in (0, 90, 180, 270):
                raise ValueError
            image = src.rotate(-angle, expand=True) if angle else src.copy()
        image.thumbnail((1500, 1800), Image.Resampling.LANCZOS)
        image.save(buf, 'JPEG', quality=90)
    return buf.getvalue()


def _omit(page, name, meta, digest, pdfs):
    if name in ('teacher.pdf', 'pdf.png') and not isinstance(meta.get('teacher'), dict):
        return False  # Unlinked legacy attachments are opaque files.
    if name == 'teacher.pdf':
        # Only the first copy is kept. References never form chains.
        if (page/name).stat().st_size > MAX_PDF:
            return False
        return pdfs.setdefault(digest, page.name) != page.name
    try:
        rebuilt = _encode(page, name, meta)
    except (OSError, ValueError, KeyError, TypeError, SyntaxError, ImportError, Image.DecompressionBombError):
        return False  # Nonstandard, legacy or unavailable codec: keep original.
    if name == HTML:
        original = (page/name).read_bytes()
        if TOKEN in original or original.count(EMBED + rebuilt) != 1:
            return False
        stub = original.replace(EMBED + rebuilt, EMBED + TOKEN, 1)
        if _insert(stub, rebuilt) != original:
            return False
        (page/name).write_bytes(stub)
        return True
    return hashlib.sha256(rebuilt).hexdigest() == digest


def _insert(stub, encoded):
    if stub.count(EMBED + TOKEN) != 1:
        raise ValueError
    return stub.replace(EMBED + TOKEN, EMBED + encoded, 1)


def pack(stage):
    """Compact a verified, disposable copy. Return its expected wire inventory."""
    original = inventory(stage)
    expected = original.copy()
    pdfs, pages = {}, {}
    for page in sorted((stage/'papers').iterdir()):
        if not page.is_dir():
            continue
        meta = json.loads((page/'page.json').read_bytes())
        if meta['stage'] == 'new':
            continue
        plan = {}
        # Keep dependencies available until every candidate has been compared.
        for name in ORDER:
            key = (page/name).relative_to(stage).as_posix()
            digest = original.get(key)
            if digest and _omit(page, name, meta, digest, pdfs):
                plan[name] = pdfs[digest] if name == 'teacher.pdf' else True
        if plan:
            pages[page.name] = plan
            for name in plan:
                path = page/name
                key = path.relative_to(stage).as_posix()
                if name == HTML:
                    expected[key] = hashlib.sha256(path.read_bytes()).hexdigest()
                else:
                    path.unlink()
                    del expected[key]
    if pages:
        raw = json.dumps(dict(version=1, files=original, pages=pages),
                         sort_keys=True, separators=(',', ':')).encode()
        with (stage/MANIFEST).open('xb') as out:
            out.write(raw)
        expected[MANIFEST] = hashlib.sha256(raw).hexdigest()
        # Rehearse the actual restore before contacting the repository. Link
        # retained inputs only inside the disposable stage. expand() unlinks
        # the HTML stub and creates new files exclusively, never edits links.
        inputs = list(stage.iterdir())
        with tempfile.TemporaryDirectory(dir=stage) as tmp:
            trial = Path(tmp)
            for item in inputs:
                if item.is_dir():
                    shutil.copytree(item, trial/item.name, copy_function=os.link, symlinks=True)
                else:
                    os.link(item, trial/item.name, follow_symlinks=False)
            expand(trial)
    if inventory(stage) != expected:
        raise RuntimeError(INVALID)
    return expected


def _expand(stage):
    # Reject links anywhere in the downloaded tree before decoding or writing.
    current = inventory(stage)
    marker = stage/MANIFEST
    spec = json.loads(marker.read_bytes())
    if type(spec.get('version')) is not int or spec['version'] != 1:
        raise ValueError
    files, pages = spec['files'], spec['pages']
    if not isinstance(files, dict) or not isinstance(pages, dict) or not pages:
        raise ValueError
    for ident, plan in pages.items():
        if (not re.fullmatch('[a-f0-9]{20}', ident) or not isinstance(plan, dict)
                or not plan or plan.keys() - set(ORDER)):
            raise ValueError
        page = stage/'papers'/ident
        meta = json.loads((page/'page.json').read_bytes())
        for name in ORDER:
            if name not in plan:
                continue
            path = page/name
            key = path.relative_to(stage).as_posix()
            if name == 'teacher.pdf':
                source = plan[name]
                if not re.fullmatch('[a-f0-9]{20}', source):
                    raise ValueError
                canonical = stage/'papers'/source/name
                if (current.get(canonical.relative_to(stage).as_posix()) != files[key]
                        or canonical.stat().st_size > MAX_PDF):
                    raise ValueError
                raw = canonical.read_bytes()
            else:
                if plan[name] is not True:
                    raise ValueError
                raw = _encode(page, name, meta)
                if name == HTML:
                    raw = _insert(path.read_bytes(), raw)
            if hashlib.sha256(raw).hexdigest() != files[key]:
                raise ValueError
            if name == HTML:
                path.unlink()
            with path.open('xb') as out:
                out.write(raw)
    marker.unlink()
    if inventory(stage) != files:
        raise ValueError


def expand(stage):
    if os.path.lexists(stage/MANIFEST):
        try:
            _expand(stage)
        except Exception as exc:
            raise RuntimeError(INVALID) from exc
