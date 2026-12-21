"""Client-only password envelopes and the native host's private Keychain channel."""
import base64
import hashlib
import hmac
import json
from pathlib import Path
import re
import select
import platform_io as host
import subprocess
import threading
import time

HELPER = Path(__file__).resolve().parent.parent/'bin'/'cloud-vault'
channel_lock = threading.Lock()
_channel = None
_KEYCHAIN_ERROR = '无法访问本机钥匙串，请解锁后重新打开拾题。'
_ENVELOPE_ERROR = '无法解锁备份，请检查账号、密码或恢复密钥。'


def derive(username, password, recovery=False):
    """Return a login proof and an independent wrapping key for a canonical account."""
    if (not isinstance(username, str) or not re.fullmatch('[a-z0-9_-]{3,32}', username)
            or not isinstance(password, str) or not 1 <= len(password) <= 1024):
        raise ValueError('账号或密码格式无效。')
    purpose = b'recovery' if recovery else b'password'
    salt = b'local.paper.shiti.v1/' + purpose + b'/' + username.encode('ascii')
    master = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 600_000)
    return hmac.digest(master, b'auth', 'sha256').hex(), hmac.digest(master, b'wrap', 'sha256')


def _crypt(op, key, value):
    if not isinstance(key, bytes) or len(key) != 32 or not 0 < len(value) <= 3072:
        raise ValueError(_ENVELOPE_ERROR)
    if host.WINDOWS:
        return _windows_crypt(op, key, value)
    payload = json.dumps(dict(op=op, key=base64.b64encode(key).decode('ascii'),
                              value=base64.b64encode(value).decode('ascii'))).encode()
    try:
        proc = subprocess.run([str(HELPER)], input=payload, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env={'PATH': '/usr/bin:/bin'},
                              check=True, timeout=10)
        result = base64.b64decode(json.loads(proc.stdout)['value'], validate=True)
        if not result:
            raise ValueError
        return result
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        raise RuntimeError(_ENVELOPE_ERROR) from None


def _windows_crypt(op, key, value):
    # Match CryptoKit's combined representation and authenticated context.
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    import secrets
    context = b'local.paper.shiti.repository.v1'
    try:
        if op == 'seal':
            nonce = secrets.token_bytes(12)
            return nonce + AESGCM(key).encrypt(nonce, value, context)
        if op == 'open' and len(value) > 28:
            return AESGCM(key).decrypt(value[:12], value[12:], context)
    except (ValueError, InvalidTag):
        pass
    raise RuntimeError(_ENVELOPE_ERROR)


def wrap(key, secret):
    if not isinstance(secret, str) or not 0 < len(secret.encode('utf-8')) <= 3044:
        raise ValueError('备份解密凭据格式无效。')
    sealed = _crypt('seal', key, secret.encode('utf-8'))
    return base64.urlsafe_b64encode(sealed).decode('ascii')


def unwrap(key, wrapped):
    try:
        if not isinstance(wrapped, str) or len(wrapped) > 4096:
            raise ValueError
        raw = base64.b64decode(wrapped, altchars=b'-_', validate=True)
        if base64.urlsafe_b64encode(raw).decode('ascii') != wrapped:
            raise ValueError
        return _crypt('open', key, raw).decode('utf-8')
    except ValueError:
        raise RuntimeError(_ENVELOPE_ERROR) from None


def set_channel(channel):
    """Bind the inherited socket shared with the DeepSeek prompt."""
    global _channel
    with channel_lock:
        _channel = channel


def _exchange(request):
    # Keep the entire exchange serialized with desktop_key(). A truncated reply
    # poisons the channel; fail closed so its tail cannot become a later key.
    with channel_lock:
        stream = _channel
        if stream is None:
            raise RuntimeError(_KEYCHAIN_ERROR)
        try:
            if stream.write(request) != len(request):
                raise OSError
            deadline = time.monotonic() + 2
            line = bytearray()
            if isinstance(stream, host.HostPipe):
                line.extend(stream.readline(8192, deadline))
                if not line.endswith(b'\n'):
                    raise OSError()
            while not line.endswith(b'\n'):
                wait = deadline - time.monotonic()
                if len(line) >= 8192 or wait <= 0 or not select.select([stream], [], [], wait)[0]:
                    raise OSError
                chunk = stream.read(8192 - len(line))
                if not chunk:
                    raise OSError
                line.extend(chunk)
            reply = json.loads(line)
            if not isinstance(reply, dict):
                raise ValueError
        except (OSError, ValueError, RecursionError):
            stream.close()
            raise RuntimeError(_KEYCHAIN_ERROR) from None
        if request == b'R':
            if set(reply) == {'session'} and (reply['session'] is None or isinstance(reply['session'], dict)):
                return reply['session']
        elif reply.get('ok') is True:
            return
        raise RuntimeError(_KEYCHAIN_ERROR)


def read_session():
    return _exchange(b'R')


def save_session(session):
    if not isinstance(session, dict) or not session:
        raise ValueError('无效的云端会话。')
    payload = json.dumps(session, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    if len(payload) > 4096:
        raise ValueError('无效的云端会话。')
    _exchange(b'W' + payload + b'\n')


def clear_session():
    _exchange(b'D')
