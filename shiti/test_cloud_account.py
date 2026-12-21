"""Account boundaries without using a real host, Keychain or repository."""
import io
import json
import os
from pathlib import Path
import secrets
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_account as client
import server


def session():
    return dict(username='sample', id=secrets.token_hex(16), token=secrets.token_hex(32),
                secret=secrets.token_urlsafe(32))


class ClientTests(unittest.TestCase):
    def test_session_scope_and_restic_transport(self):
        saved = session()
        for changes in [dict(username='../other'), dict(id=''), dict(token='bad'), dict(secret='x\ny'),
                        dict(secret=''), dict(extra='unknown')]:
            with self.assertRaises(RuntimeError):
                client.CloudRepository('', dict(saved, **changes))
        repo = client.CloudRepository('', saved)
        env = {}
        with patch.object(client.request, 'getproxies', return_value={'https':'http://localhost:8345'}):
            self.assertEqual(repo._credentials(env), (saved['secret']+'\n').encode())
        self.assertEqual(env, dict(RESTIC_REST_USERNAME='sample', RESTIC_REST_PASSWORD=saved['token'],
                                   HTTPS_PROXY='http://localhost:8345'))
        self.assertIn('rest:'+client.ORIGIN+'/store/sample/', repo._command())
        for key in ('token','secret','id'):
            self.assertNotIn(saved[key], repr(repo._command()))

    def test_fail_closed_on_login_or_envelope_error(self):
        saved = session()
        with patch.object(client, '_call', return_value=dict(saved,wrapped='invalid')) as call:
            with self.assertRaises(RuntimeError):
                client.login('sample', 'test-password')
            self.assertEqual(call.call_args_list[1].args, ('logout',{},saved['token']))
            self.assertNotIn('test-password', str(call.call_args_list))
            self.assertNotIn(saved['secret'], str(call.call_args_list))
        with patch.object(client, '_call') as call:
            with self.assertRaises(ValueError):
                client.change(saved, 'test-password','short')
            with self.assertRaises(ValueError):
                client.devices(saved,saved['id'])
            call.assert_not_called()

    def test_status_and_errors_never_echo_server_data(self):
        with patch.object(client.request, 'build_opener') as build:
            for status in (302,400,401,429,503):
                build.return_value.open.side_effect = HTTPError('url',status,'private',{},io.BytesIO(b'private'))
                with self.assertRaises(client.Unauthorized if status==401 else RuntimeError) as exc:
                    client.devices(session())
                self.assertNotIn('private', str(exc.exception))
            build.return_value.open.side_effect = None
            response=build.return_value.open.return_value.__enter__.return_value
            response.status=200
            response.read.return_value=b'{"devices":[{"token":"private"}]}'
            with self.assertRaisesRegex(RuntimeError,client.INVALID):
                client.devices(session())
            self.assertIsNone(client._NoRedirect().redirect_request(None))

    def test_password_and_recovery_rewrap_same_repository_secret(self):
        saved = session()
        with patch.object(client, '_call', return_value={'ok':True, 'recoveryWrapped':'sealed'}) as call, \
             patch.object(client.vault, 'wrap', return_value='new') as wrap, \
             patch.object(client.vault, 'unwrap',return_value=saved['secret']):
            client.change(saved,'old-test-password','new-test-password')
            client.reset('sample','test-recovery','new-test-password')
            self.assertEqual([item.args[0] for item in call.call_args_list], ['change','recover','reset'])
            self.assertEqual([item.args[1] for item in wrap.call_args_list], [saved['secret']]*2)
            self.assertEqual(wrap.call_args_list[0],wrap.call_args_list[1])
            for data in (saved['secret'],'old-test-password','new-test-password','test-recovery'):
                self.assertNotIn(data, str(call.call_args_list))


class AccountTransitionTests(unittest.TestCase):
    def setUp(self):
        self.srv = SimpleNamespace(backups=None,lease=Mock())
        self.saved = session()
        self.params = dict(username='sample', password='test-password')
        patches = [patch.dict(os.environ,SHITI_ACCOUNT='1'),patch.object(server,'current',None),
                   patch.object(server,'cloud_vault'), patch.object(server,'cloud_account'),
                   patch.object(server.backup,'Backups')]
        for obj in patches:
            obj.start()
            self.addCleanup(obj.stop)
        self.vault = server.cloud_vault
        self.vault.read_session.return_value = None
        self.client = server.cloud_account
        self.client.login.return_value = self.saved
        self.backend = server.backup.Backups
        self.backend.return_value.status.side_effect = lambda:dict(phase='idle',configured=True)
        self.backend.return_value.enabled = False
        server.open_backups(self.srv)

    def test_login_and_logout_rotate_destination_without_upload(self):
        first=server.backup_status(self.srv)['account']['destinationId']
        status=server.account_action(self.srv,'cloudLogin',self.params)
        second=status['account']['destinationId']
        self.assertNotEqual(first,second)
        self.assertEqual(status['account']['username'],'sample')
        self.vault.save_session.assert_called_once_with(self.saved)
        self.backend.return_value.upload.assert_not_called()
        public=json.dumps(status)
        for value in (self.saved['token'],self.saved['secret'],self.saved['id'],self.params['password']):
            self.assertNotIn(value,public)
        self.backend.return_value.enabled = True
        status=server.account_action(self.srv,'cloudLogout',{})
        self.assertFalse(status['account']['username'])
        self.assertNotEqual(second,status['account']['destinationId'])
        self.vault.clear_session.assert_called_once()
        self.backend.return_value.action.assert_called_once_with('backupToggle',{'enabled':False})

    def test_restore_and_account_transition_are_mutually_exclusive(self):
        self.backend.return_value.status.side_effect=lambda:dict(phase='restore')
        with self.assertRaises(server.Conflict):
            server.account_action(self.srv,'cloudLogin',self.params)
        self.client.login.assert_not_called()
        self.srv.account_busy=True
        with self.assertRaises(server.Conflict):
            server.begin_shutdown(self.srv)

    def test_keychain_failure_neither_enables_fallback_nor_leaves_new_session(self):
        self.vault.save_session.side_effect=RuntimeError('locked')
        with self.assertRaisesRegex(RuntimeError,'locked'):
            server.account_action(self.srv,'cloudLogin',self.params)
        self.client.logout.assert_called_once_with(self.saved)
        self.assertFalse(self.srv.account_busy)
        self.assertIsNone(self.srv.cloud_session)
        self.srv.backups=None
        self.vault.read_session.side_effect=RuntimeError('locked')
        server.open_backups(self.srv)
        self.assertFalse(server.backup_status(self.srv)['configured'])
        self.assertEqual(server.backup_status(self.srv)['error'],'locked')
