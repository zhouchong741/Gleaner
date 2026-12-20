"""Preview and map an original PDF or set of images to any subset of one paper's scans."""
import base64
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile

MAX_PAGES = 200
ATTACHMENTS = ('teacher.pdf', 'pdf.png', 'aligned.png', 'page.json')


def _check_pdf(raw):
    if not isinstance(raw, bytes) or not raw[:1024].lstrip().startswith(b'%PDF-'):
        raise ValueError('请选择老师提供的 PDF 原卷。')
    if len(raw) > 100 * 1024**2:
        raise ValueError('请提供 100 MB 以内的 PDF 文件。')


def _preview_worker(number=None):
    # Keep PDFium in a separate process without importing the service or opening
    # the default user library. No raw PDF paths or document text reach the UI.
    import pypdfium2 as pdf
    pages = []
    # An existing attachment is a seekable input file. Render only the requested
    # page, in the document's own orientation, before any UI rotation or split.
    with pdf.PdfDocument(sys.stdin.buffer if number else sys.stdin.buffer.read()) as doc:
        if number is None and len(doc) > MAX_PAGES:
            return 3
        if not len(doc) or (number is not None and not 1 <= number <= len(doc)):
            return 1
        for index in ([number-1] if number else range(len(doc))):
            page = doc[index]
            try:
                w, h = page.get_size()
                if not (1 < w < 30000 and 1 < h < 30000 and .08 < w/h < 12):
                    return 4
                scale = 1800/max(w,h) if number else min(200/w, 280/h)
                bitmap = page.render(scale=scale, fill_color=(255, 255, 255, 255),
                                     rev_byteorder=True, draw_annots=False, may_draw_forms=False,
                                     limit_image_cache=True)
                try:
                    jpg = io.BytesIO()
                    bitmap.to_pil().convert('RGB').save(jpg, 'JPEG', quality=88 if number else 84)
                    thumb = 'data:image/jpeg;base64,' + base64.b64encode(jpg.getvalue()).decode('ascii')
                    pages.append(dict(width=w, height=h, thumb=thumb))
                finally:
                    bitmap.close()
            finally:
                page.close()
    print(json.dumps(dict(count=len(pages), pages=pages), allow_nan=False))
    return 0


def inspect_pdf(raw):
    """Return page sizes in points and small JPEG previews, in PDF order."""
    _check_pdf(raw)
    return _inspect(input=raw)


def _inspect(number=None, **source):
    args = ['--preview'] if number is None else ['--page', str(number)]
    with tempfile.TemporaryDirectory() as tmp:
        try:
            result = subprocess.run(
                [sys.executable, '-I', '-B', str(Path(__file__).resolve()), *args],
                **source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15 if number else 45,
                env={'PATH':'/usr/bin:/bin', 'TMPDIR':tmp, 'LANG':'en_US.UTF-8'})
        except subprocess.TimeoutExpired:
            raise ValueError('读取 PDF 超时，请单独导出本卷再试。') from None
    if result.returncode == 0:
        try:
            return json.loads(result.stdout)
        except (ValueError, UnicodeDecodeError):
            pass
    if result.returncode == 2:
        raise ValueError('本机缺少 PDF 渲染组件 pypdfium2。')
    if result.returncode == 3:
        raise ValueError(f'一次最多预览 {MAX_PAGES} 页，请单独导出本卷再试。')
    if result.returncode == 4:
        raise ValueError('PDF 页面比例或大小异常。')
    raise ValueError('无法读取 PDF，请确认文件完好且未加密。')


if __name__ == '__main__':
    try:
        if sys.argv[1:] == ['--preview']:
            sys.exit(_preview_worker())
        if len(sys.argv) == 3 and sys.argv[1] == '--page':
            sys.exit(_preview_worker(int(sys.argv[2])))
        sys.exit(1)
    except ImportError:
        sys.exit(2)
    except Exception:
        sys.exit(1)


import engine as eng
import teacher


def images_pdf(raw, sizes):
    """Return a local, transient PDF in picker order for the normal preview/link flow.

    Only byte counts cross the API. Never accept a path from the web view. The
    confirmed attachment is the exact document the user reviewed, even if a
    selected image is later edited or removed.
    """
    if (not isinstance(raw, bytes) or not isinstance(sizes, list)
            or not 1 <= len(sizes) <= MAX_PAGES
            or any(type(n) is not int or n <= 0 for n in sizes)
            or sum(sizes) != len(raw) or len(raw) > 100 * 1024**2):
        raise ValueError(f'请选择 1 至 {MAX_PAGES} 张有效图片，合计不超过 100 MB。')
    tool = eng.native('original-images')
    with tempfile.TemporaryDirectory() as work:
        dest = Path(work)/'original.pdf'
        inputs = []
        start = 0
        data = memoryview(raw)
        for i, size in enumerate(sizes):
            path = Path(work)/str(i)
            path.write_bytes(data[start:start+size])
            start += size
            inputs.append(path)
        try:
            status = subprocess.run(
                [tool, dest, *inputs], env={'PATH':'/usr/bin:/bin','TMPDIR':work,'LANG':'en_US.UTF-8'},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=90)
        except subprocess.TimeoutExpired:
            raise ValueError('处理图片超时，请减少图片数量或缩小图片后重试。') from None
        if status.returncode or not dest.is_file():
            errors = status.stderr.decode('utf-8', errors='replace').strip().splitlines()
            message = errors[-1] if errors and status.returncode > 0 else ''
            if not message or '/' in message or len(message)>150:
                message = '无法读取原卷图片，请检查文件是否完整。'
            raise ValueError(message)
        if dest.stat().st_size > 100 * 1024**2:
            raise ValueError('图片转成的试卷超过 100 MB，请减少图片数量后重试。')
        result = dest.read_bytes()
        _check_pdf(result)
        return result


def _page(ident):
    if not isinstance(ident, str) or not re.fullmatch('[0-9a-f]{20}', ident):
        raise ValueError('试卷页编号无效，请重新选择试卷。')
    root = eng.get_root(ident)
    if root.is_symlink() or any((root/name).is_symlink() for name in (*ATTACHMENTS, 'body.png')):
        raise ValueError('试卷资料路径已变化，请退出后检查资料文件夹。')
    page = eng.read(root/'page.json')
    if page.get('id') != ident or page.get('stage') == 'new':
        raise ValueError('试卷页已变化，请重新选择试卷。')
    return root, page


def preview_original(params):
    """Read an attached PDF or image collection without replacing any alignment."""
    if not isinstance(params, dict):
        raise ValueError('请选择已关联的原版试卷。')
    ident, version, number = (params.get(k) for k in ('id', 'version', 'number'))
    root, page = _page(ident)
    linked = eng.check_teacher_version(page, version)
    if type(number) is not int or not 1 <= number <= linked.get('count', 0):
        raise ValueError('请检查原版页码。')
    source = root/'teacher.pdf'
    if not source.is_file() or not 0 < source.stat().st_size <= 100 * 1024**2:
        raise ValueError('原版试卷不可用，请重新添加。')
    with source.open('rb') as pdf:
        result = _inspect(number=number, stdin=pdf)
    eng.check_teacher_version(_page(ident)[1], version)
    return {'src': result['pages'][0]['thumb']}


def _plan(params):
    items = params.get('mappings') if isinstance(params, dict) else None
    if not isinstance(items, list) or not items:
        raise ValueError('请至少选择一个扫描页与原版试卷对齐。')
    _, origin = _page(params.get('id'))
    seen = set()
    plan = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError('页面对应关系无效，请重新选择。')
        number, half = item.get('number'), item.get('half')
        if type(number) is not int or not 1 <= number <= MAX_PAGES:
            raise ValueError('原版页码无效，请重新选择。')
        if half not in ('full', 'left', 'right'):
            raise ValueError('请选择整页、左半页或右半页。')
        rotation = item.get('rotation', 0)
        if type(rotation) is not int or rotation not in (0, 90, 180, 270):
            raise ValueError('请选择原版试卷的旋转方向。')
        root, page = _page(item.get('id'))
        if root in seen or not origin.get('group') or page.get('group') != origin['group']:
            raise ValueError('扫描页重复或属于另一份试卷，请重新选择。')
        seen.add(root)
        part = page['part']
        if page['stage'] not in ('prepared', 'ready') or not page.get('body'):
            raise ValueError(f'请先裁切扫描件第 {part} 页的正文。')
        if item.get('sha') != page['body'] or eng.analyze.digest(root/'body.png') != page['body']:
            raise ValueError(f'第 {part} 页的扫描正文已变化，请重新检查。')
        plan.append((root, page, number, half, rotation))
    return plan


def _commit(staged, names=ATTACHMENTS):
    # Keep the originals linked until the last replace succeeds. On ordinary
    # write errors restore all prior attachments, including the page metadata.
    replaced = []
    try:
        for root, stage in staged:
            for name in names:
                dest = root/name
                backup = None
                if dest.exists():
                    backup = stage/('old-' + name)
                    os.link(dest, backup)
                (stage/name).replace(dest)
                replaced.append((dest, backup))
    except Exception:
        for dest, backup in reversed(replaced):
            if backup is None:
                dest.unlink(missing_ok=True)
            else:
                backup.replace(dest)
        raise


def attach(params, raw, progress):
    """Stage every alignment before publishing any change to an existing paper."""
    _check_pdf(raw)
    plan = _plan(params)
    with tempfile.TemporaryDirectory(dir=eng.HOME) as work:
        source = Path(work)/'teacher.pdf'
        source.write_bytes(raw)
        source.chmod(0o600)
        staged = []
        for i, (root, page, number, half, rotation) in enumerate(plan, 1):
            part = page['part']
            progress(f'正在对齐第 {part} 页（{i}/{len(plan)}）')
            stage = Path(work)/page['id']
            stage.mkdir()
            # The app only ever replaces or unlinks an attachment. Hard links
            # keep the PDF available per page without N copies of the upload.
            os.link(source, stage/'teacher.pdf')
            try:
                count = teacher.render(source, number, stage/'pdf.png', half, rotation)
                result = teacher.align(root/'body.png', stage/'pdf.png', stage/'aligned.png')
            except ValueError as e:
                raise ValueError(f'第 {part} 页对齐失败。{e}') from None
            result.update(count=count, number=number, half=half, rotation=rotation, version=secrets.token_hex(6),
                          alignedSha=eng.analyze.digest(stage/'aligned.png'))
            if params.get("kind") == "images":
                result["kind"] = "images"
            updated = dict(page, teacher=result)
            updated.pop('autoMatch', None)
            eng.write(stage/'page.json', updated)
            staged.append((root, stage))
        if _plan(params) != plan:
            raise ValueError('对齐过程中试卷已变化，请重新检查。')
        _commit(staged)
    return dict(id=params['id'], linked=len(plan))
