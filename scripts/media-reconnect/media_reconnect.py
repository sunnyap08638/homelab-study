#!/usr/bin/python3 -I
"""Recover one known media filesystem and refresh stale running media containers."""

import json
import os
from pathlib import Path
import stat
import subprocess
import sys


UUID = '01414ae6-893b-4ff9-bc95-d2270828a4eb'
DEVICE = Path('/dev/disk/by-uuid') / UUID
TARGET = Path('/mnt/media')
MOUNT_UNIT = 'mnt-media.mount'
APPS = {
    'jellyfin': {'/mnt/media/movies': '/media/movies', '/mnt/media/tv': '/media/tv'},
    'navidrome': {'/mnt/media/music': '/music'},
}


def run(*args, check=True):
    return subprocess.run(args, text=True, capture_output=True, check=check, timeout=120)


def validate_fstab(text):
    entries = [line.partition('#')[0].split() for line in text.splitlines()]
    rows = [row for row in entries if len(row) >= 3 and row[1] == str(TARGET)]
    if len(rows) != 1 or rows[0][0] != 'UUID=' + UUID or rows[0][2] != 'ext4':
        raise ValueError('The configured media mount no longer matches the expected UUID and filesystem')


def mounted_uuid():
    result = run('/usr/bin/findmnt', '-rn', '-o', 'UUID', '--mountpoint', str(TARGET), check=False)
    if result.returncode == 1:
        return None
    if result.returncode != 0:
        raise ValueError('Could not inspect the media mount')
    value = result.stdout.strip()
    if value != UUID:
        raise ValueError('A different filesystem occupies the media mount; refusing to change it')
    return value


def docker(*args, check=True):
    return run('/usr/bin/docker', '--host', 'unix:///var/run/docker.sock', *args, check=check)


def stale_app_mounts(name):
    result = docker('inspect', name, check=False)
    if result.returncode:
        return False  # Missing/stopped applications are not started by this recovery job.
    info = json.loads(result.stdout)[0]
    if not info.get('State', {}).get('Running'):
        return False
    actual = {item['Source']: item['Destination'] for item in info.get('Mounts', []) if item.get('Type') == 'bind'}
    for source, target in APPS[name].items():
        if actual.get(source) != target:
            continue  # Do not touch applications whose configured media paths have changed.
        host_device = os.stat(source).st_dev
        observed = docker('exec', name, 'stat', '-c', '%d', target, check=False)
        if observed.returncode or observed.stdout.strip() != str(host_device):
            return True
    return False


def recover():
    validate_fstab(Path('/etc/fstab').read_text())
    if not DEVICE.exists():
        return {'device_present': False, 'mounted': False, 'remounted': False, 'restarted': []}
    if not stat.S_ISBLK(DEVICE.stat().st_mode):
        raise ValueError('The expected media device is not a block device')
    restored = False
    if mounted_uuid() is None:
        run('/usr/bin/systemctl', 'reset-failed', MOUNT_UNIT, check=False)
        run('/usr/bin/systemctl', 'start', MOUNT_UNIT)
        if mounted_uuid() != UUID:
            raise ValueError('The expected media filesystem did not mount successfully')
        restored = True
    restarted = []
    for name in APPS:
        if stale_app_mounts(name):
            docker('restart', '--timeout', '30', name)
            if stale_app_mounts(name):
                raise ValueError(f'{name} still has a stale media mount after restart')
            restarted.append(name)
    return {'device_present': True, 'mounted': True, 'remounted': restored, 'restarted': restarted}


def main():
    if len(sys.argv) != 1 or os.geteuid() != 0:
        raise SystemExit('Run this fixed recovery helper as root without arguments')
    try:
        result = recover()
        if result['remounted'] or result['restarted']:
            print(json.dumps(result), flush=True)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        # Do not print Docker inspect output, environment, or credentials.
        print('Media recovery failed: ' + (str(error) if isinstance(error, ValueError) else type(error).__name__), file=sys.stderr)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
