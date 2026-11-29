"""Keep this stack attached to the expected USB media drive, including after boot."""
import os
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parent
UUID = '01414ae6-893b-4ff9-bc95-d2270828a4eb'
MOUNTS = {'media-qbittorrent': {'/mnt/media/downloads/incoming': '/inbox'},
          'media-radarr': {'/mnt/media/movies': '/data/movies', '/mnt/media/downloads/approved': '/data/downloads/approved'},
          'media-sonarr': {'/mnt/media/tv': '/data/tv', '/mnt/media/downloads/approved': '/data/downloads/approved'},
          'media-gate': {'/mnt/media/downloads': '/downloads'}}


def run(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=120, cwd=ROOT)


def drive_ready():
    found = run('findmnt', '-rn', '-o', 'UUID', '--mountpoint', '/mnt/media')
    return found.returncode == 0 and found.stdout.strip() == UUID and Path('/dev/disk/by-uuid', UUID).exists()


def stale():
    for container, mounts in MOUNTS.items():
        for host, inside in mounts.items():
            result = run('docker', 'exec', container, 'stat', '-c', '%d', inside)
            if result.returncode == 0 and result.stdout.strip() != str(os.stat(host).st_dev):
                return True
    return False


def main():
    while True:
        try:
            reconcile()
        except Exception as error:
            run('docker', 'compose', 'stop')
            print('Supervisor check failed: ' + type(error).__name__, flush=True)
        time.sleep(30)


def reconcile():
    if not drive_ready():
        run('docker', 'compose', 'stop')
        print('Media drive absent or wrong UUID; downloader stack stopped', flush=True)
        return
    if stale():
        run('docker', 'compose', 'stop')
    if shutil.disk_usage('/mnt/media').free < 20 * 1024 ** 3:
        run('docker', 'compose', 'stop', 'qbittorrent', 'gate')
        run('docker', 'compose', 'up', '-d', '--no-build', 'seerr', 'prowlarr', 'radarr', 'sonarr')
        print('Under 20 GiB free; downloads and scans stopped', flush=True)
        return
    result = run('docker', 'compose', 'up', '-d', '--no-build')
    if result.returncode:
        print('Could not start all media services', flush=True)


if __name__ == '__main__':
    main()
