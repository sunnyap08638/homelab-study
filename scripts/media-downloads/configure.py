"""Configure app APIs without printing tokens. Rerunnable; preserves existing items."""
import copy
import http.cookiejar
import json
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent
PORTS = {'radarr': 7878, 'sonarr': 8989, 'prowlarr': 9696}
VERSIONS = {'radarr': 3, 'sonarr': 3, 'prowlarr': 1}
PRIVATE = json.loads((ROOT / 'secrets.json').read_text()) if (ROOT / 'secrets.json').exists() else {}


def api(app, endpoint, body=None, method=None):
    req = urllib.request.Request(f'http://127.0.0.1:{PORTS[app]}/api/v{VERSIONS[app]}/{endpoint}',
        data=json.dumps(body).encode() if body is not None else None,
        headers={'X-Api-Key': PRIVATE[app + '_api'], 'Content-Type': 'application/json'}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            data = response.read()
        return json.loads(data) if data else None
    except urllib.error.HTTPError as error:
        # Avoid dumping fields containing passwords/API keys.
        raise RuntimeError(f'{app} {endpoint}: HTTP {error.code}') from None


def fields(schema, values):
    for field in schema['fields']:
        if field['name'] in values:
            field['value'] = values[field['name']]
    return schema


def wait_ready():
    for app in PORTS:
        for attempt in range(90):
            try:
                api(app, 'system/status')
                break
            except Exception:
                time.sleep(2)
        else:
            raise RuntimeError(app + ' did not start')


def configure_qbit():
    client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def request(endpoint, values=None):
        data = urllib.parse.urlencode(values).encode() if values is not None else None
        req = urllib.request.Request('http://127.0.0.1:8080/api/v2/' + endpoint, data=data)
        try:
            with client.open(req, timeout=30) as response:
                result = response.read().decode()
        except urllib.error.HTTPError as error:
            if endpoint == 'auth/login' and error.code == 401:
                return 'Fails.'
            raise
        return result
    result = request('auth/login', {'username': 'sunny', 'password': PRIVATE['password']})
    if result not in ('Ok.', ''):
        logs = subprocess.check_output(['docker', 'logs', 'media-qbittorrent'], stderr=subprocess.STDOUT, text=True)
        matches = re.findall(r'temporary password is provided for this session: (\S+)', logs)
        if not matches or request('auth/login', {'username': 'admin', 'password': matches[-1]}) not in ('Ok.', ''):
            raise RuntimeError('Could not authenticate to qBittorrent')
    preferences = {'web_ui_username': 'sunny', 'web_ui_password': PRIVATE['password'],
        'save_path': '/inbox/', 'temp_path_enabled': False,
        'queueing_enabled': True, 'max_active_downloads': 2, 'max_active_torrents': 4,
        'max_active_uploads': 2, 'max_ratio_enabled': True, 'max_ratio': 1,
        'max_seeding_time_enabled': True, 'max_seeding_time': 1440,
        'max_ratio_act': 0, 'autorun_enabled': False, 'auto_delete_mode': 0,
        'bypass_local_auth': False, 'bypass_auth_subnet_whitelist_enabled': False,
        'web_ui_csrf_protection_enabled': True, 'web_ui_clickjacking_protection_enabled': True,
        'excluded_file_names_enabled': True,
        'excluded_file_names': '*.exe\n*.scr\n*.com\n*.bat\n*.cmd\n*.ps1\n*.js\n*.vbs\n*.msi\n*.lnk\n*.url\n*.sh\n*.desktop'}
    request('app/setPreferences', {'json': json.dumps(preferences)})
    # Re-authenticate after changing the account.
    request('auth/login', {'username': 'sunny', 'password': PRIVATE['password']})
    categories = json.loads(request('torrents/categories'))
    for category in ('movies', 'tv'):
        if category not in categories:
            request('torrents/createCategory', {'category': category, 'savePath': '/inbox/' + category})
    print('qBittorrent configured: authenticated, two downloads at a time, no program execution')


def quality_profiles(app):
    existing = api(app, 'qualityprofile')
    result = {}
    for resolution in ('720p', '1080p', '2160p'):
        name = '4K (2160p)' if resolution == '2160p' else resolution
        found = next((p for p in existing if p['name'] == name), None)
        if found:
            result[resolution] = found
            continue
        profile = copy.deepcopy(existing[0])
        profile.pop('id', None)
        profile.update(name=name, upgradeAllowed=False)
        allowed = []
        def select(item):
            if 'quality' in item:
                label = item['quality']['name']
                item['allowed'] = resolution in label and any(s in label.lower() for s in ('web', 'bluray', 'hdtv')) and 'remux' not in label.lower()
                if item['allowed']:
                    allowed.append(item['quality']['id'])
            else:
                for child in item.get('items', []):
                    select(child)
                item['allowed'] = any(c['allowed'] for c in item.get('items', []))
        for item in profile['items']:
            select(item)
        if not allowed:
            raise RuntimeError('No qualities for ' + resolution)
        profile['cutoff'] = allowed[-1]
        # Cutoff must reference a containing group when qualities are grouped.
        for item in profile['items']:
            if item.get('items') and any(c.get('quality', {}).get('id') == allowed[-1] for c in item['items']):
                profile['cutoff'] = item['id']
        result[resolution] = api(app, 'qualityprofile', profile)
    media = api(app, 'movie' if app == 'radarr' else 'series')
    used = {item['qualityProfileId'] for item in media}
    defaults = {'Any', 'SD', 'HD-720p', 'HD-1080p', 'Ultra-HD', 'HD - 720p/1080p'}
    for profile in existing:
        if profile['id'] <= 6 and profile['name'] in defaults and profile['id'] not in used:
            api(app, 'qualityprofile/' + str(profile['id']), method='DELETE')
    return result


def configure_manager(app, category, library):
    config = api(app, 'config/host')
    config.update(authenticationMethod='forms', authenticationRequired='enabled',
                  username='sunny', password=PRIVATE['password'], passwordConfirmation=PRIVATE['password'])
    api(app, 'config/host', config, 'PUT')
    config = api(app, 'config/downloadclient')
    config['enableCompletedDownloadHandling'] = False
    api(app, 'config/downloadclient', config, 'PUT')
    config = api(app, 'config/mediamanagement')
    config.update(minFreeSpaceWhenImporting=20480, copyUsingHardlinks=False,
                  importExtraFiles=False, skipFreeSpaceCheckWhenImporting=False)
    api(app, 'config/mediamanagement', config, 'PUT')
    if not any(f['path'] == library for f in api(app, 'rootfolder')):
        api(app, 'rootfolder', {'path': library})
    clients = api(app, 'downloadclient')
    if not any(c['name'] == 'Quarantined qBittorrent' for c in clients):
        schema = next(c for c in api(app, 'downloadclient/schema') if c['implementation'] == 'QBittorrent')
        schema.update(name='Quarantined qBittorrent', enable=True, priority=1,
                      removeCompletedDownloads=False, removeFailedDownloads=False)
        fields(schema, {'host': 'qbittorrent', 'port': 8080, 'useSsl': False, 'username': 'sunny',
                        'password': PRIVATE['password'], 'movieCategory': category, 'tvCategory': category,
                        'category': category})
        api(app, 'downloadclient/test', schema)
        api(app, 'downloadclient', schema)
    profiles = quality_profiles(app)
    print(app + ': quarantine-only imports and 720p / 1080p / 4K profiles configured')
    return profiles


def configure_prowlarr():
    config = api('prowlarr', 'config/host')
    config.update(authenticationMethod='forms', authenticationRequired='enabled', username='sunny',
                  password=PRIVATE['password'], passwordConfirmation=PRIVATE['password'])
    api('prowlarr', 'config/host', config, 'PUT')
    schemas = api('prowlarr', 'applications/schema')
    existing = api('prowlarr', 'applications')
    for app in ('radarr', 'sonarr'):
        if any(x['name'].lower() == app for x in existing):
            continue
        schema = copy.deepcopy(next(x for x in schemas if x['implementation'].lower() == app))
        schema.update(name=app.title(), syncLevel='fullSync')
        fields(schema, {'prowlarrUrl': 'http://prowlarr:9696',
                        'baseUrl': f'http://{app}:{PORTS[app]}', 'apiKey': PRIVATE[app+'_api']})
        api('prowlarr', 'applications/test', schema)
        api('prowlarr', 'applications', schema)
    indexers = api('prowlarr', 'indexer')
    templates = api('prowlarr', 'indexer/schema')
    for name in ('Internet Archive', 'YTS', 'Knaben', 'EZTV'):
        if any(x['name'] == name for x in indexers):
            continue
        template = next(x for x in templates if x['name'] == name)
        schema = copy.deepcopy(template)
        schema.update(enable=True, appProfileId=1, priority=25)
        fields(schema, {'baseUrl': template['indexerUrls'][0],
                        'baseSettings.queryTimeout': 20,
                        'torrentBaseSettings.appMinimumSeeders': 2,
                        'torrentBaseSettings.preferMagnetUrl': True})
        try:
            api('prowlarr', 'indexer/test', schema)
            api('prowlarr', 'indexer', schema)
            print('Search source connected: ' + name, flush=True)
        except RuntimeError:
            print('Search source unavailable; left unconfigured: ' + name, flush=True)
    api('prowlarr', 'command', {'name': 'ApplicationIndexerSync'})
    return {'indexers': [x['name'] for x in api('prowlarr', 'indexer')]}


def configure_seerr(profiles):
    path = ROOT / 'config/seerr/settings.json'
    if not path.exists():
        raise RuntimeError('Seerr has not generated settings yet')
    subprocess.run(['docker', 'compose', 'stop', 'seerr'], cwd=ROOT, check=True)
    value = json.loads(path.read_text())
    address = (ROOT / '.env').read_text().strip().split('=', 1)[1]
    value['main'].update(applicationTitle='Movies & TV', applicationUrl=f'http://{address}:5055',
                         newPlexLogin=False, partialRequestsEnabled=True)
    # Keep first-run Jellyfin authentication in the supported setup flow.
    if not value['public']['initialized']:
        value['jellyfin'].update(ip='', port=8096, useSsl=False,
                                 externalHostname=f'http://{address}:8096')
    for app in ('radarr', 'sonarr'):
        if value.get(app):
            continue
        profile = profiles[app]['1080p']
        setting = {'id': 0, 'name': app.title(), 'hostname': app, 'port': PORTS[app],
                   'apiKey': PRIVATE[app+'_api'], 'useSsl': False, 'baseUrl': '',
                   'activeProfileId': profile['id'], 'activeProfileName': profile['name'],
                   'activeDirectory': '/data/movies' if app == 'radarr' else '/data/tv',
                   'tags': [], 'is4k': False, 'isDefault': True, 'syncEnabled': True,
                   'preventSearch': False, 'tagRequests': False, 'overrideRule': [],
                   'externalUrl': f'http://{address}:{PORTS[app]}'}
        if app == 'radarr':
            setting['minimumAvailability'] = 'released'
        else:
            setting.update(seriesType='standard', animeSeriesType='standard',
                           enableSeasonFolders=True, monitorNewItems='none')
        value[app] = [setting]
    path.write_text(json.dumps(value, indent=2) + '\n')
    path.chmod(0o600)
    subprocess.run(['docker', 'compose', 'up', '-d', 'seerr'], cwd=ROOT, check=True)


def main():
    wait_ready()
    configure_qbit()
    profiles = {app: configure_manager(app, category, library) for app, category, library in (
        ('radarr', 'movies', '/data/movies'), ('sonarr', 'tv', '/data/tv'))}
    sources = configure_prowlarr()
    configure_seerr(profiles)
    subprocess.run(['docker', 'compose', 'up', '-d', 'gate'], cwd=ROOT, check=True)
    install_supervisor()
    print(json.dumps({'profiles': {k: {r: p['id'] for r, p in v.items()} for k, v in profiles.items()}, **sources}))


def install_supervisor():
    units = Path.home() / '.config/systemd/user'
    units.mkdir(parents=True, exist_ok=True)
    (units / 'media-downloads.service').write_text(
        '[Unit]\nDescription=Movie and TV downloader with media drive checks\n'
        '[Service]\nType=simple\nWorkingDirectory=' + str(ROOT) + '\n'
        'ExecStart=/usr/bin/python3 -u ' + str(ROOT / 'supervisor.py') + '\n'
        'ExecStop=/usr/bin/docker compose stop\nTimeoutStopSec=120\nRestart=on-failure\nRestartSec=30\n'
        '[Install]\nWantedBy=default.target\n')
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    subprocess.run(['systemctl', '--user', 'enable', '--now', 'media-downloads.service'], check=True)


if __name__ == '__main__':
    main()
