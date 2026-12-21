"""Encrypted Restic snapshots. The desktop config and credentials stay outside Git."""
from datetime import datetime
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import platform_io as host
import re
import shlex
import signal
import stat
import subprocess

from backup_compact import MANIFEST

# Existing clients filter on this wire identifier. Device isolation is the library tag.
_HOST = 'gleaner-mac'
_TAG = 'gleaner'
_GROUP = ('--group-by', 'host,tags')
_BAD_REPLY = '无法核对远端备份记录，请稍后刷新。'


def _timestamp(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None:
        raise ValueError
    return stamp


def _snapshot(item):
    """Strictly scope application-owned snapshots, including pre-UI backups."""
    if not isinstance(item, dict) or item.get('hostname') != _HOST:
        return None
    tags = item.get('tags')
    if not isinstance(tags, list) or _TAG not in tags:
        return None
    library = ''
    if len(tags) == 2:
        extra = next((t for t in tags if t != _TAG), None)
        if not isinstance(extra, str) or not re.fullmatch('library-[a-f0-9]{32}', extra):
            return None
        library = extra[8:]
    elif len(tags) != 1:
        return None
    paths = item.get('paths')
    if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
        return None
    # Snapshot metadata uses the producer's paths, never local destinations.
    if not paths:
        return None
    flavor = PureWindowsPath if re.match(r'^[A-Za-z]:[\\/]', paths[0]) else PurePosixPath
    if any(not flavor(p).is_absolute() or '\0' in p or (flavor is PurePosixPath and '\\' in p)
           for p in paths):
        return None
    names = [flavor(p).name for p in paths]
    required = {'archive.json', 'papers'}
    if (len(names) != len(set(names)) or not required.issubset(names)
            or set(names) - required - {'废纸篓', MANIFEST}):
        return None
    parent = flavor(paths[0]).parent
    if (not parent.is_absolute() or '..' in parent.parts or
            not re.fullmatch('gleaner-snapshot-[A-Za-z0-9_-]+', parent.name) or
            any(flavor(p).parent != parent for p in paths)):
        return None
    try:
        ident, stamp = item['id'], item['time']
        size = item['summary']['total_bytes_processed']
        if not re.fullmatch('[a-f0-9]{64}', ident) or type(size) is not int or size < 0:
            raise ValueError
        _timestamp(stamp)
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError):
        raise RuntimeError(_BAD_REPLY) from None
    row = dict(id=ident, time=stamp, size=size, library=library)
    if MANIFEST in names:
        row['compact'] = True
    return row


def _array(raw):
    try:
        value = json.loads(raw)
        if isinstance(value, list):
            return value
    except (ValueError, TypeError):
        pass
    raise RuntimeError(_BAD_REPLY)


class Repository:
    def __init__(self, library=''):
        if not isinstance(library, str) or (library and not re.fullmatch('[a-f0-9]{32}', library)):
            raise RuntimeError('资料库标识无效。')
        self.library = library
        self._tags = [_TAG] + (['library-' + library] if library else [])
        self._home = Path.home()
        self._config = self._home / '.config/gleaner'
        self._binary = host.RESTIC if host.WINDOWS else self._home / '.local/share/gleaner/restic'

    def configured(self):
        try:
            for entry in (self._binary, self._config/'ssh_config', self._config/'restic-password',
                          self._config/'backup_ed25519', self._config/'known_hosts'):
                info = entry.lstat()
                if (not stat.S_ISREG(info.st_mode) or (entry != self._binary or not host.WINDOWS) and not host.private(entry) or not info.st_size or not os.access(entry, os.R_OK)):
                    return False
            return os.access(self._binary, os.X_OK)
        except OSError:
            return False

    def _command(self):
        return [str(self._binary), '--json', '-o', 'sftp.args=-F ' + shlex.quote(str(self._config/'ssh_config')),
                '-r', 'sftp:gleaner-storage:/repo', '-p', str(self._config/'restic-password')]

    def _credentials(self, env):
        return None

    def _run(self, *args, cwd=None, timeout=120):
        if not self.configured():
            raise RuntimeError('请先在这台 Mac 配置备份工具、密钥和连接信息。')
        # Avoid inheriting alternate Restic targets/credentials or the app's own secrets.
        env = host.worker_env()
        env['HOME'] = str(self._home)
        password = self._credentials(env)
        try:
            with subprocess.Popen([*self._command(), *args], env=env, cwd=cwd, start_new_session=not host.WINDOWS,
                                  stdin=subprocess.PIPE if password else subprocess.DEVNULL,
                                  stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL) as child:
                try:
                    output, _ = child.communicate(input=password, timeout=timeout)
                except subprocess.TimeoutExpired:
                    # Kill the SSH helper too, including when it still holds the pipe open.
                    try:
                        if host.WINDOWS:
                            subprocess.run([str(Path(env['SYSTEMROOT'])/'System32/taskkill.exe'),
                                            '/PID', str(child.pid), '/T', '/F'], timeout=5,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                            child.kill()
                        else:
                            os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise RuntimeError('备份服务连接超时，请检查网络后重试。') from None
                if child.returncode == 0:
                    return output
        except OSError:
            pass
        raise RuntimeError('远端备份操作失败，请检查网络、备份配置和可用空间。')

    def snapshots(self):
        raw = self._run('snapshots', '--host', _HOST, '--tag', _TAG)
        rows = [row for entry in _array(raw) if (row := _snapshot(entry)) is not None]
        return sorted(rows, key=lambda row: _timestamp(row['time']), reverse=True)

    def _current(self):
        return [row for row in self.snapshots() if row['library'] == self.library]

    def backup(self, stage):
        stage = Path(stage)
        items = ['archive.json', 'papers']
        if os.path.lexists(stage/'废纸篓'):
            items.append('废纸篓')
        if os.path.lexists(stage/MANIFEST):
            items.append(MANIFEST)
        if (not stage.is_absolute() or stage.is_symlink() or
                not re.fullmatch('gleaner-snapshot-[A-Za-z0-9_-]+', stage.name) or
                any((stage/name).is_symlink() for name in items) or
                not all((stage/name).is_file() if name in ('archive.json', MANIFEST)
                        else (stage/name).is_dir() for name in items)):
            raise RuntimeError('本机备份副本不完整，请重新创建。')
        if MANIFEST in items:
            # A successful command must also account for every compact byte.
            expected_size = sum(p.stat().st_size for p in stage.rglob('*') if p.is_file())
        previous = self._current()
        parent = ['--parent', previous[0]['id']] if previous else ['--force']
        raw = self._run('backup', '--host', _HOST, '--tag', ','.join(self._tags), *_GROUP,
                        *parent, *items, cwd=stage, timeout=1800)
        try:
            summary = json.loads(raw.splitlines()[-1])
            if summary.get('message_type') == 'summary':
                ident = summary['snapshot_id']
                for row in self._current():
                    if row['id'] == ident and row.get('compact', False) == (MANIFEST in items):
                        if MANIFEST in items and row['size'] != expected_size:
                            raise RuntimeError('远端备份大小与本机副本不符，已保留原备份。')
                        return row
        except (ValueError, IndexError, KeyError, AttributeError):
            pass
        raise RuntimeError(_BAD_REPLY)

    def restore(self, snapshot_id, destination):
        if not isinstance(snapshot_id, str) or not re.fullmatch('[a-f0-9]{64}', snapshot_id):
            raise RuntimeError('未找到指定备份，请刷新后重新选择。')
        row = next((row for row in self.snapshots() if row['id'] == snapshot_id), None)
        if row is None:
            raise RuntimeError('未找到指定备份，请刷新后重新选择。')
        dest = Path(destination)
        try:
            info = dest.lstat()
            if (not dest.is_absolute() or not stat.S_ISDIR(info.st_mode) or not host.private(dest) or any(dest.iterdir())):
                raise ValueError
        except (OSError, ValueError):
            raise RuntimeError('请使用空的专用恢复目录，原有资料不会被覆盖。') from None
        self._run('restore', snapshot_id, '--verify', '--overwrite', 'never', '--target', str(dest), timeout=1800)
        if row.get('compact', False) != os.path.lexists(dest/MANIFEST):
            raise RuntimeError('备份清单与快照不符，未恢复资料。')

    def retain(self, verified_id):
        """Keep the verified upload. Never infer a deletion target from a path or short ID."""
        if not isinstance(verified_id, str) or not re.fullmatch('[a-f0-9]{64}', verified_id):
            raise RuntimeError(_BAD_REPLY)
        rows = self._current()
        if not rows or rows[0]['id'] != verified_id:
            raise RuntimeError('最新备份与已核验的版本不一致，已保留原备份。')
        if len(rows) == 1:
            return 0
        if _timestamp(rows[0]['time']) <= _timestamp(rows[1]['time']):
            raise RuntimeError('无法确定最新备份，已保留原备份。')
        plan = _array(self._run('forget', '--dry-run', '--host', _HOST, '--tag', ','.join(self._tags),
                                *_GROUP, '--keep-last', '1'))
        # --tag also matches supersets. Require exact group membership, even in a shared repo.
        groups = [g for g in plan if isinstance(g, dict) and g.get('host') == _HOST
                  and g.get('tags') in (self._tags, self._tags[::-1])]
        if len(groups) != 1:
            raise RuntimeError(_BAD_REPLY)
        group = groups[0]
        keep, remove = group.get('keep'), group.get('remove') or []
        if not isinstance(keep, list) or len(keep) != 1 or not isinstance(remove, list):
            raise RuntimeError(_BAD_REPLY)
        older = [_snapshot(item) for item in remove]
        if (_snapshot(keep[0]) != rows[0] or len(older) != len(rows)-1 or
                any(not item or item['library'] != self.library or item['id'] == verified_id for item in older)
                or {item['id'] for item in older} != {row['id'] for row in rows[1:]}):
            raise RuntimeError('远端备份列表已变化，本次未清理历史记录。')
        # An upload racing the preview must never be included in this deletion.
        self._run('forget', *_GROUP, *(item['id'] for item in older), timeout=300)
        if self._current() != [rows[0]]:
            raise RuntimeError('未能核对清理结果，请重新检查备份。')
        return len(older)
