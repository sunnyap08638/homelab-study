"""Movie-only internet endpoint: no Jellyfin API, admin routes, or library mount."""
import hashlib
import hmac
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import socket
import threading
import time

from store import Store

ROOT = Path(__file__).resolve().parent


def byte_range(value, size):
    if value is None:
        return 0, size - 1, False
    match = re.fullmatch(r'bytes=(\d*)-(\d*)', value)
    if not match or not any(match.groups()) or not size:
        raise ValueError('Invalid range')
    left, right = match.groups()
    if not left:
        if int(right) <= 0:
            raise ValueError('Invalid suffix')
        return max(0, size - int(right)), size - 1, True
    start, end = int(left), min(int(right), size - 1) if right else size - 1
    if start >= size or start > end:
        raise ValueError('Unsatisfiable range')
    return start, end, True


class BoundedServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, *args, **kwargs):
        self.slots = threading.BoundedSemaphore(24)
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class UnixServer(BoundedServer):
    address_family = socket.AF_UNIX

    def server_bind(self):
        self.socket.bind(self.server_address)
        self.server_name, self.server_port = 'localhost', 0


class Public(BaseHTTPRequestHandler):
    server_version = 'MovieShare'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        pass  # Neither bearer links, cookies nor paths are written to logs.

    def headers_for(self, status, mime, size, extra=None):
        self.send_response(status)
        for key, value in {
            'Content-Type': mime, 'Content-Length': str(size),
            'Cache-Control': 'private, no-store', 'Referrer-Policy': 'no-referrer',
            'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
            'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; media-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
            'Connection': 'close', **(extra or {})}.items():
            self.send_header(key, value)
        self.end_headers()

    def reply(self, status, body, mime='application/json', extra=None):
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        self.headers_for(status, mime, len(data), extra)
        if self.command != 'HEAD':
            self.wfile.write(data)

    def denied(self):
        self.reply(404, {'error': 'This link is unavailable, expired, or revoked.'})

    def cookie(self, share):
        expires = int(min(share['expires'], time.time() + 12 * 3600))
        message = share['id'] + '.' + str(expires)
        signature = hmac.new(self.server.secret, message.encode(), hashlib.sha256).hexdigest()
        return message + '.' + signature, expires

    def authorized(self, share):
        try:
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            value = cookies['__Secure-ms_' + share['id']].value
            message, signature = value.rsplit('.', 1)
            share_id, expires = message.split('.')
            wanted = hmac.new(self.server.secret, message.encode(), hashlib.sha256).hexdigest()
            return share_id == share['id'] and int(expires) > time.time() and hmac.compare_digest(signature, wanted)
        except (ValueError, KeyError):
            return False

    def do_POST(self):
        if self.path != '/api/open' or self.headers.get('Origin') != self.server.origin:
            return self.denied()
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if size <= 0 or size > 2048 or self.headers.get_content_type() != 'application/json' or self.headers.get('Transfer-Encoding'):
                raise ValueError()
            value = json.loads(self.rfile.read(size))
            share = self.server.store.token(value.get('token'))
        except (ValueError, AttributeError):
            return self.denied()
        if not share:
            return self.denied()
        body = {'title': share['title'], 'expires': share['expires'], 'status': share['status'],
                'progress': share['progress']}
        if share['status'] != 'ready':
            return self.reply(200, body)
        cookie, expires = self.cookie(share)
        body['stream'] = '/media/' + share['id'] + '/video.mp4'
        self.reply(200, body, extra={'Set-Cookie': '__Secure-ms_' + share['id'] + '=' + cookie +
                    '; Path=/media/' + share['id'] + '/; Max-Age=' + str(max(0, expires-int(time.time()))) +
                    '; Secure; HttpOnly; SameSite=Strict'})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.path in ('/watch/', '/watch/player.js', '/watch/style.css'):
            name, mime = {'/watch/': ('player.html', 'text/html; charset=utf-8'),
                          '/watch/player.js': ('player.js', 'text/javascript'),
                          '/watch/style.css': ('style.css', 'text/css')}[self.path]
            return self.reply(200, (ROOT / name).read_bytes(), mime)
        match = re.fullmatch(r'/media/([0-9a-f]{32})/video\.mp4', self.path)
        if not match:
            return self.denied()
        share = self.server.store.get(match[1])
        if not share or share['status'] != 'ready' or not self.authorized(share):
            return self.denied()
        path = self.server.media / (share['id'] + '.mp4')
        try:
            if path.is_symlink() or not path.is_file():
                return self.denied()
            with path.open('rb') as movie:
                size = os.fstat(movie.fileno()).st_size
                try:
                    start, end, partial = byte_range(self.headers.get('Range'), size)
                except ValueError:
                    return self.reply(416, b'', extra={'Content-Range': 'bytes */' + str(size)})
                extra = {'Accept-Ranges': 'bytes', 'Content-Disposition': 'inline; filename="movie.mp4"'}
                if partial:
                    extra['Content-Range'] = f'bytes {start}-{end}/{size}'
                self.headers_for(206 if partial else 200, 'video/mp4', end-start+1, extra)
                if self.command == 'HEAD':
                    return
                movie.seek(start)
                remaining, checked = end-start+1, 0
                while remaining:
                    if time.monotonic() - checked >= 0.5:
                        if not self.server.store.get(share['id']):
                            break
                        checked = time.monotonic()
                    chunk = movie.read(min(256*1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (OSError, BrokenPipeError):
            return


def server(address, registry, media, origin):
    app = BoundedServer(address, Public)
    app.store = Store(registry, readonly=True)
    app.media, app.origin, app.secret = Path(media), origin, secrets.token_bytes(32)
    return app


if __name__ == '__main__':
    path = Path('/socket/player.sock')
    if path.exists():
        if not path.is_socket():
            raise SystemExit('Unexpected file at player socket path')
        path.unlink()
    app = UnixServer(str(path), Public)
    app.store = Store(Path('/registry/shares.sqlite'), readonly=True)
    app.media, app.origin, app.secret = Path('/movies'), os.environ['PUBLIC_ORIGIN'], secrets.token_bytes(32)
    path.chmod(0o600)
    print('Movie-only endpoint started', flush=True)
    app.serve_forever()
