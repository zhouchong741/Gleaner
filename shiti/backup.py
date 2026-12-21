"""Desktop-only snapshot scheduling. No session tokens, keys or tools enter a backup."""
import platform_io as host
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time

import backup_compact
from backup_repo import Repository
from cloud_account import CloudRepository, EXPIRED, Unauthorized, check_session
import page_health
import archive_guard
import paper_history

DELAY = 300
RESTORE_ROOT = host.LOCAL/'Backups/Restored' if host.WINDOWS else Path.home()/'Library/Application Support/拾题备份/恢复'
STATE_ROOT = host.LOCAL/'Backups/Libraries' if host.WINDOWS else Path.home()/'.local/share/gleaner/libraries'
PRIMARY = Path.home()/'.config/gleaner/primary-library'
PREFIX = 'gleaner-snapshot-'
SESSION_LIMIT = 4096  # Same maximum as the native Keychain channel.
INVALID = '资料库不完整或含链接，请检查资料后重试。'
ROLLBACK = '校对记录比上次备份少或版本已回退，请核对资料库。'
CHANGED = '索引内容异常或缺少错题、核对记录，请先通过本机历史核对。'


def _read(file):
    try:
        value = json.loads(file.read_bytes())
        if isinstance(value, dict):
            return value
    except (OSError, ValueError):
        pass
    return {}


def _write(file, value):
    with tempfile.NamedTemporaryFile(dir=file.parent, delete=False) as tmp:
        tmp.write(json.dumps(value, ensure_ascii=False).encode())
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, file)


def _safe_dir(path):
    host.private_directory(path)
    if path.resolve() != path or not host.private(path):
        raise RuntimeError('请检查本机备份目录权限。')


def _device_id(root):
    """Persist one random local identifier, independent of the login or library."""
    if host.WINDOWS and root == STATE_ROOT:
        _safe_dir(root.parent)
    host.private_directory(root)
    if root.resolve() != root or not host.private(root, writable_only=True):
        raise RuntimeError('请检查本机备份目录权限。')
    marker = root/'.device-id'
    if not os.path.lexists(marker):
        # Publish only complete bytes. Concurrent first launches must agree.
        tmp = tempfile.NamedTemporaryFile(dir=root, delete=False)
        try:
            with tmp:
                tmp.write(secrets.token_hex(16).encode())
                tmp.flush()
                os.fsync(tmp.fileno())
            try:
                os.link(tmp.name, marker)
            except FileExistsError:
                pass
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    fd = host.open_regular(marker, os.O_RDONLY | getattr(os,'O_NONBLOCK',0))
    try:
        info = os.fstat(fd)
        if stat.S_ISREG(info.st_mode) and host.private(marker):
            value = os.read(fd, 33)
            if re.fullmatch(b'[a-f0-9]{32}', value):
                return value.decode('ascii')
    finally:
        os.close(fd)
    raise RuntimeError('本机备份标识无效，请检查备份配置。')


def _account_state(root, username, folder):
    scope = b'\0'.join((username.encode(), _device_id(root).encode(), os.fsencode(folder)))
    return root/hashlib.sha256(scope).hexdigest()[:32]


def _account_library(state, result):
    # Only the explicitly migrated device has a verified untagged snapshot.
    last = result.get('last')
    if (isinstance(last, dict) and last.get('library') == '' and isinstance(last.get('id'), str)
            and re.fullmatch('[a-f0-9]{64}', last['id'])):
        return ''
    return state.name


def _entries(folder):
    for item in sorted(folder.iterdir()):
        info = item.lstat()
        if host.redirected(item):
            raise RuntimeError(INVALID)
        if stat.S_ISDIR(info.st_mode):
            yield from _entries(item)
        elif not stat.S_ISREG(info.st_mode):
            raise RuntimeError(INVALID)
        yield item, info


def fingerprint(folder, *, allow_new=False, verify=True, previous=None, verified=None):
    """Identify on-disk changes, including those left after an interrupted process."""
    if (folder.is_symlink() or not folder.is_dir() or os.path.lexists(folder/'.pending-delete.json')
            or os.path.lexists(folder/'.pending-pages') or not (folder/'papers').is_dir()):
        raise RuntimeError(INVALID)
    digest = hashlib.sha256()
    archive = folder/'archive.json'
    for name in ('archive.json', 'papers', '废纸篓'):
        item = folder/name
        if not os.path.lexists(item):
            if name == '废纸篓' or (allow_new and item == archive):
                continue
            raise RuntimeError(INVALID)
        info = item.lstat()
        if host.redirected(item):
            raise RuntimeError(INVALID)
        if item == archive:
            if not stat.S_ISREG(info.st_mode):
                raise RuntimeError(INVALID)
        elif not stat.S_ISDIR(info.st_mode):
            raise RuntimeError(INVALID)
        digest.update(repr((name, info.st_size, info.st_mtime_ns, info.st_ctime_ns)).encode())
        if item != archive:
            for child, meta in _entries(item):
                digest.update(repr((str(child.relative_to(folder)), meta.st_size,
                                    meta.st_mtime_ns, meta.st_ctime_ns)).encode())
    deleted = {}
    data = {}
    if archive.exists():
        state = _read(archive)
        data = state.get('data')
        try:
            archive_guard.check(state)
            if verify and any(page_health.invalid_records(data)):
                raise ValueError
        except page_health.BROKEN:
            raise RuntimeError(INVALID) from None
        # Unrecognized scans can have no entry in data.pages. Their original
        # directories are still required for a recoverable deletion history.
        deleted = {key: group for group, record in state.get('deleted', {}).items() for key in record['ids']}
        for key in data.get('pages', {}).keys() | deleted.keys():
            if not re.fullmatch('[0-9a-f]{20}', key) or not (folder/'papers'/key/'page.json').is_file():
                raise RuntimeError(INVALID)
    checked,documents = {},{}
    corrections=archive_guard.corrections_by_page(data)
    for root in (folder/'papers').iterdir():
        if not root.is_dir():
            continue
        page = root/'page.json'
        meta = _read(page)
        if not re.fullmatch('[0-9a-f]{20}', page.parent.name) or meta.get('id') != page.parent.name:
            raise RuntimeError(INVALID)
        if meta['id'] in deleted and deleted[meta['id']] != meta.get('group'):
            raise RuntimeError(INVALID)
        if meta.get('stage') not in ('new','local','prepared','ready'):
            raise RuntimeError(INVALID)
        if meta['stage'] != 'new' and not (root/'original.png').is_file():
            raise RuntimeError(INVALID)
        if meta.get('stage') == 'ready':
            for leaf in ('body.png', 'preview.jpg', 'deepseek/AI实卷校对.html', 'deepseek/review.json'):
                if not (page.parent/leaf).is_file():
                    raise RuntimeError(INVALID)
        if verify:
            try:
                entry = data.get('pages',{}).get(meta['id'])
                if meta['id'] in data.get('pages',{}) and not page_health.valid_selections(entry):
                    raise ValueError
                info = page_health.verify_page(root,(previous or {}).get(meta['id']),documents)
                if (meta['stage']=='ready' and not page_health.valid_page_record(
                        entry,info['height'],info['questions'],corrections[meta['id']])):
                    raise ValueError
                if info:
                    checked[meta['id']] = info
            except page_health.BROKEN as exc:
                raise RuntimeError(INVALID) from exc
    if verify:
        page_health.check_originals(documents)
        if archive.exists() and not archive_guard.receipt_matches(state):
            raise RuntimeError(CHANGED)
    if verify and previous and not previous.keys()<=checked.keys():
        raise RuntimeError(INVALID)
    if verified is not None:
        verified.update(checked)
    return digest.hexdigest()


def prepare(folder, stage, original):
    """Called with the application mutex held and no scanner or AI job in flight."""
    if (folder/'archive.json').is_file():
        shutil.copy2(folder/'archive.json', stage/'archive.json', follow_symlinks=False)
    else:
        _write(stage/'archive.json', dict(rev=0, data={}))
    for name in ('papers', '废纸篓'):
        if (folder/name).is_dir():
            shutil.copytree(folder/name, stage/name, symlinks=True)
    fingerprint(stage, verify=False)
    if fingerprint(folder, allow_new=True, verify=False) != original:
        raise RuntimeError('复制期间资料发生变化，请重新备份。')


def checked_index(archive, verified, previous, task):
    data = archive['data']
    stamp = archive_guard.content_digest(archive)
    selections = archive_guard.selection_keys(data)
    approved = archive.get('selectionDigest')
    if (approved is not None and approved != archive_guard.content_digest(selections)
            or approved is None and not set(selections).issuperset(previous.get('selectionKeys', []))):
        raise RuntimeError(CHANGED)
    if previous.get('records', {}).get('rev') == archive['rev']:
        anchors = [previous['archiveDigest']] if previous.get('archiveDigest') else task.get('legacyDigests', [])
        if any(old != stamp for old in anchors):
            raise RuntimeError(CHANGED)
    hidden = paper_history.hidden_ids(archive)
    pages = {pid:row for pid,row in verified.items() if pid not in hidden and not row.get('unfinished')}
    entries = [data.get('pages', {}).get(pid, {}) for pid in pages]
    summary = dict(papers=len({row['group'] for row in pages.values()}), pages=len(pages),
                   boxes=sum(len(p.get('boxes', [])) for p in entries),
                   reviews=sum(len(v) for p in entries for v in p.get('printReviews', {}).values()),
                   attachments=sum('pdfSha' in v for v in pages.values()))
    return dict(archiveDigest=stamp, selectionKeys=selections, summary=summary)


def transfer(state, ticket, repo):
    """A child owns only its private copy. Serialize even across quit / relaunch."""
    stage = state/(PREFIX+ticket)
    try:
        with (state/'transfer.lock').open('a') as lock:
            host.exclusive(lock, wait=True)
            task = _read(state/'pending.json')
            if task.get('ticket') != ticket:  # superseded by a newer complete local copy
                return
            result = _read(state/'result.json')
            result.update(ticket=ticket, error='', warning='')
            try:
                # Content checks run in this independent process, before *any*
                # network operation. Reuse only byte-identical validated pages.
                verified = {}
                before = fingerprint(stage,previous=result.get('verified'),verified=verified)
                # The archive revision and saved records survive logical deletion.
                # A missing archive can otherwise look like a valid empty library.
                archive = _read(stage/'archive.json')
                records = dict(rev=archive['rev'],**{
                    k:len(archive['data'].get(k,{})) for k in archive_guard.FIELDS})
                # These keys survive logical deletion and studyId migration.
                # Equal counts alone cannot detect a lost or reassigned note.
                keys={hashlib.sha256(json.dumps([field,k]).encode()).hexdigest()
                      for field in archive_guard.FIELDS for k in archive['data'].get(field,{})}
                if (any(records[k]<n for k,n in result.get('records',{}).items())
                        or not keys.issuperset(result.get('recordKeys',[]))):
                    raise RuntimeError(ROLLBACK)
                index = checked_index(archive, verified, result, task)
                if before != fingerprint(stage,verify=False):
                    raise RuntimeError(INVALID)
                packed = backup_compact.pack(stage)
                snapshot = repo.backup(stage)
                if packed != backup_compact.inventory(stage):
                    raise RuntimeError(INVALID)
                result.update(signature=task['signature'], last=snapshot, verified=verified,
                              records=records,recordKeys=sorted(keys), **index)
                try:
                    repo.retain(snapshot['id'])
                except Exception:
                    result['warning'] = '备份已完成，旧备份清理未确认。可重新上传以重试。'
            except Unauthorized:
                result['error'] = EXPIRED
            except Exception as exc:
                result['error'] = (str(exc)+' 未清理原备份。' if isinstance(exc,page_health.OriginalError) or str(exc) in (INVALID,ROLLBACK,CHANGED) else
                                   '备份未完成，请检查网络、远端空间和本机备份配置。')
            result['finished'] = time.time()
            _write(state/'result.json', result)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _session_payload(session):
    payload = json.dumps(check_session(session), ensure_ascii=False, separators=(',', ':')).encode()
    if len(payload) > SESSION_LIMIT:
        raise ValueError('无效的云端会话。')
    return payload


def _launch(state, ticket, library, session=None):
    # Do not inherit the key socket, current library lock, or the app's stdin/out.
    env = host.worker_env()
    args = [sys.executable, '-s', '-E', '-B', '-X', 'utf8', str(Path(__file__).resolve()), state.name, ticket, library]
    payload = None
    if session is not None:
        payload = _session_payload(session)
        args.append('--cloud')
    proc = subprocess.Popen(args, cwd=state, env=env, start_new_session=not host.WINDOWS,
                            creationflags=subprocess.CREATE_NO_WINDOW if host.WINDOWS else 0,
                            stdin=subprocess.PIPE if payload else subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if payload:
        # Close the anonymous pipe immediately. The worker can outlive the app.
        try:
            with proc.stdin as stream:
                stream.write(payload)
        except OSError:
            proc.kill()
            proc.wait()
            raise RuntimeError('无法启动云端备份。') from None
    return proc


def restore_copy(repo, snapshot_id, root):
    _safe_dir(root.parent)
    _safe_dir(root)
    key = secrets.token_hex(16)
    target = root/key
    with tempfile.TemporaryDirectory(dir=root, prefix='.restoring-') as work:
        stage = Path(work)/'data'
        stage.mkdir(mode=0o700)
        repo.restore(snapshot_id, stage)
        if set(p.name for p in stage.iterdir()) - {'papers', 'archive.json', '废纸篓', backup_compact.MANIFEST}:
            raise RuntimeError(INVALID)
        backup_compact.expand(stage)
        fingerprint(stage)
        if os.path.lexists(target):
            raise RuntimeError('恢复目录已存在，已停止本次恢复。')
        stage.rename(target)
    return dict(key=key, path=str(target), id=snapshot_id)


def restore_history(folder, ident, root):
    """Combine a local index with a private copy of the current paper files."""
    raw=next((raw for item,raw in archive_guard.snapshots(folder) if item['id']==ident),None)
    if raw is None:
        raise ValueError('未找到可用的索引版本，请重新查看本机历史。')
    if folder.resolve() in root.resolve().parents or folder.resolve()==root.resolve():
        raise ValueError('恢复目录必须位于当前资料库以外。')
    _safe_dir(root.parent)
    _safe_dir(root)
    key=secrets.token_hex(16)
    target=root/key
    with tempfile.TemporaryDirectory(dir=root,prefix='.restoring-') as work:
        stage=Path(work)/'data'
        stage.mkdir(mode=0o700)
        (stage/'archive.json').write_bytes(raw)
        for name in ('papers','废纸篓'):
            source=folder/name
            if source.is_symlink():
                raise RuntimeError(INVALID)
            if source.is_dir():
                shutil.copytree(source,stage/name,symlinks=True)
        fingerprint(stage)
        if os.path.lexists(target):
            raise RuntimeError('恢复目录已存在，请重试。')
        stage.rename(target)
    return dict(key=key,path=str(target))


def unavailable():
    return dict(configured=False, enabled=False, dirty=False, phase='idle', message='',
                error='', nextAt=0, last=None, snapshots=None, restored=None)


class Backups:
    """All state transitions run under the service mutex. Network calls never do."""
    def __init__(self, folder, mutex, *, strict=True, root=STATE_ROOT, primary=PRIMARY,
                 restore_root=RESTORE_ROOT, factory=Repository, launch=_launch, clock=time.time, session=None):
        self.folder, self.mutex, self.strict = folder, mutex, strict
        self.restore_root, self.launch, self.clock = restore_root, launch, clock
        self.session = self.consent = None
        if session is not None:
            self.session = check_session(session).copy()
            self.consent = hashlib.sha256(session['id'].encode()).hexdigest()
            self.state = _account_state(root, self.session['username'], folder)
            _safe_dir(self.state)
            result = _read(self.state/'result.json')
            self.library = _account_library(self.state, result)
            self.repo = CloudRepository(self.library, self.session)
        else:
            identity = hashlib.sha256(os.fsencode(folder)).hexdigest()[:32]
            self.state = root/identity
            self.library = '' if primary.is_file() and primary.read_text().strip() == str(folder) else identity
            self.repo = factory(self.library)
        self.phase, self.error, self.message = 'idle', '', ''
        self.snapshots = self.restored = self.last = self.summary = None
        self.processes = []
        self.ticket, self.next_at, self.dirty = None, 0, False
        self.enabled = False
        self.ready = self.repo.configured()
        if not self.ready:
            return
        if session is None:
            _safe_dir(self.state)
            result = _read(self.state/'result.json')
        # Legacy enabled flags predate explicit consent to automatic uploads.
        pref = _read(self.state/'settings.json')
        self.enabled = (pref.get('enabled') is True and pref.get('confirmed') is True
                        and (self.consent is None or pref.get('consent') == self.consent))
        self.last = result.get('last')
        self.summary = result.get('summary')
        self.error = result.get('error', '')
        self.message = result.get('warning', '')
        self.ticket = result.get('ticket')
        try:
            self.signature = fingerprint(folder, allow_new=not strict, verify=False)
        except (OSError, RuntimeError):
            self.signature = None
            self.error = INVALID
        if self.error or self.signature != result.get('signature') or not self.signature:
            if (folder/'archive.json').exists() or any((folder/'papers').iterdir()):
                self.dirty = True
                self.next_at = self.clock()+DELAY
        # Reopening a window should not lose the location of a verified restore.
        restored = _read(self.state/'restore.json')
        key = restored.get('key')
        if isinstance(key, str) and re.fullmatch('[a-f0-9]{32}', key):
            target = self.restore_root/key
            if (target/'archive.json').is_file() and not target.is_symlink():
                self.restored = dict(key=key, path=str(target), id=restored.get('id'))
        self.refresh()

    def changed(self):
        if not self.ready:
            return
        self.signature = None
        self.dirty = True
        self.next_at = self.clock()+DELAY

    def refresh(self):
        if not self.ready:
            return
        self.processes = [p for p in self.processes if p.poll() is None]
        pending = _read(self.state/'pending.json')
        result = _read(self.state/'result.json')
        ticket = pending.get('ticket')
        if not ticket or self.ticket == ticket:
            return
        if ticket != result.get('ticket'):
            try:
                pid = pending.get('pid')
                if type(pid) is int and pid > 1 and self.clock()-pending['started'] < 4200:
                    host.require_process(pid)
                    self.phase = 'backup'
                    self.message = '正在加密备份…'
                    return
            except ProcessLookupError:
                # A killed uploader cannot run its finally block. Never remove
                # a directory named by an unchecked field or a live worker.
                if isinstance(ticket, str) and re.fullmatch('[0-9a-f]{32}', ticket):
                    stage = self.state/(PREFIX+ticket)
                    if not stage.is_symlink():
                        shutil.rmtree(stage, ignore_errors=True)
            except (OSError, KeyError, TypeError):
                pass
            self.error = '上次上传中断，资料仍在本机。'
        else:
            self.last = result.get('last')
            self.summary = result.get('summary')
            self.error = result.get('error', '')
            self.message = result.get('warning') or ('' if self.error else '备份已完成')
            if not self.error and result.get('signature') == self.signature and self.signature:
                self.dirty = False
            self.snapshots = None
        self.ticket, self.phase = ticket, 'idle'
        if self.error:
            self.message = ''
            self.dirty = True
            self.next_at = self.clock()+DELAY

    def status(self):
        self.refresh()
        return dict(configured=self.ready, enabled=self.enabled, phase=self.phase, message=self.message,
                    dirty=self.dirty, error=self.error, last=self.last, snapshots=self.snapshots,
                    nextAt=int(self.next_at*1000) if self.dirty and self.enabled else 0,
                    restored=self.restored, summary=self.summary)

    def upload(self, manual=False):
        signature = fingerprint(self.folder, allow_new=not self.strict, verify=False)
        self.signature = signature
        if not manual:
            if self.phase == 'backup' and _read(self.state/'pending.json').get('signature') == signature:
                return
            prior = _read(self.state/'result.json')
            if (self.phase != 'backup' and not prior.get('error')
                    and prior.get('signature') == signature):
                self.dirty = False
                return
        ticket = secrets.token_hex(16)
        stage = self.state/(PREFIX+ticket)
        stage.mkdir(mode=0o700)
        try:
            prepare(self.folder, stage, signature)
            task = dict(ticket=ticket, signature=signature, started=self.clock())
            prior = _read(self.state/'result.json')
            if prior.get('records') and not prior.get('archiveDigest'):
                # Older clients saved only counts. Use a matching local recovery
                # point when available, without editing the original archive.
                rev = prior['records'].get('rev')
                task['legacyDigests'] = [archive_guard.content_digest(json.loads(raw))
                                         for row,raw in archive_guard.snapshots(self.folder) if row['rev']==rev]
            pending = self.state/'pending.json'
            _write(pending, task)
            if self.session is None:
                proc = self.launch(self.state, ticket, self.library)
            else:
                proc = self.launch(self.state, ticket, self.library, self.session)
        except Exception:
            shutil.rmtree(stage, ignore_errors=True)
            raise
        self.processes.append(proc)
        self.phase, self.error, self.message = 'backup', '', '正在加密备份…'
        _write(pending, dict(**task, pid=proc.pid))

    def tick(self, *, exiting=False):
        self.refresh()
        if not self.enabled or not self.dirty:
            return
        if not exiting and (self.phase != 'idle' or self.clock() < self.next_at):
            return
        try:
            self.upload()
        except Exception:
            self.error = '未能创建本机快照，请检查资料完整性、磁盘空间与权限。'
            self.next_at = self.clock()+DELAY

    def action(self, op, params):
        self.refresh()
        if not self.ready:
            raise RuntimeError('这台 Mac 尚未配置备份。')
        if not isinstance(params, dict):
            raise ValueError('备份参数无效。')
        if op == 'backupToggle' and type(params.get('enabled')) is bool:
            value = params['enabled']
            if value and params.get('confirmed') is not True:
                raise ValueError('请先确认开启自动云端备份。')
            pref = dict(enabled=value, confirmed=value)
            if value and self.consent is not None:
                pref['consent'] = self.consent
            _write(self.state/'settings.json', pref)
            self.enabled = value
            if self.dirty and value:
                self.next_at = self.clock()+DELAY
        elif self.phase != 'idle':
            raise RuntimeError('备份任务正在进行，请稍候。')
        elif op == 'backupNow':
            if params.get('confirmed') is not True:
                raise ValueError('请先确认上传到云端。')
            try:
                self.upload(manual=True)
            except Exception:
                self.changed()
                raise
        elif op in ('backupHistory', 'backupRestore'):
            ident = params.get('id')
            restoring = op == 'backupRestore'
            if restoring and (not isinstance(ident, str) or not re.fullmatch('[a-f0-9]{64}', ident)
                              or not any(row['id'] == ident for row in self.snapshots or [])):
                raise ValueError('请刷新备份历史后重新选择。')
            self.phase = 'restore' if restoring else 'history'
            self.message = '正在恢复并校验…' if restoring else '正在读取最新备份…'
            self.error = ''
            if restoring:
                self.restored = None
            else:
                self.snapshots = None
            threading.Thread(target=self._remote, args=(ident if restoring else None,),
                             daemon=not restoring).start()
        else:
            raise ValueError('备份参数无效。')
        return self.status()

    def _remote(self, ident):
        try:
            if ident:
                restored = restore_copy(self.repo, ident, self.restore_root)
                with self.mutex:
                    self.restored = restored
                    _write(self.state/'restore.json', dict(id=ident, key=restored['key']))
                    self.message = '已校验恢复副本，原资料库已保留。'
            else:
                # Snapshots are newest first. An incomplete cleanup must not
                # present older versions as the current recovery point.
                latest = {}
                for row in self.repo.snapshots():
                    latest.setdefault(row['library'], row)
                rows = list(latest.values())
                with self.mutex:
                    self.snapshots = [dict(row, source='当前资料库' if row['library'] == self.library
                                           else '其他资料库') for row in rows]
                    self.last = next((row for row in rows if row['library'] == self.library), None)
                    result = _read(self.state/'result.json')
                    self.summary = result.get('summary') if self.last and self.last['id']==(result.get('last') or {}).get('id') else None
                    self.message = '' if rows else '还没有云端快照。'
        except Exception as exc:
            with self.mutex:
                self.error = str(exc) if isinstance(exc, RuntimeError) else '备份操作失败，请检查网络或磁盘空间。'
                self.message = ''
        finally:
            with self.mutex:
                self.phase = 'idle'


def _worker(args, stream):
    cloud = len(args) == 4 and args[3] == '--cloud'
    if not cloud and len(args) != 3:
        return 2
    identity, ticket, library = args[:3]
    if (not re.fullmatch('[0-9a-f]{32}', identity) or not re.fullmatch('[0-9a-f]{32}', ticket)
            or library not in ('', identity)):
        return 2
    if cloud:
        try:
            payload = stream.read(SESSION_LIMIT + 1)
            if len(payload) > SESSION_LIMIT:
                return 2
            repo = CloudRepository(library, json.loads(payload))
            state = STATE_ROOT/identity
            if library != _account_library(state, _read(state/'result.json')):
                return 2
        except (ValueError, RecursionError, RuntimeError, OSError):
            return 2
    else:
        repo = Repository(library)
    transfer(STATE_ROOT/identity, ticket, repo)
    return 0


if __name__ == '__main__':
    os.umask(0o077)
    sys.exit(_worker(sys.argv[1:], sys.stdin.buffer))
