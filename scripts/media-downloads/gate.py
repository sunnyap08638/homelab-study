"""Quarantine downloaded files, scan a private copy, then request an explicit import.

The library managers never mount the incoming directory. Large videos receive
overlapping byte-chunk scans because ClamAV cannot scan whole files above 2 GiB.
That limitation is recorded in each report; an approval is not a safety guarantee.
"""
import hashlib
import http.cookiejar
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

VIDEO = {'.mkv', '.mp4', '.m4v', '.avi', '.mov', '.webm'}
SUBTITLE = {'.srt', '.ass', '.ssa', '.sub', '.idx'}
IGNORED = {'.nfo', '.txt', '.jpg', '.jpeg', '.png'}
CHUNK = 512 * 1024 * 1024
OVERLAP = 1024 * 1024
RESERVE = 20 * 1024 ** 3


class Held(Exception):
    pass


def relative_file(name):
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or any(p in ('..', '.') for p in path.parts):
        raise Held('Unsafe torrent path')
    if '\\' in name or any(ord(c) < 32 or 0x202a <= ord(c) <= 0x202e for c in name):
        raise Held('Unsafe filename characters')
    if path.suffix.lower() not in VIDEO | SUBTITLE | IGNORED:
        raise Held('Disallowed file type: ' + path.suffix.lower()[:20])
    return Path(*path.parts)


def atomic_json(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2) + '\n')
    tmp.replace(path)


def command(args, timeout=600):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def scan_file(path, database):
    """Return the actual coverage; fail on detection, errors, time/size limits."""
    def scan(target):
        result = command(['clamscan', '--database=' + str(database), '--no-summary',
                          '--max-filesize=1024M', '--max-scansize=1536M',
                          '--max-scantime=300000', '--alert-exceeds-max=yes',
                          '--alert-encrypted=yes', str(target)])
        if result.returncode != 0:
            raise Held('Malware detected, scan limit reached, or antivirus scan failed')
    if path.stat().st_size <= CHUNK:
        scan(path)
        return 'whole-file'
    with tempfile.TemporaryDirectory() as scratch:
        piece = Path(scratch) / ('chunk' + path.suffix)
        with path.open('rb') as source:
            offset = 0
            while offset < path.stat().st_size:
                source.seek(offset)
                data = source.read(CHUNK)
                piece.write_bytes(data)
                del data
                scan(piece)
                offset += CHUNK - OVERLAP
    return 'overlapping-byte-chunks; limited container-aware inspection'


def probe(path):
    result = command(['ffprobe', '-v', 'error', '-protocol_whitelist', 'file',
                      '-show_entries', 'stream=codec_type:format=duration,format_name',
                      '-of', 'json', str(path)], timeout=120)
    try:
        info = json.loads(result.stdout)
        if result.returncode or not any(s.get('codec_type') == 'video' for s in info['streams']):
            raise ValueError()
        if float(info.get('format', {}).get('duration', 0)) <= 0:
            raise ValueError()
        containers = set(info.get('format', {}).get('format_name', '').split(','))
        if not containers.intersection({'matroska', 'webm', 'mov', 'mp4', 'm4a', '3gp', '3g2', 'mj2', 'avi'}):
            raise ValueError()
    except (ValueError, KeyError):
        raise Held('Video metadata validation failed') from None


class Gate:
    def __init__(self, root=Path('/state'), downloads=Path('/downloads')):
        self.root = root
        self.downloads = downloads
        self.secrets = json.loads(Path('/run/secrets/media.json').read_text())
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.database = root / 'database'
        self.database.mkdir(exist_ok=True)

    def qbit(self, endpoint, params=None):
        url = 'http://qbittorrent:8080/api/v2/' + endpoint
        data = urllib.parse.urlencode(params).encode() if params is not None else None
        req = urllib.request.Request(url, data=data)
        with self.opener.open(req, timeout=30) as response:
            body = response.read().decode()
        return json.loads(body) if body.startswith(('[', '{')) else body

    def api(self, app, endpoint, data=None):
        port = {'radarr': 7878, 'sonarr': 8989}[app]
        req = urllib.request.Request(f'http://{app}:{port}/api/v3/{endpoint}',
            data=json.dumps(data).encode() if data is not None else None,
            headers={'X-Api-Key': self.secrets[app + '_api'], 'Content-Type': 'application/json'})
        return json.load(urllib.request.urlopen(req, timeout=60))

    def update_database(self):
        stamp = self.root / 'database-update.json'
        previous = json.loads(stamp.read_text()).get('at', 0) if stamp.exists() else 0
        if time.time() - previous < 24 * 3600:
            return
        config = self.root / 'freshclam.conf'
        config.write_text(f'DatabaseDirectory {self.database}\nDatabaseMirror database.clamav.net\n'
                          'DatabaseOwner clamav\nConnectTimeout 30\nReceiveTimeout 60\n')
        result = command(['freshclam', '--config-file=' + str(config), '--stdout'], timeout=900)
        if result.returncode:
            raise Held('Antivirus definitions could not be refreshed; imports held')
        atomic_json(stamp, {'at': time.time()})

    def inspect(self, torrent, report):
        key = torrent['hash']
        if len(key) not in (40, 64) or any(c not in '0123456789abcdef' for c in key):
            raise Held('Invalid torrent identifier')
        app = {'movies': 'radarr', 'tv': 'sonarr'}[torrent['category']]
        self.qbit('torrents/stop', {'hashes': key})
        files = [f for f in self.qbit('torrents/files?hash=' + key) if f['priority'] != 0]
        if not files or any(f['progress'] < 1 for f in files):
            raise Held('Torrent files are incomplete')
        save = Path(torrent['save_path'])
        try:
            save_relative = save.relative_to('/inbox')
        except ValueError:
            raise Held('Unexpected download directory') from None
        incoming = self.downloads / 'incoming'
        source = incoming / save_relative
        selected = []
        for entry in files:
            rel = relative_file(entry['name'])
            item = source / rel
            if item.is_symlink() or not item.is_file() or not item.resolve().is_relative_to(incoming.resolve()):
                raise Held('File is missing or leaves quarantine')
            if any(p.is_symlink() for p in item.parents if p.is_relative_to(incoming)):
                raise Held('Symlinks are not accepted')
            if item.stat().st_size != entry['size']:
                raise Held('File size differs from torrent manifest')
            selected.append((item, rel))
        if not any(rel.suffix.lower() in VIDEO for _, rel in selected):
            raise Held('No supported video in download')
        total = sum(p.stat().st_size for p, _ in selected)
        if shutil.disk_usage(self.downloads).free < total * 2 + RESERVE:
            raise Held('Insufficient space for quarantine, import, and 20 GiB reserve')
        pending = self.downloads / 'staging' / key
        approved = self.downloads / 'approved' / key
        if approved.exists():
            raise Held('Approved folder already exists; review the previous import')
        if pending.exists():
            shutil.rmtree(pending)
        pending.mkdir(parents=True)
        checks = []
        for src, rel in selected:
            dst = pending / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            # An independent copy prevents later torrent rechecks from changing approved bytes.
            shutil.copyfile(src, dst)
            coverage = scan_file(dst, self.database)
            if rel.suffix.lower() in VIDEO:
                probe(dst)
            with dst.open('rb') as data:
                digest = hashlib.file_digest(data, 'sha256').hexdigest()
            checks.append({'file': str(rel), 'sha256': digest,
                           'antivirusCoverage': coverage, 'videoValidated': rel.suffix.lower() in VIDEO})
            # Text and images are checked but never sent to the library manager.
            if rel.suffix.lower() in IGNORED:
                dst.unlink()
        approved.parent.mkdir(exist_ok=True)
        pending.rename(approved)
        report.update(status='checked', files=checks, approvedAt=time.time())
        atomic_json(self.root / (key + '.json'), report)
        name = 'DownloadedMoviesScan' if app == 'radarr' else 'DownloadedEpisodesScan'
        result = self.api(app, 'command', {'name': name, 'path': '/data/downloads/approved/' + key,
                                         'downloadClientId': key.upper(), 'importMode': 'copy'})
        report.update(status='import-submitted', commandId=result['id'], app=app)
        self.qbit('torrents/addTags', {'hashes': key, 'tags': 'safety-checks-passed'})
        self.qbit('torrents/removeTags', {'hashes': key, 'tags': 'safety-checking'})
        self.qbit('torrents/start', {'hashes': key})

    def track_import(self, key, report):
        """Reconcile an import against history; command completion alone proves nothing."""
        app = report['app']
        history = self.api(app, 'history?pageSize=100&sortKey=date&sortDirection=descending&downloadId=' + key.upper())
        imports = [event for event in history.get('records', [])
                   if str(event.get('downloadId', '')).lower() == key.lower()
                   and event.get('eventType') == 'downloadFolderImported']
        if imports:
            sources = {event.get('data', {}).get('droppedPath') or event.get('sourceTitle')
                       for event in imports}
            expected = sum(bool(item.get('videoValidated')) for item in report.get('files', []))
            report.update(status='imported' if len(sources) >= expected else 'partially-imported',
                          importedFileCount=len(sources), confirmedAt=time.time())
            return
        try:
            result = self.api(app, 'command/' + str(report['commandId']))
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            report.update(status='import-review', reason='Import command expired without an import history record')
            return
        report['commandStatus'] = result['status']
        report['commandResult'] = result.get('result')
        if result['status'] in ('completed', 'failed', 'aborted', 'cancelled'):
            if result.get('result') != 'successful':
                report.update(status='import-review', reason='Library manager did not import the checked files')
            elif result['status'] == 'completed':
                report.update(status='import-review', reason='Command completed but no imported file was confirmed')

    def tick(self):
        self.qbit('auth/login', {'username': 'sunny', 'password': self.secrets['password']})
        for app in ('radarr', 'sonarr'):
            if self.api(app, 'config/downloadclient').get('enableCompletedDownloadHandling'):
                raise Held('Automatic import was enabled; disable it before continuing')
        for torrent in self.qbit('torrents/info'):
            if torrent['category'] not in ('movies', 'tv') or torrent['progress'] < 1:
                continue
            key = torrent['hash']
            if len(key) not in (40, 64) or any(c not in '0123456789abcdef' for c in key):
                continue
            path = self.root / (key + '.json')
            if path.exists():
                report = json.loads(path.read_text())
                if report['status'] == 'import-submitted':
                    try:
                        self.track_import(key, report)
                        report.pop('trackingError', None)
                    except Exception as error:
                        # One failed/expired command must not block unrelated downloads.
                        report['trackingError'] = type(error).__name__
                    atomic_json(path, report)
                continue
            report = {'hash': key, 'category': torrent['category'], 'at': time.time(), 'status': 'checking'}
            atomic_json(path, report)
            try:
                self.qbit('torrents/addTags', {'hashes': key, 'tags': 'safety-checking'})
                self.inspect(torrent, report)
            except Exception as error:
                report.update(status='held', reason=str(error) if isinstance(error, Held) else type(error).__name__)
                self.qbit('torrents/stop', {'hashes': key})
                self.qbit('torrents/addTags', {'hashes': key, 'tags': 'safety-held'})
                self.qbit('torrents/removeTags', {'hashes': key, 'tags': 'safety-checking'})
            finally:
                atomic_json(path, report)
                print(json.dumps({'hash': key, 'status': report['status'], 'reason': report.get('reason')}))

    def run(self):
        while True:
            try:
                self.update_database()
                self.tick()
                atomic_json(self.root / 'health.json', {'at': time.time(), 'ready': True})
            except Exception as error:
                reason = str(error) if isinstance(error, Held) else type(error).__name__
                atomic_json(self.root / 'health.json', {'at': time.time(), 'ready': False, 'reason': reason})
                print('Imports held: ' + reason, flush=True)
            time.sleep(30)


if __name__ == '__main__':
    Gate().run()
