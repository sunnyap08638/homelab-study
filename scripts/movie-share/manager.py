"""Private manager. Only this process reads Jellyfin and prepares selected movies."""
import importlib.util
import json
import os
from pathlib import Path
import queue
import re
import signal
import shutil
import subprocess
import threading
import time
import urllib.request
from hmac import compare_digest

from public import BoundedServer, Public
from store import Store

ROOT = Path(__file__).resolve().parent
BASE = '/movie-shares'
STATE = ROOT / 'state'
MEDIA = Path.home() / 'jellyfin/cache/movie-shares'
ORIGIN = 'https://homeserver.tail7acae5.ts.net'
PUBLIC_ORIGIN = ORIGIN + ':10000'


class Manager:
    def __init__(self, state=STATE, media=MEDIA):
        self.state, self.media = Path(state), Path(media)
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.media.mkdir(parents=True, exist_ok=True)
        self.registry = self.state / 'registry'
        self.registry.mkdir(mode=0o700, exist_ok=True)
        self.store = Store(self.registry / 'shares.sqlite')
        self.private = self.state / 'jobs.json'
        self.lock = threading.Lock()
        self.jobs = json.loads(self.private.read_text()) if self.private.exists() else {}
        self.work = queue.Queue()
        self.stopping = threading.Event()
        self.active_container = None
        for share in self.store.list():
            if share['status'] in ('queued', 'preparing') and not share['revoked'] and share['expires'] > time.time():
                self.work.put(share['id'])
        threading.Thread(target=self.worker, daemon=True).start()

    def jelly(self, path):
        # Read the operator-owned integration token only in the private manager.
        settings = json.loads((Path.home() / 'media-downloads/config/seerr/settings.json').read_text())
        request = urllib.request.Request('http://127.0.0.1:8096/' + path,
                headers={'X-Emby-Token': settings['jellyfin']['apiKey']})
        return json.load(urllib.request.urlopen(request, timeout=30))

    def movies(self):
        return [{'id': item['Id'], 'title': item['Name'], 'year': item.get('ProductionYear')}
                for item in self.jelly('Items?Recursive=true&IncludeItemTypes=Movie&SortBy=SortName')['Items']]

    def create(self, item_id, profile, hours):
        if not isinstance(item_id, str) or not re.fullmatch(r'[0-9a-f]{32}', item_id):
            raise ValueError('Select a movie from your library.')
        if profile not in ('720p', '1080p') or not isinstance(hours, int) or hours not in (6, 24, 48, 168):
            raise ValueError('Choose a supported quality and link lifetime.')
        if len([s for s in self.store.list() if not s['revoked'] and s['expires'] > time.time()]) >= 20:
            raise ValueError('Revoke an existing link before creating another (20 active links maximum).')
        item = self.jelly('Items/' + item_id)
        source = library_source(item)
        if shutil.disk_usage(self.media).free < 15 * 1024 ** 3:
            raise ValueError('At least 15 GiB of free server storage is required.')
        share_id, token = self.store.create(item['Name'], profile, hours)
        with self.lock:
            self.jobs[share_id] = {'source': source, 'duration': item.get('RunTimeTicks', 0) / 10000000}
            tmp = self.private.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.jobs))
            tmp.chmod(0o600)
            tmp.replace(self.private)
        self.work.put(share_id)
        return {'id': share_id, 'url': PUBLIC_ORIGIN + '/watch/#' + token}

    def worker(self):
        while not self.stopping.is_set():
            try:
                share_id = self.work.get(timeout=60)
            except queue.Empty:
                self.cleanup()
                continue
            try:
                self.prepare(share_id)
            except Exception as error:
                self.store.update(share_id, status='queued' if self.stopping.is_set() else 'error')
                print('Share preparation failed: ' + type(error).__name__, flush=True)
            finally:
                self.work.task_done()

    def cleanup(self):
        for share in self.store.list():
            if share['revoked'] or share['expires'] <= time.time():
                (self.media / (share['id'] + '.mp4')).unlink(missing_ok=True)

    def prepare(self, share_id):
        share = self.store.get(share_id)
        if not share:
            return
        job = self.jobs[share_id]
        # Revalidate after restart, before invoking FFmpeg. Never use a shell.
        library_source({'Type': 'Movie', 'Path': job['source']})
        height, bitrate = (720, '2500k') if share['profile'] == '720p' else (1080, '4000k')
        pending = self.media / (share_id + '.pending.mp4')
        self.store.update(share_id, status='preparing', progress=0)
        container = 'movie-share-prepare-' + share_id
        self.active_container = container
        subprocess.run(['docker', 'rm', '-f', container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        args = ['docker', 'run', '--rm', '--name', container, '--network', 'none',
                '--user', '1000:1000', '--read-only', '--cap-drop', 'ALL',
                '--security-opt', 'no-new-privileges', '--memory', '1024m', '--cpus', '2',
                '--mount', 'type=bind,source=/mnt/media/movies,target=/media/movies,readonly',
                '--mount', 'type=bind,source=' + str(self.media) + ',target=/cache/movie-shares',
                '--entrypoint', '/usr/lib/jellyfin-ffmpeg/ffmpeg', 'jellyfin/jellyfin:latest',
                '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-protocol_whitelist', 'file', '-i', job['source'], '-map', '0:v:0', '-map', '0:a:0?',
                '-sn', '-dn', '-map_metadata', '-1', '-vf',
                "scale=w='min(iw," + str(round(height*16/9)) + ")':h='min(ih," + str(height) + ")':force_original_aspect_ratio=decrease:force_divisible_by=2",
                '-c:v', 'libx264', '-threads', '2', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
                '-b:v', bitrate, '-maxrate', bitrate, '-bufsize', '8000k',
                '-c:a', 'aac', '-ac', '2', '-b:a', '128k', '-movflags', '+faststart',
                '-progress', 'pipe:1', '-y', '/cache/movie-shares/' + pending.name]
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        last = 0
        try:
            for line in process.stdout:
                if self.stopping.is_set() or not self.store.get(share_id) or shutil.disk_usage(self.media).free < 5 * 1024 ** 3:
                    subprocess.run(['docker', 'stop', '-t', '5', container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
                    break
                if line.startswith('out_time_us=') and time.monotonic() - last > 3:
                    progress = max(0, int(line.split('=')[1])) / 1000000 / max(job['duration'], 1) * 100
                    progress = min(99, progress)
                    self.store.update(share_id, progress=progress)
                    last = time.monotonic()
            result = process.wait(timeout=60)
            if self.stopping.is_set():
                self.store.update(share_id, status='queued')
                return
            if not self.store.get(share_id):
                return
            if result or not pending.exists() or pending.stat().st_size < 100:
                raise RuntimeError('Preparation failed')
            pending.replace(self.media / (share_id + '.mp4'))
            self.store.update(share_id, status='ready', progress=100)
        finally:
            subprocess.run(['docker', 'rm', '-f', container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
            self.active_container = None
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
            pending.unlink(missing_ok=True)

    def close(self):
        self.stopping.set()
        if self.active_container:
            subprocess.run(['docker', 'stop', '-t', '5', self.active_container],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)


def library_source(item):
    if item.get('Type') != 'Movie':
        raise ValueError('Only movies can be shared.')
    path = Path(item.get('Path', ''))
    try:
        relative = path.relative_to('/media/movies')
        source = (Path('/mnt/media/movies') / relative).resolve(strict=True)
        source.relative_to(Path('/mnt/media/movies').resolve(strict=True))
        if not source.is_file() or '..' in relative.parts:
            raise ValueError()
    except (ValueError, OSError):
        raise ValueError('Movie must be a local file in the movie library.') from None
    return str(path)


def dashboard_authorization():
    path = Path.home() / '.local/share/homelab-dashboard/login.py'
    spec = importlib.util.spec_from_file_location('dashboard_login', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.authorization().decode('ascii')


class Admin(Public):
    def request_path(self):
        # Accept either prefix-preserving or prefix-stripping private proxies.
        return self.path if self.path.startswith(BASE) else BASE + self.path

    def authenticated(self):
        if self.headers.get('Tailscale-Funnel-Request'):
            return False
        if self.headers.get('Host') not in ('homeserver.tail7acae5.ts.net', '127.0.0.1:8891', 'localhost:8891'):
            return False
        return compare_digest(self.headers.get('Authorization', '').encode('latin-1'),
                              self.server.authorization.encode('ascii'))

    def access(self):
        if self.authenticated():
            return True
        self.reply(401, {'error': 'Sign in with your Mount Olympus login.'},
                   extra={'WWW-Authenticate': 'Basic realm="HomeLab", charset="UTF-8"'})
        return False

    def do_GET(self):
        if not self.access():
            return
        path = self.request_path()
        assets = {BASE: ('admin.html', 'text/html; charset=utf-8'),
                  BASE + '/': ('admin.html', 'text/html; charset=utf-8'),
                  BASE + '/admin.js': ('admin.js', 'text/javascript'),
                  BASE + '/style.css': ('style.css', 'text/css')}
        if path in assets:
            name, mime = assets[path]
            return self.reply(200, (ROOT / name).read_bytes(), mime)
        if path == BASE + '/api/movies':
            try:
                return self.reply(200, self.server.manager.movies())
            except Exception:
                return self.reply(503, {'error': 'Your movie library is temporarily unavailable.'})
        if path == BASE + '/api/shares':
            rows = [{k: row[k] for k in ('id', 'title', 'profile', 'expires', 'created', 'status', 'progress', 'revoked')}
                    for row in self.server.manager.store.list()]
            return self.reply(200, rows)
        self.denied()

    def do_POST(self):
        if not self.access():
            return
        path = self.request_path()
        wanted_origin = ORIGIN if self.headers.get('Host') == 'homeserver.tail7acae5.ts.net' else 'http://' + self.headers.get('Host', '')
        if self.headers.get('Origin') != wanted_origin or self.headers.get('X-Movie-Share') != '1':
            return self.reply(403, {'error': 'Reload the private movie links page.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if size <= 0 or size > 2048 or self.headers.get_content_type() != 'application/json' or self.headers.get('Transfer-Encoding'):
                raise ValueError('Invalid request')
            value = json.loads(self.rfile.read(size))
            if path == BASE + '/api/shares':
                result = self.server.manager.create(value.get('movieId'), value.get('profile'), value.get('hours'))
                return self.reply(201, result)
            match = re.fullmatch(BASE + r'/api/shares/([0-9a-f]{32})/revoke', path)
            if match:
                self.server.manager.store.update(match[1], revoked=1)
                return self.reply(200, {'revoked': True})
            return self.denied()
        except ValueError as error:
            return self.reply(400, {'error': str(error)[:250]})
        except Exception:
            return self.reply(503, {'error': 'Unable to create this link. Please try again.'})


if __name__ == '__main__':
    os.umask(0o077)
    app = BoundedServer(('127.0.0.1', 8891), Admin)
    app.authorization, app.manager = dashboard_authorization(), Manager()
    def stop(*args):
        app.manager.close()
        raise SystemExit()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print('Private movie link manager started', flush=True)
    app.serve_forever()
