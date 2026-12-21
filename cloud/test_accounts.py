"""Run a disposable local service. No remote repository or production data."""
import base64
import io
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

import uvicorn

import accounts


def provision(username):
    return dict(username=username, auth=secrets.token_hex(32), wrapped=secrets.token_urlsafe(64),
                recoveryAuth=secrets.token_hex(32), recoveryWrapped=secrets.token_urlsafe(64))


def basic(username, token):
    return 'Basic '+base64.b64encode(f'{username}:{token}'.encode()).decode()


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sock = socket.socket()
        sock.bind(('127.0.0.1', 0))
        cls.url = f'http://127.0.0.1:{sock.getsockname()[1]}'
        cls.server = uvicorn.Server(uvicorn.Config(accounts.app, log_level='error',
                                                    access_log=False, lifespan='off'))
        cls.thread = threading.Thread(target=cls.server.run, kwargs={'sockets': [sock]}, daemon=True)
        cls.thread.start()
        deadline = time.monotonic()+5
        while not cls.server.started:
            if not cls.thread.is_alive() or time.monotonic()>deadline:
                raise RuntimeError('test server unavailable')
            time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(5)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target = patch.object(accounts, 'DB', Path(tmp.name)/'accounts.sqlite3')
        target.start()
        self.addCleanup(target.stop)
        accounts.initialize()
        self.user = provision('family-1')
        self.add_user(self.user)

    def add_user(self, fields):
        stream = io.TextIOWrapper(io.BytesIO(json.dumps(fields).encode()))
        with stream, patch.object(sys, 'stdin', stream):
            accounts.admin('create')

    def call(self, path, data=None, *, token=None, header=None, code=200):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer '+token
        if header:
            headers['Authorization'] = header
        body = None if data is None else json.dumps(data).encode()
        request = Request(self.url+path, data=body, headers=headers)
        try:
            result = build_opener(ProxyHandler({})).open(request, timeout=10)
        except HTTPError as exc:
            result = exc
        with result:
            self.assertEqual(result.status, code, path)
            self.assertEqual(result.headers['Cache-Control'], 'no-store')
            if code == 204:
                self.assertEqual(result.read(), b'')
                return result.headers['X-Gleaner-User']
            doc = json.load(result)
            if code >= 400:
                self.assertFalse(any(key in json.dumps(doc) for key in self.user.values()))
            return doc

    def login(self, fields=None, device='新 Mac', code=200):
        fields = fields or self.user
        return self.call('/v1/login', dict(username=fields['username'], auth=fields['auth'],
                                           device=device), code=code)

    def test_cli_only_creation_and_no_disclosure(self):
        self.assertEqual(self.call('/healthz'), {'ok': True})
        for path in ('/v1/register', '/v1/create', '/v1/admin', '/docs', '/openapi.json'):
            self.call(path, self.user, code=404)
        self.call('/v1/login', self.user, code=400)
        self.login(dict(self.user, username='../x'), code=400)
        self.login(dict(self.user, auth=self.user['auth']+'\n'), code=400)
        self.login(dict(self.user, auth=secrets.token_hex(32)), code=401)
        self.login(provision('missing'), code=401)
        self.login(device='bad\nname', code=400)
        args = [sys.executable, '-B', str(Path(accounts.__file__).resolve()), 'create']
        env = dict(os.environ, GLEANER_DB=str(accounts.DB))
        for payload in (self.user, dict(self.user, auth='oops')):
            run = subprocess.run(args, env=env, input=json.dumps(payload).encode(), capture_output=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertFalse(any(s.encode() in run.stdout+run.stderr for s in payload.values()))
        logged = self.login()
        self.assertEqual(logged['wrapped'], self.user['wrapped'])
        self.assertEqual(set(logged), {'token', 'id', 'wrapped'})
        with accounts.database() as db:
            dump = '\n'.join(db.iterdump()).lower()
            for key in (self.user['auth'], self.user['recoveryAuth'], logged['token']):
                self.assertNotIn(key, dump)

    def test_session_and_repository_isolation(self):
        extra = provision('other')
        self.add_user(extra)
        logged = self.login(device='原设备')
        token = logged['token']
        new = self.login()
        other = self.login(extra)
        items = self.call('/v1/devices', token=token)['devices']
        self.assertEqual({row['device'] for row in items}, {'原设备', '新 Mac'})
        self.assertTrue(all(set(row) == {'id', 'createdAt', 'device'} for row in items))
        header = basic(self.user['username'], token)
        self.assertEqual(self.call('/internal/auth', header=header, code=204), self.user['username'])
        for invalid in (None, 'Basic a', 'Bearer '+token, basic('other', token),
                        basic(self.user['username'], other['token'])):
            self.call('/internal/auth', header=invalid, code=401)
        self.call('/v1/devices', header=header, code=401)
        self.call('/v1/revoke', {'id': other['id']}, token=token, code=404)
        self.call('/v1/revoke', {'id': new['id']}, token=token)
        self.call('/v1/devices', token=new['token'], code=401)
        self.call('/v1/logout', {}, token=token)
        self.call('/internal/auth', header=header, code=401)
        self.call('/v1/devices', token=other['token'])

    def test_change_and_recovery_revoke_old_sessions(self):
        first, second = self.login(), self.login()
        change = dict(auth=self.user['auth'], newAuth=secrets.token_hex(32), newWrapped=secrets.token_urlsafe())
        self.call('/v1/change', change, code=401)
        self.call('/v1/change', dict(change, auth=secrets.token_hex(32)), token=first['token'], code=401)
        self.call('/v1/change', change, token=first['token'])
        for row in (first, second):
            self.call('/v1/devices', token=row['token'], code=401)
        self.login(code=401)
        current = self.login(dict(self.user, auth=change['newAuth']))
        self.assertEqual(current['wrapped'], change['newWrapped'])
        proof = dict(username=self.user['username'], recoveryAuth=self.user['recoveryAuth'])
        self.call('/v1/recover', dict(proof, recoveryAuth=self.user['auth']), code=401)
        self.assertEqual(self.call('/v1/recover', proof), {'recoveryWrapped': self.user['recoveryWrapped']})
        reset = dict(proof, newAuth=secrets.token_hex(32), newWrapped=secrets.token_urlsafe())
        self.call('/v1/reset', dict(reset, recoveryAuth=self.user['auth']), code=401)
        self.call('/v1/reset', reset)
        self.call('/v1/devices', token=current['token'], code=401)
        self.login(dict(self.user, auth=change['newAuth']), code=401)
        recovered = self.login(dict(self.user, auth=reset['newAuth']))
        self.assertEqual(recovered['wrapped'], reset['newWrapped'])

    def test_admin_disable_and_expired_sessions(self):
        username = self.user['username']
        token = self.login()['token']
        accounts.admin('disable', username)
        self.login(code=401)
        proof = dict(username=username, recoveryAuth=self.user['recoveryAuth'])
        self.call('/v1/recover', proof, code=401)
        accounts.admin('enable', username)
        self.call('/v1/devices', token=token, code=401)
        active = self.login()['token']
        accounts.admin('revoke', username)
        self.call('/internal/auth', header=basic(username, active), code=401)
        active = self.login()['token']
        with accounts.database(write=True) as db:
            db.execute('UPDATE sessions SET expires=0')
        self.call('/v1/devices', token=active, code=401)
        self.call('/internal/auth', header=basic(username, active), code=401)

    def test_racing_revocation_cannot_issue_stale_session(self):
        original = accounts.authenticate
        def race(username, auth):
            authenticated = original(username, auth)
            accounts.admin('revoke', username)
            return authenticated
        with patch.object(accounts, 'authenticate', race):
            self.login(code=401)
        with accounts.database() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM sessions').fetchone()[0], 0)
