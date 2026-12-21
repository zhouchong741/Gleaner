"""Assemble a relocatable Windows runtime from the managed CPython and locked venv only."""
from pathlib import Path
import hashlib
import stat
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = ROOT/'windows'
MANIFEST = ROOT/'shiti/launcher/resources.txt'


def payload(dest):
    resources=MANIFEST.read_text(encoding='utf8').splitlines()
    resources.extend('windows/workers/'+name+'.py' for name in
                     ('storage','documents','ocr','twain_capture','mock_capture'))
    for relative in resources:
        source=ROOT/relative
        if (not source.resolve().is_relative_to(ROOT) or source.is_symlink() or
                relative.split('/')[0] not in ('shiti','ai','demo','windows','index.html')):
            raise ValueError(relative)
        target=dest/relative
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(source,target)


def runtime(dest):
    base=Path(sys.base_prefix)
    if Path(sys.prefix).resolve()!=(WINDOWS/'.venv').resolve() or sys.platform!='win32':
        raise RuntimeError('Run windows/setup.ps1 first.')
    dest.mkdir()
    for file in [base/'python.exe', *base.glob('*.dll'), *base.glob('LICENSE*')]:
        shutil.copyfile(file,dest/file.name)
    skip=shutil.ignore_patterns('__pycache__','*.pyc','site-packages','idlelib','turtledemo','test','ensurepip')
    for name in ['Lib','DLLs']:
        shutil.copytree(base/name,dest/name,ignore=skip)
    site=Path(sys.prefix)/'Lib/site-packages'
    shutil.copytree(site,dest/'Lib/site-packages',ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.pyc.*'))
    # No pip, external Python home or user site is needed at runtime.
    if not (dest/'python312.dll').exists():
        raise RuntimeError('Expected 64-bit CPython 3.12')


def fingerprint(folder):
    # Never package or delete a build directory containing an added library, export or link.
    digest = hashlib.sha256()
    def visit(path):
        info = path.lstat()
        if path.is_symlink() or getattr(info,'st_file_attributes',0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Unexpected link in build output')
        if path == folder/'.gleaner-build':
            if not stat.S_ISREG(info.st_mode):
                raise ValueError()
            return
        digest.update(path.relative_to(folder).as_posix().encode('utf8') + b'\0')
        if stat.S_ISDIR(info.st_mode):
            for child in sorted(path.iterdir()):
                visit(child)
        elif stat.S_ISREG(info.st_mode):
            with path.open('rb') as f:
                digest.update(hashlib.file_digest(f,'sha256').digest())
        else:
            raise ValueError()
    visit(folder)
    return digest.hexdigest()


def verify(folder):
    actual = fingerprint(folder)
    if (folder/'.gleaner-build').read_text(encoding='ascii') != actual:
        raise ValueError('Unexpected files in build directory. Move it aside and build again.')


if __name__=='__main__':
    if sys.argv[1]=='--verify':
        verify(Path(sys.argv[2]))
        sys.exit(0)
    out=Path(sys.argv[1]).resolve()
    if out.parent!=(ROOT/'output').resolve() or not out.name.startswith('win-build-'):
        raise ValueError()
    paper=out/'Paper'
    payload(paper)
    shutil.copyfile(WINDOWS/'.tools/restic_0.20.0_windows_amd64.exe',paper/'bin/restic.exe')
    shutil.copyfile(ROOT/'shiti/launcher/restic-LICENSE',paper/'bin/restic-LICENSE')
    runtime(out/'runtime')
    (out/'.gleaner-build').write_text(fingerprint(out),encoding='ascii')
