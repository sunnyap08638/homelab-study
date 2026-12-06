"""Install two separate movie-sharing processes on the existing Ubuntu host."""
import os
from pathlib import Path
import shutil
import subprocess

from store import Store


def main():
    if os.getuid() != 1000:
        raise SystemExit('Install as sunny (UID 1000).')
    source, target = Path(__file__).resolve().parent, Path.home() / 'movie-share'
    target.mkdir(mode=0o700, exist_ok=True)
    target.chmod(0o700)
    for path in source.iterdir():
        if path.is_file() and path.name != 'install.py' and path.parent != target:
            shutil.copyfile(path, target / path.name)
    state = target / 'state/registry'
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    (target / 'state/socket').mkdir(mode=0o700, exist_ok=True)
    Store(state / 'shares.sqlite')
    subprocess.run(['docker', 'exec', 'jellyfin', 'sh', '-c',
                    'mkdir -p /cache/movie-shares && chown 1000:1000 /cache/movie-shares'], check=True)
    subprocess.run(['docker', 'compose', 'config', '--quiet'], cwd=target, check=True)
    subprocess.run(['docker', 'compose', 'build', '--quiet'], cwd=target, check=True)
    subprocess.run(['docker', 'compose', 'up', '-d'], cwd=target, check=True)
    units = Path.home() / '.config/systemd/user'
    units.mkdir(parents=True, exist_ok=True)
    (units / 'movie-share-manager.service').write_text(
        '[Unit]\nDescription=Private movie link manager\n'
        '[Service]\nType=simple\nWorkingDirectory=' + str(target) + '\n'
        'ExecStart=/usr/bin/python3 -u ' + str(target / 'manager.py') + '\n'
        'UMask=0077\nRestart=on-failure\nRestartSec=10\nTimeoutStopSec=30\n'
        '[Install]\nWantedBy=default.target\n')
    subprocess.run(['systemctl', '--user', 'daemon-reload'], check=True)
    subprocess.run(['systemctl', '--user', 'enable', '--now', 'movie-share-manager'], check=True)
    print('Installed. Public forwarding is not enabled until the isolated endpoint is verified.')


if __name__ == '__main__':
    main()
