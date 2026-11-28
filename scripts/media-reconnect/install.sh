#!/bin/bash
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
  echo 'Run this installer with sudo.' >&2
  exit 1
fi
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
/usr/bin/python3 -I - "$source_dir" <<'PY'
import ast, importlib.util, pathlib, sys
path = pathlib.Path(sys.argv[1]) / 'media_reconnect.py'
ast.parse(path.read_text())
spec = importlib.util.spec_from_file_location('media_reconnect', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
module.validate_fstab(pathlib.Path('/etc/fstab').read_text())
PY
backup_dir="/var/backups/homelab-media-reconnect/$(date -u +%Y%m%dT%H%M%SZ)"
install -d -o root -g root -m 0700 "$backup_dir"
for file in /usr/local/sbin/homelab-media-reconnect /etc/systemd/system/homelab-media-reconnect.service /etc/systemd/system/homelab-media-reconnect.timer /etc/udev/rules.d/99-homelab-media-reconnect.rules; do
  if [ -e "$file" ]; then cp -a -- "$file" "$backup_dir/"; fi
done
install -o root -g root -m 0755 "$source_dir/media_reconnect.py" /usr/local/sbin/homelab-media-reconnect
install -o root -g root -m 0644 "$source_dir/homelab-media-reconnect.service" /etc/systemd/system/homelab-media-reconnect.service
install -o root -g root -m 0644 "$source_dir/homelab-media-reconnect.timer" /etc/systemd/system/homelab-media-reconnect.timer
install -o root -g root -m 0644 "$source_dir/99-homelab-media-reconnect.rules" /etc/udev/rules.d/99-homelab-media-reconnect.rules
systemd-analyze verify /etc/systemd/system/homelab-media-reconnect.service /etc/systemd/system/homelab-media-reconnect.timer
udevadm verify /etc/udev/rules.d/99-homelab-media-reconnect.rules
systemctl daemon-reload
udevadm control --reload-rules
device_path=$(udevadm info --query=path --name=/dev/disk/by-uuid/01414ae6-893b-4ff9-bc95-d2270828a4eb)
udevadm trigger --action=change "/sys$device_path"
udevadm settle --timeout=10
systemctl enable --now homelab-media-reconnect.timer
systemctl start homelab-media-reconnect.service
findmnt --mountpoint /mnt/media
echo 'Media reconnection is enabled. Existing fstab and disk data were preserved.'
