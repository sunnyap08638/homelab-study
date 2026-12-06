# Movie-only sharing links

Installed in `/home/sunny/movie-share` on Ubuntu. This runs on the homelab and
reuses the existing Mount Olympus login.

## Activation required

The services are installed; public forwarding is off. Tailscale rejected the
unprivileged route update with `Access denied: serve config denied` and requested
sudo. Run this in your Mac Terminal, entering the Ubuntu sudo password:

```sh
ssh -t codex-homelab 'sudo bash /home/sunny/movie-share/enable-sharing.sh'
```

The bounded helper verifies the player and manager authentication, saves the
existing Tailscale configuration, adds `/movie-shares` to private HTTPS port 443,
and forwards public HTTPS port 10000 only to the movie player. It refuses a
conflicting service on port 10000 and does not grant a persistent operator role.
If Tailscale supplies an Enable Funnel web approval link, review that permission
before approving it. Existing dashboard routes remain private.

After activation:

- Private manager: `https://homeserver.tail7acae5.ts.net/movie-shares/`
- Recipient links: `https://homeserver.tail7acae5.ts.net:10000/watch/#<random-token>`

Public HTTPS routing still needs external verification after activation.
[Tailscale Funnel](https://tailscale.com/docs/features/tailscale-funnel) has
non-configurable bandwidth limits; 720p is the default.

## Use

Open the private manager with Tailscale connected and sign in with your Mount
Olympus account. Choose a movie, 720p or 1080p, and a lifetime of 6, 24, 48 hours
or 7 days. Select **Create link**, then **Copy movie link**. The link is shown only
once; the server stores its SHA-256 hash rather than the bearer token.

A browser-friendly H.264/AAC MP4 prepares in the background. A separate temporary
container has no network, two CPU cores, and a 1 GiB memory limit. Preparation
can take time for a full movie; the page shows progress. Expiry starts at creation.
The recipient can keep the player open while it prepares. They need no account
or Tailscale installation.

Revoke a link in the manager at any time. Each media request checks expiry and
revocation, and ongoing transfers check at least once per half-second of server
processing. Already buffered/saved bytes cannot be recalled. Anyone who has or
is forwarded the link can watch or save that selected video while it is active.
This provides access control, not DRM.

Expired/revoked prepared copies are removed by the private manager. Original
movies are never changed or deleted. Up to 20 active links are allowed. Creation
requires 15 GiB free; preparation stops below 5 GiB. A copy is generated for each
link rather than modifying the original video.

## Isolation

The public process exposes only player assets, token exchange and an authorized
byte-range stream. It has no library listing, Jellyfin proxy, admin route, source
library mount, Jellyfin token, dashboard password or Docker socket.

It runs as UID 1000 in a read-only container with no network interface and all
capabilities dropped. It mounts a read-only public registry (token hashes,
titles, status and expiry), read-only prepared copies, and a writable directory
containing only its local Unix socket. There is no public-player TCP listener.
The dedicated Funnel endpoint forwards only to that socket. The private manager
is loopback-only on 8891 and requires the existing login.

The link token stays in the URL fragment rather than the initial web request.
JavaScript exchanges it in a POST body for a signed, Secure/HttpOnly cookie scoped
to that share. Every media request checks the cookie and current share record.
Requests, cookies and credentials are not logged. The page loads no third-party
assets and sends no referrer information.

Only the private manager reads the existing Jellyfin integration token, lists
movies and validates selected paths inside `/mnt/media/movies`. Mutations require
authentication, matching origin and a custom header; Funnel requests are rejected.

## Operate

```sh
ssh codex-homelab
systemctl --user status movie-share-manager
cd ~/movie-share
docker compose ps
```

Source: `scripts/movie-share/`. Private runtime state: `~/movie-share/state/`.
Prepared copies: `~/jellyfin/cache/movie-shares/`. Keep both outside Git. The
installer preserves state. Updates copy reviewed source files, rebuild/restart
the public container, and restart the manager. Manager restart stops its active
transcoder; unfinished jobs are queued on startup.

Disable only public sharing:

```sh
sudo tailscale funnel --https=10000 off
```

Stop the sharing components:

```sh
systemctl --user disable --now movie-share-manager
cd ~/movie-share
docker compose down
```

## Validation

```sh
python3 -m unittest discover -s scripts/movie-share -p 'test_*.py' -v
```

Ten tests passed on Mac and Ubuntu: one-movie isolation, absent/tampered tokens,
expired/revoked access including existing playback cookies, range seeking,
preparation status, hashed-token storage and library path restrictions.

A real temporary FFmpeg job produced an MP4. The installed endpoint returned
HTTP 206 for video bytes and HTTP 404 after revocation. Test rows and videos were
removed. The generic player was checked in the browser over a temporary SSH
forward; the authenticated admin API loaded 28 movie items. Browser Basic-auth
handling prevented authenticated admin-page QA in the preview tab. Admin UI
interaction and external HTTPS playback need verification after activation.
