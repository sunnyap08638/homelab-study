"""Public share registry. It contains no Jellyfin credentials or library paths."""
import hashlib
import re
import secrets
import sqlite3
import time
import uuid


class Store:
    def __init__(self, path, readonly=False):
        self.path, self.readonly = path, readonly
        if not readonly:
            with self.connect() as db:
                db.execute('''CREATE TABLE IF NOT EXISTS shares (
                    id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL, profile TEXT NOT NULL, expires REAL NOT NULL,
                    created REAL NOT NULL, status TEXT NOT NULL, progress REAL NOT NULL DEFAULT 0,
                    revoked INTEGER NOT NULL DEFAULT 0)''')

    def connect(self):
        if self.readonly:
            db = sqlite3.connect('file:' + str(self.path) + '?mode=ro', uri=True, timeout=5)
        else:
            db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def create(self, title, profile='720p', hours=48):
        token, share_id = secrets.token_urlsafe(32), uuid.uuid4().hex
        with self.connect() as db:
            db.execute('INSERT INTO shares (id, token_hash, title, profile, expires, created, status) VALUES (?,?,?,?,?,?,?)',
                       (share_id, hashlib.sha256(token.encode()).hexdigest(), title[:250], profile,
                        time.time() + hours * 3600, time.time(), 'queued'))
        return share_id, token

    def get(self, share_id, active=True):
        if not re.fullmatch(r'[0-9a-f]{32}', share_id):
            return None
        with self.connect() as db:
            row = db.execute('SELECT * FROM shares WHERE id=?', (share_id,)).fetchone()
        if not row or (active and (row['revoked'] or row['expires'] <= time.time())):
            return None
        return dict(row)

    def token(self, token):
        if not isinstance(token, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
            return None
        digest = hashlib.sha256(token.encode()).hexdigest()
        with self.connect() as db:
            row = db.execute('SELECT id FROM shares WHERE token_hash=?', (digest,)).fetchone()
        return self.get(row['id']) if row else None

    def update(self, share_id, **values):
        if not values or set(values) - {'status', 'progress', 'revoked'}:
            raise ValueError('Invalid share update')
        with self.connect() as db:
            db.execute('UPDATE shares SET ' + ','.join(key + '=?' for key in values) + ' WHERE id=?',
                       (*values.values(), share_id))

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute('SELECT * FROM shares ORDER BY created DESC LIMIT 200')]
