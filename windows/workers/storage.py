"""Native folder picker paths only. No user supplied paths come from the web API."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'shiti'))
import platform_io as host

ITEMS=('archive.json','papers','废纸篓','.archive-history','未同步编辑')


def plain(path):
    if not path.is_absolute() or any(host.redirected(p) for p in (path,*path.parents)):
        raise ValueError()
    if not path.is_dir():
        raise ValueError()


def tree(path):
    if host.redirected(path):
        raise ValueError()
    if path.is_dir():
        for child in path.iterdir():
            tree(child)
    elif not stat.S_ISREG(path.stat().st_mode):
        raise ValueError()


def check(root, launching=False):
    plain(root)
    tree(root)
    if not (root/'papers').is_dir():
        raise ValueError()
    try:
        archive=json.loads((root/'archive.json').read_bytes())
        if not isinstance(archive,dict) or type(archive.get('rev')) is not int or not isinstance(archive.get('data'),dict):
            raise ValueError()
    except (ValueError,FileNotFoundError):
        if not launching or not (root/'.archive-history').is_dir():
            raise


def destination(source,target):
    plain(source)
    plain(target.parent)
    if target.resolve().is_relative_to(source.resolve()) or os.path.lexists(target):
        raise ValueError()


def checked_copy(source,dest):
    shutil.copyfile(source,dest)
    with open(source,'rb') as a, open(dest,'rb') as b:
        if hashlib.file_digest(a,'sha256').digest()!=hashlib.file_digest(b,'sha256').digest():
            raise ValueError()


def migrate(source,target):
    destination(source,target)
    with open(source/'service.lock','a',opener=host.open_regular) as lock:
        host.exclusive(lock)
        if any((source/p).exists() for p in ('.pending-pages','.pending-delete.json')):
            raise ValueError()
        tree(source)
        with tempfile.TemporaryDirectory(dir=target.parent,prefix='.shiti-migrate-') as tmp:
            stage=Path(tmp)/'data'
            stage.mkdir()
            for name in ITEMS:
                src=source/name
                if src.is_dir():
                    shutil.copytree(src,stage/name,copy_function=checked_copy)
                elif src.is_file():
                    checked_copy(src,stage/name)
                elif name=='archive.json':
                    (stage/name).write_bytes(b'{"rev":0,"data":{}}')
            check(stage)
            destination(source,target)
            stage.rename(target)  # Windows fails if target was created concurrently.


if __name__=='__main__':
    op,*paths=sys.argv[1:]
    if op=='check': check(Path(paths[0]))
    elif op=='launch': check(Path(paths[0]),True)
    elif op=='destination': destination(*map(Path,paths))
    elif op=='copy': migrate(*map(Path,paths))
    else: sys.exit(64)
