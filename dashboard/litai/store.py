"""Single-owner SQLite store. Sensitive mailbox records and tokens use authenticated encryption."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import stat
import time


class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.directory.is_symlink():
            raise ValueError('Litai data directory must not be a symlink.')
        os.chmod(self.directory, 0o700)
        self.path = self.directory / 'litai.sqlite3'
        if self.path.is_symlink():
            raise ValueError('Litai database must not be a symlink.')
        fd = os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
        os.chmod(self.path, 0o600)
        with self.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, data TEXT NOT NULL,
                    updated REAL, attempted REAL, state TEXT, error TEXT);
                CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, provider TEXT NOT NULL,
                    label TEXT NOT NULL, secret TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'connected');
                CREATE TABLE IF NOT EXISTS oauth (state TEXT PRIMARY KEY, data TEXT NOT NULL, expires REAL);
                CREATE TABLE IF NOT EXISTS budgets (provider TEXT, period TEXT, used INTEGER,
                    PRIMARY KEY(provider, period));
            ''')

    @contextmanager
    def db(self):
        with sqlite3.connect(self.path, timeout=10) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA secure_delete=ON')
            yield db

    def get(self, key, default=None):
        with self.db() as db:
            row = db.execute('SELECT value FROM kv WHERE key=?', (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, key, value):
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO kv VALUES (?,?)', (key, json.dumps(value)))

    def cached(self, key):
        with self.db() as db:
            row = db.execute('SELECT * FROM cache WHERE key=?', (key,)).fetchone()
        return dict(row) if row else {'key': key, 'data': '[]', 'updated': None, 'attempted': None,
                                     'state': 'disconnected', 'error': None}

    def save_cache(self, key, data=None, state='ready', error=None):
        old = self.cached(key)
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?,?)',
                       (key, json.dumps(data) if data is not None else old['data'],
                        time.time() if data is not None else old['updated'], time.time(), state, error))

    def defer_cache(self, key):
        old = self.cached(key)
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?,?)',
                       (key, old['data'], old['updated'], old['attempted'], 'deferred',
                        'Local request budget reached. Cached data is retained; retries wait for budget availability.'))

    def save_mail_cache(self, key, ciphertext):
        # A late response from an in-flight poll must never resurrect a disconnected mailbox.
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM accounts WHERE id=?', (key.removeprefix('email:'),)).fetchone():
                db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?,?)',
                           (key, json.dumps(ciphertext), time.time(), time.time(), 'ready', None))

    def update_account(self, account_id, ciphertext, state='connected', expected=None):
        with self.db() as db:
            result = db.execute('UPDATE accounts SET secret=?, state=? WHERE id=?'+(' AND secret=?' if expected is not None else ''),
                (ciphertext, state, account_id)+((expected,) if expected is not None else ()))
            return result.rowcount == 1

    def reserve(self, provider, limits):
        """Count attempted calls, including failures. Atomic across threads/restarts."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            for period, cap in limits:
                row = db.execute('SELECT used FROM budgets WHERE provider=? AND period=?', (provider, period)).fetchone()
                if row and row[0] >= cap:
                    return False
            for period, _ in limits:
                db.execute('INSERT INTO budgets VALUES (?,?,1) ON CONFLICT(provider,period) DO UPDATE SET used=used+1',
                           (provider, period))
        return True

    def accounts(self):
        with self.db() as db:
            return [dict(r) for r in db.execute('SELECT * FROM accounts ORDER BY label')]

    def account(self, account_id, provider, label, secret, state='connected'):
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO accounts VALUES (?,?,?,?,?)', (account_id, provider, label, secret, state))

    def disconnect(self, account_id):
        with self.db() as db:
            db.execute('DELETE FROM accounts WHERE id=?', (account_id,))
            db.execute('DELETE FROM cache WHERE key=?', ('email:' + account_id,))
            db.execute('DELETE FROM cache WHERE key IN (?,?)', ('calendar:' + account_id, 'read:' + account_id))
            db.execute('DELETE FROM kv WHERE key=?', ('calendar_selection:' + account_id,))

    def oauth_put(self, state, data):
        with self.db() as db:
            db.execute('DELETE FROM oauth WHERE expires<?', (time.time(),))
            db.execute('INSERT INTO oauth VALUES (?,?,?)', (state, json.dumps(data), time.time() + 600))

    def oauth_pop(self, state):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM oauth WHERE state=?', (state,)).fetchone()
            db.execute('DELETE FROM oauth WHERE state=?', (state,))
        if not row or row['expires'] < time.time():
            raise ValueError('Authorization expired or already used. Connect again.')
        return json.loads(row['data'])

    def prune(self, retention_days):
        cutoff = time.time() - retention_days * 86400
        with self.db() as db:
            db.execute('DELETE FROM cache WHERE attempted<?', (cutoff,))
            db.execute('DELETE FROM oauth WHERE expires<?', (time.time(),))
            db.execute('DELETE FROM budgets WHERE period<?', (time.strftime('%Y-%m', time.gmtime(time.time()-70*86400)),))


class Vault:
    def __init__(self, key_path):
        self.key_path = Path(key_path)

    def cipher(self):
        try:
            from cryptography.fernet import Fernet
        except ImportError:
            raise ValueError('Install python3-cryptography before connecting email.') from None
        if not self.key_path.is_file() or self.key_path.is_symlink():
            raise ValueError('Create the separate Litai encryption key first; see README.')
        if stat.S_IMODE(self.key_path.stat().st_mode) & 0o077:
            raise ValueError('Litai encryption key must have mode 0600.')
        return Fernet(self.key_path.read_bytes().strip())

    def seal(self, data):
        return self.cipher().encrypt(json.dumps(data).encode()).decode()

    def open(self, data):
        try:
            return json.loads(self.cipher().decrypt(data.encode()))
        except ValueError:
            raise
        except Exception:
            raise ValueError('Cannot decrypt Litai data; restore the matching key.') from None
