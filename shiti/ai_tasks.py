"""Page-local paid request receipts. No API keys, prompts, images or response text."""
from hashlib import sha256
import json
import math
import re
import secrets
import time

import page_tx

FILE = 'deepseek/ai-tasks.json'
CHECK = '上次请求的结果未确认，重新发送可能再次计费。请核对页面并确认重试。'
INVALID = '本页 AI 请求记录异常，已停止再次发送。请先核对备份。'


def identity(*parts):
    return sha256(json.dumps(parts,allow_nan=False).encode()).hexdigest()


def read(root):
    path=root/FILE
    try:
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError
        items=json.loads(path.read_bytes())
        if not isinstance(items,list) or any(
                row['kind'] not in ('recognize','match') or row['state'] not in ('unknown','received','done')
                or not re.fullmatch('[a-f0-9]{32}',row['id']) or not re.fullmatch('[a-f0-9]{64}',row['input'])
                for row in items):
            raise ValueError
        return items
    except FileNotFoundError:
        return []
    except (OSError,TypeError,ValueError,KeyError):
        raise RuntimeError(INVALID) from None


def write(root,items):
    from engine import write as replace
    path=root/FILE
    path.parent.mkdir(mode=0o700,exist_ok=True)
    replace(path,items)
    page_tx.sync(path.parent)


def last(items,kind,signature):
    return next((r for r in reversed(items) if r['kind']==kind and r['input']==signature),None)


def retry_id(root,kind,signature):
    # Called only on a cache miss. Even a previously successful job may
    # cost money again if the corresponding response file is no longer usable.
    row=last(read(root),kind,signature)
    return row['id'] if row else None


def check(root,kind,signature,retry):
    required=retry_id(root,kind,signature)
    if required and retry!=required:
        raise ValueError(CHECK)


def measurement(meta):
    usage=meta.get('usage') or {}
    def amount(n):
        return type(n) in (float,int) and 0<=n<1e12 and math.isfinite(n)
    return {k:v for k,v in [('elapsed',meta.get('elapsed'))]+[
        (k,usage.get(k)) for k in ('prompt_tokens','completion_tokens','total_tokens')] if amount(v)}


def submit(root,kind,signature,provider,usage_path):
    from engine import write as replace
    rows=read(root)
    row=dict(id=secrets.token_hex(16),kind=kind,input=signature,started=int(time.time()),state='unknown')
    rows.append(row)
    write(root,rows)  # An interruption anywhere after this point needs explicit consent.
    def record(meta):
        row.update(measurement(meta))
        write(root,rows)
        replace(usage_path,meta)
    return provider(record)


def mark(root,kind,signature,state,meta=None):
    rows=read(root)
    row=last(rows,kind,signature)
    if row and row['state']!=state:
        row.update(measurement(meta or {}),state=state)
        write(root,rows)


def summary(root):
    try:
        rows=read(root)
    except RuntimeError:
        return dict(error=INVALID)
    out={}
    for kind in ('recognize','match'):
        group=[r for r in rows if r['kind']==kind]
        if group:
            details=[measurement(r | {'usage':r}) for r in group]
            out[kind]=dict(count=len(group),state=group[-1]['state'],
                           known=sum('total_tokens' in m for m in details),
                           tokens=sum(m.get('total_tokens',0) for m in details),
                           elapsed=round(sum(m.get('elapsed',0) for m in details),1),
                           timed=sum('elapsed' in m for m in details))
    return out
