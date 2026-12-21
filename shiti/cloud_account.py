"""Desktop-only client for the administrator-provisioned backup service."""
from contextlib import suppress
import http.client
import json
import os
from pathlib import Path
import platform
import re
from urllib import request, error

import cloud_vault as vault
from backup_repo import Repository

ORIGIN = 'https://gleaner.touye.me'
from platform_io import RESTIC, WINDOWS
INVALID = '云端响应无效，请稍后重试。'
EXPIRED = '云端登录已失效，请重新登录。'
USERNAME = r'[a-z0-9_-]{3,32}'
DEVICE = r'[a-f0-9]{32}'


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Unauthorized(RuntimeError):
    pass


def _call(op, payload=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    body = None if payload is None else json.dumps(payload).encode()
    req = request.Request(ORIGIN+'/v1/'+op, data=body, headers=headers)
    try:
        with request.build_opener(_NoRedirect).open(req, timeout=20) as response:
            raw = response.read(131073)
            if response.status != 200 or len(raw) > 131072:
                raise RuntimeError(INVALID)
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise RuntimeError(INVALID)
            return value
    except error.HTTPError as exc:
        exc.close()
        if exc.code == 401:
            msg = {'login': '账号或密码错误，或账号已停用。', 'change': '当前密码错误或登录已失效。',
                   'recover': '账号或恢复密钥错误。', 'reset': '账号或恢复密钥错误。'}
            raise Unauthorized(msg.get(op, EXPIRED)) from None
        if exc.code == 429:
            raise RuntimeError('操作频繁，请稍候再试。') from None
        raise RuntimeError('云端请求未完成，请稍后重试。') from None
    except (OSError, http.client.HTTPException):
        raise RuntimeError('无法连接云端，请检查网络后重试。') from None
    except (ValueError, RecursionError):
        raise RuntimeError(INVALID) from None


def _matches(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value)


def check_session(session):
    if (not isinstance(session, dict) or set(session) != {'username', 'id', 'token', 'secret'}
            or not _matches(USERNAME, session['username']) or not _matches(DEVICE, session['id'])
            or not _matches('[a-f0-9]{64}', session['token'])
            or not _matches(r'[^\x00\r\n]{1,1024}', session['secret'])):
        raise RuntimeError(EXPIRED)
    return session


def _derive(username, password):
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        raise ValueError('密码需为 12 至 128 个字符。')
    return vault.derive(username, password)


def login(username, password):
    auth, key = _derive(username, password)
    name = ''.join(c for c in platform.node() if c.isprintable()).strip()[:80] or ('Windows' if WINDOWS else 'Mac')
    data = _call('login', dict(username=username, auth=auth, device=name))
    token = data.get('token')
    if not _matches('[a-f0-9]{64}', token):
        raise RuntimeError(INVALID)
    try:
        return check_session(dict(username=username, token=token, id=data.get('id'),
                                  secret=vault.unwrap(key, data.get('wrapped'))))
    except Exception:
        with suppress(RuntimeError):
            logout({'token': token})
        raise


def logout(session):
    with suppress(Unauthorized):
        _confirm('logout', {}, session['token'])


def _confirm(op, payload, token=None):
    if _call(op, payload, token).get('ok') is not True:
        raise RuntimeError(INVALID)


def devices(session, revoke=None):
    if revoke is not None:
        if not _matches(DEVICE, revoke) or revoke == session['id']:
            raise ValueError('请通过退出登录移除本机。')
        _confirm('revoke', dict(id=revoke), session['token'])
    rows = _call('devices', token=session['token']).get('devices')
    if not isinstance(rows, list) or not all(
            isinstance(row, dict) and set(row) == {'id', 'device', 'createdAt'}
            and _matches(DEVICE, row['id']) and isinstance(row['device'], str)
            and isinstance(row['createdAt'], str) for row in rows):
        raise RuntimeError(INVALID)
    return dict(devices=rows, id=session['id'])


def change(session, password, new_password):
    user = session['username']
    auth, _ = _derive(user, password)
    new_auth, key = _derive(user, new_password)
    _confirm('change', dict(auth=auth, newAuth=new_auth, newWrapped=vault.wrap(key, session['secret'])),
             session['token'])


def reset(username, recovery, new_password):
    new_auth, key = _derive(username, new_password)
    proof, recovery_key = vault.derive(username, recovery, recovery=True)
    payload = dict(username=username, recoveryAuth=proof)
    secret = vault.unwrap(recovery_key, _call('recover', payload).get('recoveryWrapped'))
    _confirm('reset', dict(**payload, newAuth=new_auth, newWrapped=vault.wrap(key, secret)))


class CloudRepository(Repository):
    def __init__(self, library, session):
        super().__init__(library)
        self.session = check_session(session)
        self._binary = RESTIC

    def configured(self):
        return self._binary.is_file() and os.access(self._binary, os.X_OK)

    def _command(self):
        url = 'rest:' + ORIGIN + '/store/' + self.session['username'] + '/'
        return [str(self._binary), '--json', '--no-cache', '-r', url] + ([] if WINDOWS else ['-p', '/dev/stdin'])

    def _credentials(self, env):
        # Use the system HTTPS proxy even in the worker's sanitized environment.
        proxy = request.getproxies().get('https')
        if proxy:
            env['HTTPS_PROXY'] = proxy
        env.update(RESTIC_REST_USERNAME=self.session['username'],
                   RESTIC_REST_PASSWORD=self.session['token'])
        if WINDOWS:
            # Restic on Windows has no /dev/stdin. Limit this to its clean child environment.
            env['RESTIC_PASSWORD'] = self.session['secret']
            return None
        return (self.session['secret']+'\n').encode()

    def _run(self, *args, **kwargs):
        try:
            return super()._run(*args, **kwargs)
        except RuntimeError:
            # Restic stderr can contain private paths. Check revocation separately.
            try:
                devices(self.session)
            except Unauthorized:
                raise
            except RuntimeError:
                pass
            raise
