"""Provision once on this Mac. Builds only look up the pinned identity, never rotate it."""
from pathlib import Path
import hashlib
import os
import re
import subprocess
import sys

NAME = 'Shiti Local Code Signing (local.paper.shiti)'
KEYCHAIN = Path.home()/'Library/Keychains/login.keychain-db'
PIN = Path.home()/'Library/Application Support/Shiti Signing/identity.der'
SECURITY = '/usr/bin/security'
OPENSSL = '/usr/bin/openssl'
ENV = {'PATH': '/usr/bin:/bin', 'HOME': str(Path.home()), 'LANG': 'en_US.UTF-8'}


def command(args, data=None):
    # Never include subprocess data in output or error reports.
    result = subprocess.run(args, input=data, capture_output=True, env=ENV, timeout=90)
    if result.returncode:
        raise SystemExit(f'签名准备失败，{Path(args[0]).name} {args[1]} 返回 {result.returncode}。请检查登录钥匙串与签名证书。')
    return result.stdout


def certificates():
    pem = command([SECURITY, 'find-certificate', '-a', '-c', NAME, '-p', KEYCHAIN])
    return [command([OPENSSL, 'x509', '-outform', 'der'], cert)
            for cert in re.findall(rb'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----', pem, re.S)]


def provision():
    if PIN.exists() or certificates():
        raise SystemExit('本机已有拾题签名记录。请保留原身份，不要重复创建。')
    PIN.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Pipe the key directly into the login keychain. Only the public leaf
    # certificate is written to disk. No CA, TLS or system trust is installed.
    pair = command([OPENSSL, 'req', '-new', '-newkey', 'rsa:3072', '-x509',
                    '-sha256', '-nodes', '-days', '7300', '-subj', '/CN='+NAME,
                    '-addext', 'basicConstraints=critical,CA:FALSE',
                    '-addext', 'keyUsage=critical,digitalSignature',
                    '-addext', 'extendedKeyUsage=critical,codeSigning',
                    '-keyout', '/dev/stdout', '-out', '/dev/stdout'])
    cert = pair[pair.index(b'-----BEGIN CERTIFICATE-----'):]
    public = command([OPENSSL, 'x509', '-outform', 'der'], cert)
    command([SECURITY, 'import', '/dev/stdin', '-k', KEYCHAIN, '-f', 'pemseq',
             '-x', '-T', '/usr/bin/codesign'], pair)
    if public not in certificates():
        raise SystemExit('新证书未通过核对，已停止。')
    with PIN.open('xb') as out:
        out.write(public)


def identity():
    if not PIN.is_file() or PIN.is_symlink():
        raise SystemExit('找不到拾题的固定签名记录。请恢复本机签名记录，正式版不会改用临时签名。')
    cert = PIN.read_bytes()
    if cert not in certificates():
        raise SystemExit('登录钥匙串中没有与记录一致的拾题证书，已停止打包。')
    command([OPENSSL, 'x509', '-inform', 'der', '-checkend', '0', '-noout'], cert)
    # codesign takes a 40-hex certificate selector. Pinning above compares full DER.
    fingerprint = hashlib.sha1(cert).hexdigest().upper()
    # A local self-signed leaf is intentionally not a trusted distribution identity.
    identities = command([SECURITY, 'find-identity', '-p', 'codesigning', KEYCHAIN])
    if fingerprint.encode() not in identities:
        raise SystemExit('无法使用原签名私钥，请检查登录钥匙串。')
    return fingerprint


if __name__ == '__main__':
    os.umask(0o077)
    if not KEYCHAIN.is_file():
        raise SystemExit('未找到这台 Mac 的登录钥匙串。')
    if sys.argv[1:] == ['--init']:
        provision()
    elif sys.argv[1:]:
        raise SystemExit('用法：signing.py [--init]')
    print(identity())
