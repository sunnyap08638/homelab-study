"""Install in ~/media-downloads on the Ubuntu media host. Secrets stay there."""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import xml.etree.ElementTree as ET

EXPECTED_UUID = '01414ae6-893b-4ff9-bc95-d2270828a4eb'


def main():
    actual = subprocess.check_output(['findmnt', '-rn', '-o', 'UUID', '--mountpoint', '/mnt/media'], text=True).strip()
    if actual != EXPECTED_UUID or os.getuid() != 1000:
        raise SystemExit('Expected media drive and sunny UID 1000 are required')
    target = Path.home() / 'media-downloads'
    target.mkdir(mode=0o700, exist_ok=True)
    target.chmod(0o700)
    source = Path(__file__).resolve().parent
    for name in ('compose.yaml', 'Dockerfile', '.dockerignore', 'gate.py', 'configure.py', 'supervisor.py'):
        if source != target:
            shutil.copyfile(source / name, target / name)
    for app in ('qbittorrent', 'radarr', 'sonarr', 'prowlarr', 'seerr', 'gate'):
        (target / 'config' / app).mkdir(parents=True, exist_ok=True)
    for folder in ('incoming/movies', 'incoming/tv', 'approved', 'staging'):
        (Path('/mnt/media/downloads') / folder).mkdir(parents=True, exist_ok=True)
    private = target / 'secrets.json'
    if not private.exists():
        value = {'password': secrets.token_urlsafe(24), **{
            app + '_api': secrets.token_hex(16) for app in ('radarr', 'sonarr', 'prowlarr')}}
        private.write_text(json.dumps(value, indent=2) + '\n')
    private.chmod(0o600)
    value = json.loads(private.read_text())
    for app, port in (('radarr', 7878), ('sonarr', 8989), ('prowlarr', 9696)):
        path = target / 'config' / app / 'config.xml'
        if path.exists():
            continue
        root = ET.Element('Config')
        for key, val in {'BindAddress': '*', 'Port': str(port), 'SslPort': str(port+1),
                         'EnableSsl': 'False', 'LaunchBrowser': 'False', 'ApiKey': value[app+'_api'],
                         'AuthenticationMethod': 'External', 'AuthenticationRequired': 'Enabled',
                         'InstanceName': app.title(), 'UpdateMechanism': 'Docker', 'UrlBase': ''}.items():
            ET.SubElement(root, key).text = val
        ET.ElementTree(root).write(path, encoding='unicode')
        path.chmod(0o600)
    addresses = subprocess.check_output(['tailscale', 'ip', '-4'], text=True).strip().splitlines()
    if len(addresses) != 1 or not addresses[0].startswith('100.'):
        raise SystemExit('One Tailscale IPv4 address is required')
    (target / '.env').write_text('TAILNET_IP=' + addresses[0] + '\n')
    (target / '.env').chmod(0o600)
    subprocess.run(['docker', 'compose', 'config', '--quiet'], cwd=target, check=True)
    subprocess.run(['docker', 'compose', 'build', 'gate'], cwd=target, check=True)
    # Gate starts only after downloader connections and automatic-import settings are configured.
    subprocess.run(['docker', 'compose', 'up', '-d', 'qbittorrent', 'radarr', 'sonarr', 'prowlarr', 'seerr'], cwd=target, check=True)
    print('Containers started; run configure.py next. Admin password is in ~/media-downloads/secrets.json.')


if __name__ == '__main__':
    main()
