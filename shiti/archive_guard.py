"""Small, library-local recovery points. They never replace the active archive."""
from collections import defaultdict
import hashlib
import json
import os
import re
import tempfile

import page_health
import page_tx
import paper_history

HISTORY = '.archive-history'
LIMIT = 5
FIELDS = ('pages','notes','corrections')


def content_digest(value):
    raw=json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def selection_keys(data):
    """Include hidden pages. Logical paper deletion must not erase their contents."""
    keys=set()
    for pid,page in data.get('pages',{}).items():
        for box in page.get('boxes',[]):
            identity=box.get('studyId') or ['legacy',box['key'],box.get('id')]
            keys.add(content_digest(['box',pid,identity]))
        for sid,choices in page.get('printReviews',{}).items():
            for source in choices:
                keys.add(content_digest(['review',pid,sid,source]))
    return sorted(keys)


def receipt_matches(state):
    return ('selectionDigest' not in state or
            state['selectionDigest']==content_digest(selection_keys(state['data'])))


def validate_removals(old,new,edits):
    """A settings, draft or note save cannot remove accepted questions or reviews."""
    if not isinstance(edits,list) or not all(isinstance(x,str) for x in edits):
        raise ValueError('请重新核对本次编辑。')
    allowed=set(edits)
    for pid,before in old.get('pages',{}).items():
        after=new['pages'][pid]
        if before==after:
            continue  # preserve quarantined pages verbatim
        if 'boxes/'+pid not in allowed:
            ids={b.get('studyId') for b in after.get('boxes',[])}
            legacy={(b['key'],b.get('id')) for b in after.get('boxes',[])}
            for b in before.get('boxes',[]):
                if (b['studyId'] not in ids if b.get('studyId') else (b['key'],b.get('id')) not in legacy):
                    raise ValueError('本次保存意外减少了已收录错题，请返回校对后重试。')
        for sid,choices in before.get('printReviews',{}).items():
            for source in choices.keys()-after.get('printReviews',{}).get(sid,{}).keys():
                if f'review/{pid}/{sid}/{source}' not in allowed:
                    raise ValueError('本次保存缺少已有核对记录，请保留编辑并检查题面。')


def check(state):
    if (not isinstance(state,dict) or type(state.get('rev')) is not int or state['rev']<0
            or not isinstance(state.get('data'),dict)
            or any(not isinstance(state['data'].get(k,{}),dict) for k in FIELDS)
            or any(not re.fullmatch('[a-f0-9]{20}',k) for k in state['data'].get('pages',{}))):
        raise ValueError('资料索引不完整，请从本机历史或独立备份恢复。')
    paper_history.hidden_ids(state)
    json.dumps(state,allow_nan=False)
    return state


def load(path):
    if path.is_symlink():
        raise ValueError('资料索引不能是链接。')
    if not path.exists() and not (path.parent/HISTORY).exists():
        return {'rev':0,'data':{}}
    return check(json.loads(path.read_bytes()))


def corrections_by_page(data):
    grouped=defaultdict(set)
    for key in data.get('corrections',{}):
        page,_,question=key.partition(':')
        grouped[page].add(question)
    return grouped


def issues(data):
    for page,entry in data.get('pages',{}).items():
        if not page_health.valid_selections(entry):
            yield 'pages',page
    yield from page_health.invalid_records(data)


def validate_update(old,new):
    # Editing a healthy page must leave quarantined records intact. A removed
    # selection has an empty boxes list, never a missing page or erased notes.
    for field in FIELDS:
        if old.get(field,{}).keys() - new[field].keys():
            raise ValueError('本次保存缺少已有记录，请保留当前编辑并核对资料库。')
    for field,key in issues(new):
        if key not in old.get(field,{}) or old[field][key]!=new[field][key]:
            raise ValueError('选框、笔记或校对记录异常，本次修改未写入。')
    # Existing notes may legitimately be orphaned after a selection was
    # removed. Only a newly created study note must have a current owner.
    owners={}
    for key in new['notes'].keys()-old.get('notes',{}).keys():
        page,sep,study=key.partition('/@study/')
        if not sep:continue
        if page not in owners:
            record=new['pages'].get(page,{})
            owners[page]={b.get('studyId') for field in ('boxes','draft') for b in record.get(field) or []}
        if study not in owners[page]:
            raise ValueError('新笔记与错题记录不一致，本次修改未写入。')


def _files(home):
    folder=home/HISTORY
    if folder.is_symlink():
        raise ValueError('本机索引历史目录异常。')
    if not folder.is_dir():
        return []
    return sorted((p for p in folder.iterdir() if re.fullmatch(r'[a-f0-9]{64}[.]json',p.name)
                   and not p.is_symlink() and p.is_file()),key=lambda p:p.stat().st_mtime_ns,reverse=True)


def remember(path):
    """Only rotate checked snapshots. A failure here cannot undo a committed save."""
    try:
        if not path.is_file() or path.is_symlink():
            return True
        raw=path.read_bytes()
        state=check(json.loads(raw))
        if any(issues(state['data'])) or not receipt_matches(state):
            return False
        folder=path.parent/HISTORY
        folder.mkdir(mode=0o700,exist_ok=True)
        if folder.is_symlink() or not folder.is_dir():
            return False
        dest=folder/(hashlib.sha256(raw).hexdigest()+'.json')
        if not dest.is_symlink() and dest.is_file() and dest.read_bytes()==raw:
            return True
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            file=os.path.join(tmp,'archive')
            with open(file,'xb') as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(file,dest)
            page_tx.sync(folder)
        # Never delete unrecognized files or follow links during rotation.
        for p in _files(path.parent)[LIMIT:]:
            if p!=dest and hashlib.sha256(p.read_bytes()).hexdigest()==p.stem:
                p.unlink()
        return True
    except page_health.BROKEN:
        return False


def snapshots(home):
    for path in _files(home):
        try:
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=path.stem:
                continue
            state=check(json.loads(raw))
            data=state['data']
            if any(issues(data)) or not receipt_matches(state):
                continue
            hidden=paper_history.hidden_ids(state)
            count=sum(len(p.get('boxes',[])) for k,p in data.get('pages',{}).items() if k not in hidden)
            yield dict(id=path.stem,rev=state['rev'],time=int(path.stat().st_mtime*1000),wrong=count),raw
        except page_health.BROKEN:
            continue
