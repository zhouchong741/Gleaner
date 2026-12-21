"""Offline synthetic envelopes and Keychain framing. Never read real credentials."""
import base64
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cloud_vault as vault


class VaultTests(unittest.TestCase):
    def test_domain_separation_and_key_sizes(self):
        sample = ('demo', 'offline 密码')
        auth, key = vault.derive(*sample)
        self.assertRegex(auth, '^[a-f0-9]{64}$')
        self.assertEqual(len(key), 32)
        self.assertNotEqual(bytes.fromhex(auth), key)
        self.assertEqual((auth, key), vault.derive(*sample))
        for other, new_key in (vault.derive(*sample, recovery=True),
                               vault.derive('demo2', sample[1])):
            self.assertNotEqual(auth, other)
            self.assertNotEqual(key, new_key)

    @unittest.skipUnless(sys.platform == 'darwin' and shutil.which('swiftc'), 'Requires macOS CryptoKit')
    def test_envelope_roundtrip_and_corruption(self):
        key = os.urandom(32)
        secret = 'temporary-临时-' + os.urandom(32).hex()
        with tempfile.TemporaryDirectory() as tmp:
            helper = Path(tmp)/'cloud-vault'
            subprocess.run(['swiftc', Path(__file__).parent/'launcher/CloudVault.swift', '-o', helper],
                           check=True, timeout=90)
            with patch.object(vault, 'HELPER', helper):
                wrapped = vault.wrap(key, secret)
                self.assertNotEqual(vault.wrap(key, secret), wrapped)
                self.assertEqual(vault.unwrap(key, wrapped), secret)
                raw = bytearray(base64.urlsafe_b64decode(wrapped))
                raw[-1] ^= 1
                for other, value in ((os.urandom(32), wrapped), (key, 'not base64'),
                                     (key, base64.urlsafe_b64encode(raw).decode())):
                    with self.assertRaises(RuntimeError) as failure:
                        vault.unwrap(other, value)
                    self.assertNotIn(secret, str(failure.exception))
                    self.assertNotIn(wrapped, str(failure.exception))

    def test_private_channel_operations(self):
        host, child = socket.socketpair()
        with host, child, child.makefile('rwb', buffering=0) as stream, patch.object(vault, '_channel', None):
            vault.set_channel(stream)
            host.settimeout(2)
            user = dict(username='demo', token='test', id='1')
            host.sendall(b'{"session":null}\n')
            self.assertIsNone(vault.read_session())
            self.assertEqual(host.recv(8), b'R')
            host.sendall(b'{"ok":true}\n')
            vault.save_session(user)
            message = host.recv(8192)
            self.assertEqual(message[:1], b'W')
            self.assertEqual(json.loads(message[1:]), user)
            host.sendall(json.dumps(dict(session=user)).encode()+b'\n')
            self.assertEqual(vault.read_session(), user)
            self.assertEqual(host.recv(8), b'R')
            host.sendall(b'{"ok":true}\n')
            vault.clear_session()
            self.assertEqual(host.recv(8), b'D')
            with self.assertRaises(ValueError):
                vault.save_session(dict(token='x'*4096))
            host.sendall(b'{"key":"other-credential"}\n')
            with self.assertRaises(RuntimeError) as error:
                vault.read_session()
            self.assertNotIn('other-credential', str(error.exception))
            self.assertEqual(host.recv(8), b'R')
            host.sendall(b'x'*8192)
            with self.assertRaises(RuntimeError):
                vault.read_session()
            self.assertTrue(stream.closed)
