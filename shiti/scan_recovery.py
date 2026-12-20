"""Recover an interrupted flatbed scan/import without recapturing or calling AI."""
import base64
import hashlib
import io
from pathlib import Path
import shutil
import tempfile

import engine as eng
import page_health
import page_tx


def _draft(ident):
    root=eng.get_root(ident)
    meta=page_health.metadata(root)
    saved=eng.archive_guard.load(eng.LIB.parent/'archive.json')['data'].get('pages',{})
    if (meta['stage']!='new' or ident in saved or ident in eng.page_owners()
            or any((root/name).exists() for name in ('body.png','teacher.pdf','deepseek'))):
        raise ValueError('该页已有处理记录，请刷新后核对。')
    for name in ('original.png','original.jpg'):
        path=root/name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError('原件路径异常，请检查资料库。')
    return root,meta


def trash(ident,trashed):
    root,meta=_draft(ident)
    if type(trashed) is not bool or (meta.get('scanTrash') is True)==trashed:
        raise ValueError('未完成扫描的状态已改变，请刷新后核对。')
    eng.set_meta(root,scanTrash=trashed)
    return dict(id=ident)


def _source(root):
    files=eng._original_files(root)
    if not files and (root/'original.png').is_file():
        files=[root/'original.png']
    if len(files)!=1:
        raise ValueError('未找到唯一原件，请打开资料目录核对。已保留原文件。')
    return files[0]


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def _version(root,file):
    paths=dict.fromkeys((root/'page.json',file,root/'original.png',root/'original.jpg'))
    hashes=[(str(p.relative_to(root)),_digest(p)) for p in paths if p.is_file()]
    return hashlib.sha256(repr(hashes).encode()).hexdigest()


def _duplicate(root,image):
    # Compare only equal-sized normalized scans. Do not load other images into
    # memory, preview the contents of deleted exams or guess from page numbers.
    size=image.stat().st_size
    digest=None
    hidden=eng.hidden_pages()
    for other in eng.LIB.iterdir():
        if other==root or other.is_symlink() or other.name in hidden:continue
        path=other/'original.png'
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size!=size:continue
            page=page_health.metadata(other)
            if page['stage']=='new':continue
            digest=digest or _digest(image)
            if _digest(path)==digest:
                return dict(title=page['title'],part=page['part'])
        except page_health.BROKEN:
            continue
    return None


def _destination(meta,params):
    ident=meta['id']
    group=params.get('group') or ident
    part=1
    fields={}
    if group!=ident:
        parent=page_health.metadata(eng.get_root(group))
        if parent['id']!=parent['group'] or parent['stage']=='new':
            raise ValueError('请重新选择要加入的试卷。')
        part=eng.next_part(group)
        fields={k:parent[k] for k in ('title','size','subject')}
    if type(params.get('part')) is not int or params['part']!=part:
        raise ValueError('试卷页数已变化，请重新核对将要加入的页码。')
    return dict(fields,group=group,part=part)


def process(params,*,preview=False):
    root,meta=_draft(params['id'])
    if meta.get('scanTrash'):
        raise ValueError('请先从扫描废纸篓恢复。')
    file=_source(root)
    version=_version(root,file)
    if not preview and version!=params.get('version'):
        raise ValueError('原件已变化，请重新预览。')
    try:
        image=eng.read_input(file)
    except page_health.BROKEN:
        raise ValueError('原图不完整或格式不支持。已保留文件，可打开资料目录核对。') from None
    with image,tempfile.TemporaryDirectory(dir=eng.LIB.parent) as work:
        stage=Path(work)
        image.save(stage/'original.png')
        duplicate=_duplicate(root,stage/'original.png')
        if preview:
            data=io.BytesIO()
            eng.preview(image,data)
            return dict(version=version,duplicate=duplicate,dimensions=list(image.size),
                        image='data:image/jpeg;base64,'+base64.b64encode(data.getvalue()).decode())
        if duplicate and params.get('allowDuplicate') is not True:
            raise ValueError('已找到相同原图，请确认是否仍要恢复。')
        fields=_destination(meta,params)
        eng.preview(image,stage/'original.jpg')
        with page_tx.LOCK:
            if _source(root)!=file or _version(root,file)!=version or _draft(meta['id'])[1]!=meta:
                raise ValueError('恢复期间资料已变化，请重新核对。')
            # A crash can leave partial normalized files. Never replace the
            # original scanner/import bytes. Retain any earlier renditions too.
            names=['original.jpg']
            existing=root/'original.png'
            if file!=existing and (not existing.exists() or _digest(existing)!=_digest(stage/'original.png')):
                names.append('original.png')
            prior=[root/n for n in names if (root/n).exists()]
            if prior:
                folder=eng.LIB.parent/'废纸篓'
                if folder.is_symlink():raise ValueError('废纸篓路径异常。')
                folder.mkdir(exist_ok=True,mode=0o700)
                keep=Path(tempfile.mkdtemp(prefix='扫描恢复前-'+meta['id']+'-',dir=folder))
                for path in prior:
                    shutil.copy2(path,keep/path.name)
                    page_tx.sync(keep/path.name)
                page_tx.sync(keep)
            updated=eng.publish(root,stage,names,stage='local',source='找回的扫描原图',
                                dimensions=list(image.size),angle=0,rect=[0,0,1,1],
                                warning='原图已找回，请框选不含个人信息的正文。',**fields)
            eng.remember_pages([updated])
    return dict(id=meta['id'])
