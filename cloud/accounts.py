"""Private Gleaner account service. Only the local CLI provisions accounts."""
import argparse
import base64
import binascii
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import threading
import time
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError


DB = Path(os.environ.get('GLEANER_DB', '/var/lib/gleaner/accounts.sqlite3'))
SESSION_TTL = 90 * 24 * 3600
USERNAME = r'^[a-z0-9_-]{3,32}$'
User = Annotated[str, Field(pattern=USERNAME)]
Credential = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$', repr=False)]
Wrapped = Annotated[str, Field(min_length=16, max_length=4096, pattern=r'^[A-Za-z0-9_-]+={0,2}$', repr=False)]
_slots = threading.BoundedSemaphore(2)


class Payload(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Provision(Payload):
    username: User
    auth: Credential
    wrapped: Wrapped
    recoveryAuth: Credential
    recoveryWrapped: Wrapped


class Login(Payload):
    username: User
    auth: Credential
    device: Annotated[str, Field(min_length=1, max_length=80, pattern=r'^[^\x00-\x1f\x7f]+$')]


class Revoke(Payload):
    id: Annotated[str, Field(pattern=r'^[0-9a-f]{32}$')]


class Change(Payload):
    auth: Credential
    newAuth: Credential
    newWrapped: Wrapped


class Recover(Payload):
    username: User
    recoveryAuth: Credential


class Reset(Recover):
    newAuth: Credential
    newWrapped: Wrapped


def initialize():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with database(create=True) as db:
        db.executescript('''
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users (
          username TEXT PRIMARY KEY,
          verifier BLOB NOT NULL,
          wrapped TEXT NOT NULL,
          recovery_verifier BLOB NOT NULL,
          recovery_wrapped TEXT NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1,
          epoch INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS sessions (
          id TEXT PRIMARY KEY,
          token_hash BLOB UNIQUE NOT NULL,
          username TEXT NOT NULL REFERENCES users(username),
          device TEXT NOT NULL,
          created INTEGER NOT NULL,
          expires INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS sessions_user ON sessions(username);
        ''')


@contextmanager
def database(*, write=False, create=False):
    # Never silently replace an unavailable database with a fresh one.
    uri = DB.absolute().as_uri() + ('?mode=rwc' if create else '?mode=rw')
    db = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        if write:
            db.execute('BEGIN IMMEDIATE')
        yield db
        if write:
            db.commit()
    finally:
        db.close()  # Rolls back uncommitted writes on exceptions.


def verifier(auth, salt=None):
    salt = salt if salt is not None else secrets.token_bytes(16)
    if not _slots.acquire(timeout=3):
        raise HTTPException(429)
    try:
        return salt + hashlib.scrypt(bytes.fromhex(auth), salt=salt, n=32768, r=8, p=3,
                                     maxmem=64*1024*1024, dklen=32)
    finally:
        _slots.release()


def authenticate(username, auth, *, recovery=False):
    with database() as db:
        row = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
    field = 'recovery_verifier' if recovery else 'verifier'
    saved = row[field] if row else bytes(48)
    # Match work across missing, disabled and invalid accounts. Never hold
    # the SQLite writer lock during scrypt.
    if not secrets.compare_digest(verifier(auth, saved[:16]), saved) or not row or not row['enabled']:
        raise HTTPException(401)
    return row


def token_hash(token):
    return hashlib.sha256(bytes.fromhex(token)).digest()


def authorization(request, scheme):
    values = request.headers.getlist('authorization')
    if len(values) != 1:
        raise HTTPException(401)
    kind, _, value = values[0].partition(' ')
    if kind.lower() != scheme or not value or len(value) > 256:
        raise HTTPException(401)
    return value


def session(db, request, *, basic=False):
    username = None
    if basic:
        try:
            raw = base64.b64decode(authorization(request, 'basic'), validate=True)
            username, token = raw.decode('ascii').split(':', 1)
        except (binascii.Error, ValueError):
            raise HTTPException(401) from None
    else:
        token = authorization(request, 'bearer')
    if not re.fullmatch('[0-9a-f]{64}', token):
        raise HTTPException(401)
    row = db.execute('''SELECT s.id, s.username FROM sessions s JOIN users u USING(username)
                        WHERE token_hash=? AND expires>? AND u.enabled=1''',
                     (token_hash(token), int(time.time()))).fetchone()
    if not row or (basic and row['username'] != username):
        raise HTTPException(401)
    return row


app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False)


@app.middleware('http')
async def protect(request: Request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    return response


@app.exception_handler(HTTPException)
@app.exception_handler(RequestValidationError)
@app.exception_handler(sqlite3.Error)
async def safe_error(request, error):
    # The default validation handler echoes bad input, including credentials.
    code = (400 if isinstance(error, RequestValidationError) else
            503 if isinstance(error, sqlite3.Error) else error.status_code)
    return JSONResponse({'error': {400: 'invalid_request', 401: 'unauthorized',
                                   404: 'not_found', 429: 'busy'}.get(code, 'unavailable')},
                        status_code=code)


@app.get('/healthz')
def health():
    with database() as db:
        db.execute('SELECT 1 FROM users LIMIT 1')
    return {'ok': True}


@app.post('/v1/login')
def login(payload: Login):
    user = authenticate(payload.username, payload.auth)
    token, ident = secrets.token_hex(32), secrets.token_hex(16)
    now = int(time.time())
    with database(write=True) as db:
        if not db.execute('SELECT 1 FROM users WHERE username=? AND epoch=? AND enabled=1',
                          (payload.username, user['epoch'])).fetchone():
            raise HTTPException(401)
        db.execute('DELETE FROM sessions WHERE expires<=?', (now,))
        db.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?)',
                   (ident, token_hash(token), payload.username, payload.device, now, now+SESSION_TTL))
    return {'token': token, 'wrapped': user['wrapped'], 'id': ident}


@app.get('/internal/auth')
def repository_auth(request: Request):
    """Only reachable by the reverse proxy, never exposed as a public route."""
    with database() as db:
        user = session(db, request, basic=True)
    return Response(status_code=204, headers={'X-Gleaner-User': user['username']})


@app.get('/v1/devices')
def devices(request: Request):
    with database() as db:
        user = session(db, request)
        rows = db.execute('''SELECT id,device,created FROM sessions WHERE username=? AND expires>?
                             ORDER BY created DESC,id''', (user['username'], int(time.time())))
        return {'devices': [dict(id=r['id'], device=r['device'],
                                 createdAt=datetime.fromtimestamp(r['created'], timezone.utc).isoformat())
                            for r in rows]}


@app.post('/v1/logout')
def logout(request: Request):
    with database(write=True) as db:
        user = session(db, request)
        db.execute('DELETE FROM sessions WHERE id=?', (user['id'],))
    return {'ok': True}


@app.post('/v1/revoke')
def revoke(request: Request, payload: Revoke):
    with database(write=True) as db:
        user = session(db, request)
        if not db.execute('DELETE FROM sessions WHERE id=? AND username=?',
                          (payload.id, user['username'])).rowcount:
            raise HTTPException(404)
    return {'ok': True}


def rotate(user, payload, request=None):
    new = verifier(payload.newAuth)
    with database(write=True) as db:
        if request is not None and session(db, request)['username'] != user['username']:
            raise HTTPException(401)
        if not db.execute('''UPDATE users SET verifier=?, wrapped=?, epoch=epoch+1
                             WHERE username=? AND epoch=? AND enabled=1''',
                          (new, payload.newWrapped, user['username'], user['epoch'])).rowcount:
            raise HTTPException(401)
        db.execute('DELETE FROM sessions WHERE username=?', (user['username'],))
    return {'ok': True}


@app.post('/v1/change')
def change(request: Request, payload: Change):
    with database() as db:
        username = session(db, request)['username']
    return rotate(authenticate(username, payload.auth), payload, request)


@app.post('/v1/recover')
def recover(payload: Recover):
    user = authenticate(payload.username, payload.recoveryAuth, recovery=True)
    return {'recoveryWrapped': user['recovery_wrapped']}


@app.post('/v1/reset')
def reset(payload: Reset):
    return rotate(authenticate(payload.username, payload.recoveryAuth, recovery=True), payload)


def admin(action, username=None):
    if action == 'init':
        initialize()
        return
    if action == 'create':
        payload = Provision.model_validate_json(sys.stdin.buffer.read(16385))
        if payload.auth == payload.recoveryAuth:
            raise ValueError
        values = (payload.username, verifier(payload.auth), payload.wrapped,
                  verifier(payload.recoveryAuth), payload.recoveryWrapped)
        with database(write=True) as db:
            db.execute('''INSERT INTO users(username,verifier,wrapped,recovery_verifier,recovery_wrapped)
                          VALUES(?,?,?,?,?)''', values)
        return
    if not re.fullmatch(USERNAME, username or ''):
        raise ValueError
    with database(write=True) as db:
        if action == 'revoke':
            cursor = db.execute('UPDATE users SET epoch=epoch+1 WHERE username=?', (username,))
        else:
            cursor = db.execute('UPDATE users SET enabled=?,epoch=epoch+1 WHERE username=?',
                                (int(action == 'enable'), username))
        if not cursor.rowcount:
            raise ValueError
        db.execute('DELETE FROM sessions WHERE username=?', (username,))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description='Local Gleaner account administration')
    command = parser.add_subparsers(dest='action', required=True)
    for action in ('init', 'create', 'disable', 'enable', 'revoke'):
        sub = command.add_parser(action)
        if action not in ('init', 'create'):
            sub.add_argument('username')
    args = parser.parse_args()
    try:
        admin(args.action, getattr(args, 'username', None))
    except sqlite3.IntegrityError:
        parser.exit(1, 'Account already exists. No changes made.\n')
    except (OSError, ValueError, ValidationError, sqlite3.Error):
        parser.exit(1, 'Check the account input and database permissions.\n')
    print('OK')


if __name__ == '__main__':
    main()
