#!/usr/bin/env python3
"""Install a pinned official Codex package for the current Linux user."""
import hashlib
import os
from pathlib import Path
import platform
import subprocess
import tarfile
import tempfile
import urllib.request

VERSION = "0.172.0"
SHA256 = "63e3b00065ed7f62166d0522e17f663cb866a31d80d03e63365482ed34a1d991"
URL = (
    f"https://github.com/openai/codex/releases/download/rust-v{VERSION}/"
    "codex-package-x86_64-unknown-linux-musl.tar.gz"
)


def main():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("This pinned package requires x86_64 Linux.")
    os.umask(0o077)
    home = Path.home()
    root = home / ".local/share/codex-homelab"
    root.mkdir(parents=True, exist_ok=True)
    archive = root / f"codex-package-{VERSION}.tar.gz"
    # Reuse the initial verified download if present; verify again below.
    initial = Path(f"/tmp/codex-package-{VERSION}.tar.gz")
    if not archive.exists():
        if initial.is_file():
            import shutil
            shutil.copyfile(initial, archive)
        else:
            partial = archive.with_suffix(".partial")
            with urllib.request.urlopen(URL, timeout=60) as response, partial.open("wb") as out:
                import shutil
                shutil.copyfileobj(response, out)
            partial.replace(archive)
    with archive.open("rb") as source:
        actual = hashlib.file_digest(source, "sha256").hexdigest()
    if actual != SHA256:
        raise SystemExit(f"Package checksum mismatch: {actual}")
    release = root / VERSION
    if not release.exists():
        with tempfile.TemporaryDirectory(prefix="extract-", dir=root) as staging:
            unpacked = Path(staging) / "package"
            with tarfile.open(archive) as package:
                package.extractall(unpacked, filter="data")
            unpacked.rename(release)
    subprocess.run([str(release / "bin/codex"), "--version"], check=True)
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    command = bin_dir / "codex"
    target = release / "bin/codex"
    if command.exists() or command.is_symlink():
        if not command.is_symlink() or command.resolve() != target:
            raise SystemExit(f"Refusing to replace existing command: {command}")
    else:
        command.symlink_to(target)
    state = home / ".codex"
    state.mkdir(mode=0o700, exist_ok=True)
    config = state / "config.toml"
    if not config.exists():
        config.write_text('sandbox_mode = "workspace-write"\napproval_policy = "on-request"\n')
        config.chmod(0o600)
    workspace = home / "codex-workspace"
    workspace.mkdir(exist_ok=True)
    print(f"Installed: {command}")
    print(f"Workspace: {workspace}")
    print("Next: ~/.local/bin/codex login --device-auth")


if __name__ == "__main__":
    main()
