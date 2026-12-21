"""Mac-side administrator tool. Send only proofs and encrypted envelopes over SSH."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'shiti'))
import cloud_vault


APP_BIN = Path('/Applications/拾题.app/Contents/Resources/Paper/bin')
PASSWORD = '初始密码.txt'
RECOVERY = '恢复密钥.txt'
NEW = '.needs-init'


def require_private(path, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if (not expected(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077):
        raise ValueError('不安全的本机路径')


def read_secret(path):
    require_private(path)
    with path.open('rb') as f:
        value = f.read(4096).rstrip(b'\r\n')
    if not 0 < len(value) <= 1024 or any(c < 32 for c in value):
        raise ValueError('无效的凭据')
    return value.decode('utf-8')


def create_file(path, value):
    with path.open('x', encoding='ascii') as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


def create(args, folder, ssh):
    imported = args.import_password_file is not None
    secret = read_secret(args.import_password_file) if imported else secrets.token_urlsafe(32)
    if args.retry:
        require_private(folder, directory=True)
        if (folder/NEW).exists() == imported:
            raise ValueError('建号模式与本机记录不匹配')
        password = read_secret(folder/PASSWORD)
        recovery = read_secret(folder/RECOVERY)
    else:
        password = secrets.token_urlsafe(20)
        recovery = secrets.token_urlsafe(32)
    auth, key = cloud_vault.derive(args.username, password)
    proof, rescue = cloud_vault.derive(args.username, recovery, recovery=True)
    payload = dict(username=args.username, auth=auth, wrapped=cloud_vault.wrap(key, secret),
                   recoveryAuth=proof, recoveryWrapped=cloud_vault.wrap(rescue, secret))
    # Confirm both envelopes before persisting credentials or contacting the server.
    if (cloud_vault.unwrap(key, payload['wrapped']) != secret or
            cloud_vault.unwrap(rescue, payload['recoveryWrapped']) != secret):
        raise ValueError('本机加密校验失败')
    if not args.retry:
        folder.mkdir(mode=0o700)
        if not imported:
            create_file(folder/NEW, '')
        create_file(folder/PASSWORD, password)
        create_file(folder/RECOVERY, recovery)
    try:
        result = subprocess.run([*ssh, '/usr/local/sbin/gleaner-admin', 'create'],
                                input=json.dumps(payload).encode(), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        result = None
    if not result or result.returncode or result.stdout.strip() != b'OK':
        raise SystemExit('未确认建号成功。本机凭据已保留。先核对账号，确认尚未建号才添加 --retry 重试。')
    print('建号成功。旧仓库模式请核对仓库副本，勿初始化。' if imported else
          '建号成功。请再执行 --initialize 初始化新仓库。')


def initialize(args, folder):
    require_private(folder, directory=True)
    marker = folder/NEW
    if not marker.exists():
        raise SystemExit('该账号已初始化或使用原有仓库，已停止。')
    require_private(marker)
    import cloud_account
    if args.restic:
        cloud_account.RESTIC = args.restic
    elif not cloud_account.RESTIC.is_file():
        bundled = APP_BIN/'restic'
        cloud_account.RESTIC = bundled if bundled.is_file() else Path.home()/'.local/share/gleaner/restic'
    if not cloud_account.RESTIC.is_file() or not os.access(cloud_account.RESTIC, os.X_OK):
        raise SystemExit('请用 --restic 指定可执行的 Restic 路径。')
    session = cloud_account.login(args.username, read_secret(folder/PASSWORD))
    try:
        cloud_account.CloudRepository('', session)._run('init')
        marker.unlink()
    finally:
        cloud_account.logout(session)
    print('新仓库初始化完成。')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description='拾题管理员工具，建号时在 -- 后附上 ssh 命令及目标主机。')
    parser.add_argument('username')
    parser.add_argument('--helper', type=Path)
    parser.add_argument('--import-password-file', type=Path)
    parser.add_argument('--retry', action='store_true')
    parser.add_argument('--initialize', action='store_true')
    parser.add_argument('--restic', type=Path)
    argv = sys.argv[1:]
    split = argv.index('--') if '--' in argv else len(argv)
    args = parser.parse_args(argv[:split])
    ssh = argv[split+1:]
    if not re.fullmatch('[a-z0-9_-]{3,32}', args.username):
        parser.error('用户名应为 3 至 32 位小写字母、数字、连字符或下划线。')
    if args.initialize:
        if ssh or args.retry or args.import_password_file:
            parser.error('初始化应独立执行。')
    elif len(ssh) < 2 or Path(ssh[0]).name != 'ssh' or args.restic:
        parser.error('请在 -- 后指定 ssh 命令及目标主机。')
    if args.helper:
        cloud_vault.HELPER = args.helper
    elif not cloud_vault.HELPER.is_file():
        cloud_vault.HELPER = APP_BIN/'cloud-vault'
    root = Path.home()/'Library/Application Support/拾题云端'
    folder = root/args.username
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        require_private(root, directory=True)
        if args.initialize:
            initialize(args, folder)
        else:
            create(args, folder, ssh)
    except FileExistsError:
        raise SystemExit('本机账号目录或凭据已存在，未覆盖。') from None
    except Exception:
        # Do not include traceback, server replies, helper output, or input values.
        raise SystemExit('操作未完成。请检查工具、目录权限、连接和账号状态，保留已写入的本机凭据。') from None


if __name__ == '__main__':
    main()
