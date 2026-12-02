# Movie and TV requests for Jellyfin

Installed on Ubuntu in `/home/sunny/media-downloads`. Connect Tailscale, then open
[Movies & TV requests](http://100.75.237.37:5055). Watch completed imports in
[Jellyfin](http://100.75.237.37:8096).

Seerr supplies search and requests. Radarr manages movies, Sonarr manages TV,
Prowlarr supplies search sources, and qBittorrent downloads to quarantine.
Only explicit requests trigger downloads. No watchlist imports or library-wide
automatic movie collection has been configured. A requested TV season can fetch
episodes as they become available; new seasons are not automatically monitored.

## First sign-in

Choose **Configure Jellyfin**. The form already supplies `http://`:

| Field | Value |
|---|---|
| Jellyfin URL | `100.75.237.37` |
| Port | `8096` |
| Use SSL | Off |
| URL Base | Empty |
| Email Address | Your email for the local Seerr account |
| Username / Password | Your existing Jellyfin login |

The owner account observed during setup was `SunnyAp`. The first Seerr account
must authenticate with a Jellyfin administrator. Select the existing movie and
TV libraries on the following screen. Radarr and Sonarr are already connected;
finish the setup wizard. The first owner receives admin permissions, including
the ability to choose a quality profile on each request. Other users need the
appropriate advanced-request permissions to change the default profile.

## Request a download

Search for a movie or show and select **Request**. For TV, choose the seasons you
want. Expand **Advanced** and choose **Quality Profile**: `720p`, `1080p`, or
`4K (2160p)`. The default is 1080p. These profiles require the chosen resolution,
exclude remux and camera recordings, and do not automatically upgrade a completed
download. If that resolution is unavailable, the request remains pending.

Verified search sources at installation: YTS for movies and Knaben for movies
and TV. Internet Archive timed out; EZTV and 1337x were blocked by their hosts.
Those failed sources were not added. Search availability does not establish
distribution rights or file safety. Download material you are authorized to use.
Vidbox is not integrated: its public site links third-party streams and a stable
download API has not been established.

## Quarantine and checks

1. qBittorrent writes only to `/mnt/media/downloads/incoming`. Program execution
   hooks are disabled. Executable/script names are excluded from download.
2. The gate checks selected torrent files against a strict extension list and
   rejects unsafe paths, symlinks, archives and unsupported files.
3. It stops the torrent and copies the completed bytes into a private staging
   directory. Changes to the original torrent cannot change the checked copy.
4. ClamAV scans the copies with definitions refreshed daily. Detection, scan
   errors, scan limits, failed definition updates and video validation failures
   hold the download. ffprobe validates a supported video container and stream;
   it is restricted to file access and runs in the unprivileged gate container.
5. The checked tree is promoted to `/mnt/media/downloads/approved`. Text and image
   sidecars are omitted. Only then is a copy import explicitly submitted to Radarr
   or Sonarr. They do not mount the incoming or staging folders, and their normal
   completed-download importer is disabled. Jellyfin mounts only movies and TV.

These checks reduce risk; they cannot certify a file as safe. ClamAV's whole-file
limit is 2 GiB. Files over 512 MiB receive overlapping 512 MiB byte scans, which
cover the bytes but offer less container-aware inspection. Reports explicitly
record that limitation rather than claiming a full whole-file scan. ffprobe checks
metadata, not every decoded frame. Keep media players and containers updated.

In [qBittorrent](http://100.75.237.37:8080), tags show `safety-checking`,
`safety-held`, or `safety-checks-passed`. Passing checks submits an import; it does
not prove the library manager accepted it. The gate records the import command's
status, and reconciles the download ID against actual import history. A completed
command without an imported file is marked `import-review`; an expired command
cannot stop checks on other downloads. Seerr tracks eventual library availability.

Audit reports and definition health are in `~/media-downloads/config/gate/`.
An interrupted or held scan requires review; it is never automatically approved.
After addressing the cause, stop the gate, preserve the report for audit, remove
the associated staging folder and move that hash's report out of the active
report directory before restarting. Do not manually import a held file.

Original torrents seed until ratio 1 or 24 hours, then stop. No download or
approved-file cleanup deletes user data automatically. After verifying an import
in Jellyfin, remove its stopped torrent **with files** in qBittorrent and remove
that hash's approved directory. Library files are independent copies. Capacity
checks reserve 20 GiB and space for staging plus import; copies intentionally
require more disk space than a direct torrent-to-library hardlink setup.

## Operate and update

All new UI ports bind only loopback and Ubuntu's Tailscale address. No public or
LAN listener was added. Tailscale encrypts access to these HTTP interfaces; it
does not act as a torrent exit VPN. Torrent traffic uses the server's normal
internet connection.

Seerr uses your Jellyfin login. Admin UIs use username `sunny` and the generated
password in `~/media-downloads/secrets.json`. Read it privately in a terminal;
do not commit or paste it into a shared chat. Configurations and API tokens stay
outside the development repository.

```sh
ssh codex-homelab
cd ~/media-downloads
systemctl --user status media-downloads
docker compose ps
cat config/gate/health.json
docker compose logs --tail 30 gate
```

The user systemd supervisor starts the stack after boot and stops it if the
expected USB filesystem is absent. It detects stale container bind mounts and
restarts the stack after the drive returns. It requires UUID
`01414ae6-893b-4ff9-bc95-d2270828a4eb`. It does not format disks or alter fstab.

Stop without deleting configuration, downloads, or libraries:

```sh
systemctl --user disable --now media-downloads
```

For initial installation, copy this directory to Ubuntu and run `python3 install.py`
then `python3 configure.py`. Both require sunny UID 1000 and the expected mounted
drive. On updates, stop the supervisor, copy source files without overwriting
`config/`, `.env`, or `secrets.json`, pull reviewed images, build `gate`, run
`configure.py`, and restart the supervisor. The installer never changes Jellyfin's
container or existing media. Image versions/digests can be inspected with Docker;
rolling upstream tags are not automatically pulled in the background.

## Validation

```sh
python3 -m unittest discover -s scripts/media-downloads -p 'test_*.py' -v
cat scripts/media-downloads/live_scan_check.py | ssh codex-homelab 'docker exec -i media-gate python3 -'
```

Unit tests cover traversal, symlinks, executables, scan failure, malformed videos,
copy isolation and overlapping scan coverage. The live test uses a generated
one-second video plus the harmless EICAR antivirus signature and a fake import
API; it never writes into Jellyfin's libraries. An actual requested title was
used on December 1 to validate the complete torrent-to-library path.

December 1 repair: normalize the torrent identifier to the library manager's
uppercase form. Previously Radarr could not associate a lowercase ID with its
grab history, then tried to parse the opaque hash directory as a movie title.
Thirteen tests now cover this normalization, unsuccessful import commands, and
history reconciliation after command expiry, in addition to the scanning checks.
Godzilla Minus One's checked copy retained its recorded SHA-256, imported
successfully, appeared in SunnyAp's Jellyfin movie library, and served a 1024-byte
range with HTTP 206. The other two requests had no releases passing Radarr's rules.
