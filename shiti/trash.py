"""Move one complete exam and its own records to a recoverable folder."""
from datetime import datetime
import os
from pathlib import Path
import re
import subprocess
import tempfile

import engine as eng


def _ledger(state):
    return state.with_name('.pending-delete.json')


def recover(state):
    """Under the service lock, finish or undo a batch interrupted by an exit."""
    ledger = _ledger(state)
    if not ledger.exists():
        return
    tx = eng.read(ledger)
    name = tx['folder']
    if not name.startswith('拾题-') or Path(name).name != name:
        raise ValueError('删除记录中的文件夹无效。')
    batch = state.parent/'废纸篓'/name
    if not batch.is_dir() or batch.is_symlink() or batch.parent.is_symlink():
        raise ValueError('未找到待恢复的试卷资料。')
    rev = eng.read(state)['rev'] if state.exists() else 0
    if rev == tx['rev'] + 1:
        # The atomic archive replacement is the commit point.
        ledger.rename(batch/'错题记录.json')
        return
    if rev != tx['rev']:
        raise ValueError('资料版本不符，请检查本机备份。')
    for ident in tx['ids']:
        if not re.fullmatch('[0-9a-f]{20}', ident):
            raise ValueError('删除记录中的试卷编号无效。')
        old, moved = eng.LIB/ident, batch/ident
        if moved.is_dir() and not moved.is_symlink() and not old.exists():
            moved.rename(old)
        if not old.is_dir() or moved.exists():
            raise ValueError('无法安全还原试卷，请检查本机资料。')
    ledger.unlink()
    batch.rmdir()


def _destination(batch):
    # Never put an isolated test library or a custom data folder in Finder's Trash.
    if not os.environ.get('SHITI_HOME') and batch.parent.parent == Path.home()/'Library/Application Support/拾题':
        try:
            subprocess.run(['/usr/bin/trash', str(batch)], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=8)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if not batch.exists():
            return 'system'
    return 'local'


def delete_paper(state, snapshot, params):
    """Called with the server mutex held and no active scanner or AI job."""
    root = eng.get_root(params.get('id'))
    first = eng.read(root/'page.json')
    group = first['group']
    if (first['stage'] == 'new' or not re.fullmatch('[0-9a-f]{20}', group)
            or params.get('confirm') != group):
        raise ValueError('请先确认要删除的整份试卷。')
    pages = [p for p in eng.catalog() if p['group'] == group]
    visible = sorted(p['id'] for p in pages if p['stage'] != 'new')
    if 'ids' in params and sorted(params['ids']) != visible:
        raise ValueError('试卷页数已变化，请重新核对后再删除。')
    ids = {p['id'] for p in pages}
    if root.name not in visible or len(ids) != len(pages):
        raise ValueError('试卷编号不一致，无法删除。')
    for page in pages:
        src = eng.get_root(page['id'])
        if src.is_symlink() or eng.read(src/'page.json') != page:
            raise ValueError('试卷资料不一致，无法删除。')

    data = snapshot['data']
    records = {}
    for field, delim in [('pages', None), ('notes', '/'), ('corrections', ':')]:
        entries = data.get(field, {})
        selected = [k for k in entries if (k.partition(delim)[0] if delim else k) in ids]
        records[field] = {k: entries.pop(k) for k in selected}

    trash = state.parent/'废纸篓'
    if trash.is_symlink() or eng.LIB.parent != state.parent:
        raise ValueError('本机废纸篓位置异常。')
    trash.mkdir(mode=0o700, exist_ok=True)
    title = re.sub(r'[/\\:\x00-\x1f]', '_', first['title'])[:28]
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    batch = Path(tempfile.mkdtemp(prefix=f'拾题-{title}-{stamp}-', dir=trash))
    rev = snapshot['rev']
    try:
        eng.write(_ledger(state), dict(folder=batch.name, ids=sorted(ids), rev=rev, data=records))
        for ident in sorted(ids):
            (eng.LIB/ident).rename(batch/ident)
        eng.write(state, dict(rev=rev+1, data=data))
    except Exception:
        if _ledger(state).exists():
            recover(state)
        else:
            batch.rmdir()
        raise
    _ledger(state).rename(batch/'错题记录.json')
    return dict(rev=rev+1, count=len(ids), destination=_destination(batch))
