"""Platform primitives used by the service, isolated workers and snapshot uploader."""
import os
from pathlib import Path
import stat
import sys
import time

WINDOWS = sys.platform == 'win32'
ROOT = Path(__file__).resolve().parents[1]
WORKERS = ROOT/'windows'/'workers'
LOCAL = Path(os.environ.get('LOCALAPPDATA', str(Path.home()/'AppData/Local')))/'Gleaner'
RESTIC = ROOT/'bin'/('restic.exe' if WINDOWS else 'restic')


def worker_env(tmp=None):
    if WINDOWS:
        env = {k: os.environ[k] for k in ('SYSTEMROOT', 'WINDIR', 'USERPROFILE', 'APPDATA',
               'LOCALAPPDATA', 'PROGRAMDATA', 'TEMP', 'TMP', 'COMSPEC') if k in os.environ}
        env['PATH'] = os.pathsep.join([str(Path(sys.executable).parent), str(Path(env['SYSTEMROOT'])/'System32'),
                                       str(Path(env['SYSTEMROOT'])/'System32/OpenSSH')])
        if tmp:
            env.update(TEMP=str(tmp), TMP=str(tmp))
        return env
    if tmp:
        return {'PATH':'/usr/bin:/bin', 'TMPDIR':str(tmp), 'LANG':'en_US.UTF-8'}
    return dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(Path.home()), LANG='en_US.UTF-8')


def require_process(pid):
    if not WINDOWS:
        os.kill(pid, 0)
        return
    # os.kill(pid, 0) would terminate the process on Windows.
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    if not 0 < pid <= 0xffffffff:
        raise ProcessLookupError()
    handle = k.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
    if not handle:
        if ctypes.get_last_error() == 87:
            raise ProcessLookupError()
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        status = k.WaitForSingleObject(handle, 0)
        if status == 0:
            raise ProcessLookupError()
        if status != 258:
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k.CloseHandle(handle)


def parent_alive(pid):
    if pid == 1 or os.getppid() != pid:
        return False
    if WINDOWS:
        try:
            require_process(pid)
        except OSError:
            return False
    return True


def exclusive(file, *, wait=False):
    if not WINDOWS:
        import fcntl
        fcntl.flock(file, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        return
    import msvcrt
    file.seek(0)
    while True:
        try:
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except PermissionError as exc:
            if not wait:
                raise BlockingIOError() from exc
            time.sleep(.1)


def redirected(path):
    if not WINDOWS:
        return Path(path).is_symlink()
    try:
        return bool(os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except FileNotFoundError:
        return False


def open_regular(path, flags):
    if not WINDOWS:
        return os.open(path, flags | os.O_NOFOLLOW, 0o600)
    # Inspect the opened object, never dereference a final junction/symlink.
    import msvcrt
    import win32file as wf
    import win32con as wc
    import pywintypes
    write = flags & (os.O_WRONLY | os.O_RDWR)
    try:
        handle = wf.CreateFile(str(path), wc.GENERIC_READ | (wc.GENERIC_WRITE if write else 0),
                               wc.FILE_SHARE_READ | wc.FILE_SHARE_WRITE, None,
                               wc.OPEN_ALWAYS if flags & os.O_CREAT else wc.OPEN_EXISTING,
                               0x00200000, None)  # FILE_FLAG_OPEN_REPARSE_POINT
    except pywintypes.error as exc:
        raise OSError('无法打开本机资料文件。') from exc
    try:
        attrs, *rest = wf.GetFileInformationByHandle(handle)
        if attrs & (wc.FILE_ATTRIBUTE_REPARSE_POINT | wc.FILE_ATTRIBUTE_DIRECTORY):
            raise OSError('资料库包含不安全的链接。')
        return msvcrt.open_osfhandle(handle.Detach(), os.O_BINARY | (os.O_RDWR if write else os.O_RDONLY))
    except BaseException:
        handle.Close()
        raise


def _private_attributes(inherit):
    import pywintypes
    import win32api
    import win32con
    import win32security as sec
    token = sec.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    sid = sec.ConvertSidToStringSid(sec.GetTokenInformation(token, sec.TokenUser)[0])
    flags = 'OICI' if inherit else ''
    attrs = pywintypes.SECURITY_ATTRIBUTES()
    attrs.SECURITY_DESCRIPTOR = sec.ConvertStringSecurityDescriptorToSecurityDescriptor(
        f'O:{sid}D:P(A;{flags};FA;;;{sid})(A;{flags};FA;;;SY)', 1)
    return attrs


def write_private(path, content):
    # Windows ignores POSIX 0600. Set a protected ACL before writing the first byte,
    # even when the user chose an existing library on another local volume.
    import msvcrt
    import pywintypes
    import secrets
    import win32file as wf
    import win32con as wc
    tmp = path.with_name('.write-' + secrets.token_hex(16))
    try:
        handle = wf.CreateFile(str(tmp), wc.GENERIC_WRITE, 0, _private_attributes(False),
                               wc.CREATE_NEW, wc.FILE_ATTRIBUTE_NORMAL, None)
    except pywintypes.error as exc:
        raise OSError('无法创建受保护的本机资料文件。') from exc
    try:
        with os.fdopen(msvcrt.open_osfhandle(handle.Detach(), os.O_BINARY | os.O_WRONLY), 'wb') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def private_directory(path):
    if not WINDOWS:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return
    import pywintypes
    import win32file
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.resolve() != path or redirected(path):
        raise OSError('备份目录不能是链接。')
    try:
        win32file.CreateDirectory(str(path), _private_attributes(True))
    except pywintypes.error as exc:
        if exc.winerror != 183 or not path.is_dir():
            raise OSError('无法创建本机备份目录。') from exc


def private(path, *, writable_only=False):
    info = path.lstat()
    if not WINDOWS:
        return info.st_uid == os.getuid() and not info.st_mode & (0o022 if writable_only else 0o077)
    if redirected(path):
        return False
    import win32security as sec
    import win32api
    import win32con
    token = sec.OpenProcessToken(win32api.GetCurrentProcess(), win32con.TOKEN_QUERY)
    user = sec.GetTokenInformation(token, sec.TokenUser)[0]
    sd = sec.GetFileSecurity(str(path), sec.OWNER_SECURITY_INFORMATION | sec.DACL_SECURITY_INFORMATION)
    acl = sd.GetSecurityDescriptorDacl()
    # Elevated processes can assign their token's default owner (Administrators)
    # to child files. Require the same user to have a direct ACE in that case.
    owner = sd.GetSecurityDescriptorOwner()
    if acl is None or owner is None:
        return False
    admin = 'S-1-5-32-544'
    if owner != user and not (sec.ConvertSidToStringSid(owner) == admin and
                              owner == sec.GetTokenInformation(token, sec.TokenOwner)):
        return False
    permitted = {sec.ConvertSidToStringSid(user), 'S-1-5-18', admin}
    user_access = False
    for i in range(acl.GetAceCount()):
        header, mask, *rest = acl.GetAce(i)
        if header[0] in (0, 5, 9, 11) and mask:
            if sec.ConvertSidToStringSid(rest[-1]) not in permitted:
                return False
            if rest[-1] == user and not header[1] & 8:
                user_access = True
    return user_access


class HostPipe:
    """Private, newline-framed request/response channel over inherited handles."""
    def __init__(self):
        self.reader = os.fdopen(os.dup(0), 'rb')
        self.writer = os.fdopen(os.dup(1), 'wb', buffering=0)
        with open(os.devnull, 'rb') as sink:
            os.dup2(sink.fileno(), 0)

    def write(self, data):
        frame = data.rstrip(b'\n') + b'\n'
        if self.writer.write(frame) != len(frame):
            raise OSError()
        return len(data)

    def readline(self, limit, deadline=None):
        if deadline is None:
            return self.reader.readline(limit)  # User is entering a key.
        line = bytearray()
        for chunk in _chunks(self.reader, deadline):
            line.extend(chunk)
            if len(line) > limit:
                break
            if b'\n' in line:
                if line.count(b'\n') == 1 and line.endswith(b'\n'):
                    return bytes(line)
                break
        raise OSError('无法读取凭据。')

    def close(self):
        self.writer.close()
        self.reader.close()


def pipe_chunks(child, deadline, timeout):
    """Wait for partial frames or EOF under a single deadline, even on Win32 pipes."""
    from subprocess import TimeoutExpired
    try:
        yield from _chunks(child.stdout, deadline)
    except TimeoutError:
        raise TimeoutExpired(child.args, timeout) from None


def _chunks(stream, deadline):
    fd = stream.fileno()
    if WINDOWS:
        import msvcrt
        import win32pipe
        import pywintypes
        handle = msvcrt.get_osfhandle(fd)
    else:
        import select
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError()
        if WINDOWS:
            try:
                available = win32pipe.PeekNamedPipe(handle, 0)[1]
            except pywintypes.error as exc:
                if exc.winerror in (109, 232):
                    return
                raise
            if not available:
                time.sleep(min(.025, remaining))
                continue
        elif not select.select([stream], [], [], remaining)[0]:
            raise TimeoutError()
        chunk = os.read(fd, 4096)
        if not chunk:
            return
        yield chunk
