"""Hide and restore a whole exam with one atomic archive write."""
from datetime import datetime
from pathlib import Path
import re

import engine as eng
import paper_history


def _ledger(state):
    return state.with_name('.pending-delete.json')


def recover(state):
    """Finish or roll back an interrupted move from version 1.11.1 or earlier."""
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


def delete_paper(state, snapshot, params):
    """Called with the server mutex held and no active scanner or AI job."""
    root = eng.get_root(params.get('id'))
    first = eng.read(root/'page.json')
    group = first['group']
    if (first['stage'] == 'new' or not re.fullmatch('[0-9a-f]{20}', group)
            or params.get('confirm') != group):
        raise ValueError('请先确认要删除的整份试卷。')
    pages = eng.catalog(group)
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

    # No page, attachment or annotation is relocated. The marker covers incomplete
    # captures too, but the user-facing counts include only pages they could see.
    source = next((page for page in pages if page['id'] == group), None)
    if not source or group in snapshot.get('deleted', {}):
        raise ValueError('试卷记录不完整，无法删除。')
    entries = snapshot['data'].get('pages', {})
    marker = dict(ids=sorted(ids), title=source['title'], date=source['date'],
                  subject=source['subject'], deletedAt=datetime.now().astimezone().isoformat(),
                  count=len(visible), wrong=sum(len(entries.get(i, {}).get('boxes', [])) for i in visible))
    deleted = {**snapshot.get('deleted', {}), group: marker}
    return _commit(state, snapshot, deleted, marker['count'])


def restore_paper(state, snapshot, params):
    group = params.get('group')
    deleted = snapshot.get('deleted', {}).copy()
    if not isinstance(group, str) or group not in deleted:
        raise ValueError('未找到已删除的试卷，请刷新后重试。')
    paper_history.hidden_ids(snapshot)
    marker = deleted.pop(group)
    visible = 0
    for ident in marker['ids']:
        page = eng.archived_page(ident)
        if page.get('id') != ident or page.get('group') != group:
            raise ValueError('试卷页与删除记录不一致，无法恢复。')
        visible += page['stage'] != 'new'
    if visible != marker['count']:
        raise ValueError('试卷页数已变化，请检查资料库。')
    return _commit(state, snapshot, deleted, visible)


def _commit(state, snapshot, deleted, count):
    updated = dict(snapshot, rev=snapshot['rev'] + 1, deleted=deleted)
    paper_history.hidden_ids(updated)
    if not deleted:
        del updated['deleted']
    updated.pop('lastSave',None)
    eng.write(state, updated)
    eng.archive_guard.remember(state)
    return dict(rev=updated['rev'], count=count)
