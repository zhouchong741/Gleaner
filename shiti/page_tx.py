"""One writer per library. An active undo directory always means roll back."""
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import platform_io as host

ACTIVE = '.pending-pages'
LOCK = threading.RLock()
FILES = {'page.json','teacher.pdf','pdf.png','aligned.png','original.jpg','original.png',
         'preview.jpg','body.png','body-ocr.json','deepseek/review.json',
         'deepseek/prediction.json','deepseek/AI实卷校对.html'}


def sync(path):
    if host.WINDOWS and Path(path).is_dir():
        # CRT _commit cannot flush a directory handle. File data was synced before rename.
        if host.redirected(path):
            raise ValueError('资料目录包含链接。')
        return
    fd = host.open_regular(path, os.O_RDWR if host.WINDOWS else os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def destination(home, name):
    parts = name.split('/',2)
    if (len(parts)!=3 or parts[0]!='papers' or not re.fullmatch('[a-f0-9]{20}',parts[1])
            or parts[2] not in FILES):
        raise ValueError('试卷操作记录异常。')
    dest = home/name
    if (dest.parent.resolve()!=home.resolve()/Path(name).parent
            or dest.is_symlink() or (dest.exists() and not dest.is_file())):
        raise ValueError('试卷文件已改变，请检查资料库。')
    return dest


def link_or_copy(source, target):
    try:
        os.link(source,target)
    except OSError:
        if os.path.lexists(target):
            raise
        shutil.copy2(source,target)
        sync(target)


def finish(home, parents):
    for parent in parents:
        sync(parent)
    # One rename is the commit point. A crash during cleanup is harmless.
    with tempfile.TemporaryDirectory(dir=home) as work:
        os.rename(home/ACTIVE,Path(work)/'done')
        sync(home)


def recover(home):
    with LOCK:
        undo = home/ACTIVE
        if not os.path.lexists(undo):
            return
        manifest = undo/'files.json'
        if undo.is_symlink() or manifest.is_symlink():
            raise ValueError('试卷恢复目录异常。')
        rows = json.loads(manifest.read_bytes())
        if not isinstance(rows,list) or not rows:
            raise ValueError('试卷恢复记录不完整。')
        changes = []
        for i,(name,existed) in enumerate(rows):
            dest = destination(home,name)
            old = undo/str(i)
            if type(existed) is not bool or old.is_symlink() or old.is_file()!=existed:
                raise ValueError('试卷恢复文件不完整。')
            changes.append((dest,old if existed else None))
        # Keep all links until the entire rollback is durable. Replaying an
        # interrupted rollback must work even if half the files were restored.
        with tempfile.TemporaryDirectory(dir=home) as work:
            for dest,old in reversed(changes):
                if old is None:
                    dest.unlink(missing_ok=True)
                elif not dest.exists() or not dest.samefile(old):
                    tmp = Path(work)/old.name
                    link_or_copy(old,tmp)
                    os.replace(tmp,dest)
        finish(home,{p.parent for p,_ in changes})


def commit(home, changes):
    """Publish (destination, staged file or None for removal) as one page set."""
    with LOCK:
        if os.path.lexists(home/ACTIVE):
            raise RuntimeError('上次试卷写入未完成，请退出并重新打开拾题。')
        with tempfile.TemporaryDirectory(dir=home) as work:
            undo = Path(work)/'undo'
            undo.mkdir(mode=0o700)
            rows = []
            for i,(dest,source) in enumerate(changes):
                name = dest.relative_to(home).as_posix()
                destination(home,name)
                if source is not None:
                    sync(source)
                if dest.exists():
                    link_or_copy(dest,undo/str(i))
                rows.append((name,dest.exists()))
            if not rows:
                return
            manifest = undo/'files.json'
            manifest.write_text(json.dumps(rows),encoding='utf-8')
            sync(manifest)
            sync(undo)
            os.rename(undo,home/ACTIVE)
            try:
                sync(home)
                for dest,source in changes:
                    if source is None:
                        dest.unlink(missing_ok=True)
                    else:
                        source.replace(dest)
                finish(home,{p.parent for p,_ in changes})
            except Exception:
                recover(home)
                raise
