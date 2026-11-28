# Media drive reconnection

This package recovers `/mnt/media` for filesystem UUID `01414ae6-893b-4ff9-bc95-d2270828a4eb`.

The USB-device rule starts a fixed recovery service when the matching ext4 partition appears. A persistent system timer checks once per minute and shortly after boot. The helper uses the existing `/etc/fstab` entry and refuses a different disk or filesystem at this path. It does not format disks or change fstab.

After checking the host mount, it compares filesystem device IDs for the known Jellyfin and Navidrome media bind mounts. It restarts only a currently running application with a stale mount. Applications deliberately stopped by the operator remain stopped. Healthy mounts and applications are left running.

Install on the homelab with `sudo bash install.sh`. The installer saves any previous recovery files in `/var/backups/homelab-media-reconnect/`, installs root-owned fixed files, validates systemd/udev syntax, and enables the timer. It adds no sudoers rule or network listener. The disk remains usable with its original fstab entry if this recovery package is disabled.

Check with:

```sh
systemctl status homelab-media-reconnect.timer
systemctl status homelab-media-reconnect.service
journalctl -u homelab-media-reconnect.service
findmnt /mnt/media
```

The oneshot service normally returns to `inactive (dead)` after a successful check; the timer remains active. `Result=success` and `ExecMainStatus=0` indicate a successful check. Missing hardware is skipped and will be checked again on reconnect or the next minute. This handles operating-system recovery once the server and USB device have power; firmware auto-power-on after a server power failure is a separate setting.

Disable automatic recovery with `sudo systemctl disable --now homelab-media-reconnect.timer` and remove `/etc/udev/rules.d/99-homelab-media-reconnect.rules`, then reload udev rules. Disabling this package does not unmount the disk.

Tests: `python3 test_media_reconnect.py` (no root privileges or real mount operations).
