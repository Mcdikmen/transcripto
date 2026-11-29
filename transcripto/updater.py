"""Update check against GitHub Releases and one-click self-update for the installed build.

Only one anonymous request is made (the latest-release endpoint); nothing about the user is
sent. The installed build downloads the new Setup.exe, verifies it against the SHA-256 digest
GitHub publishes for release assets, runs it silently and lets it relaunch the app.
Portable and source installs are pointed to the release page instead.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import __version__
from .config import APP_DIR, FROZEN

log = logging.getLogger(__name__)

GITHUB_REPO = "Mcdikmen/transcripto"  # forks: point this at your own repository
LATEST_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases/latest"
USER_AGENT = f"Transcripto/{__version__}"
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "Transcripto-update"


@dataclass
class UpdateInfo:
    version: str
    page_url: str
    setup_url: str = ""
    setup_name: str = ""
    setup_size: int = 0
    sha256: str = ""  # from GitHub's asset digest; empty when not published


def parse_version(text: str) -> tuple[int, ...]:
    core = text.strip().lstrip("vV").split("-")[0].split("+")[0]
    nums = [int(n) for n in re.findall(r"\d+", core)[:3]]
    return tuple(nums + [0] * (3 - len(nums)))


def is_newer(candidate: str, current: str = __version__) -> bool:
    return parse_version(candidate) > parse_version(current)


def uninstaller() -> Path | None:
    """Inno Setup's uninstaller next to the installed .exe; None for portable/source runs."""
    if not FROZEN:
        return None
    return next(iter(sorted(APP_DIR.glob("unins*.exe"))), None)


def can_self_update() -> bool:
    """True for the installed .exe (as opposed to the portable zip or a source checkout)."""
    return uninstaller() is not None


def _request(url: str, accept: str = "application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    return urllib.request.urlopen(req, timeout=30)


def check() -> UpdateInfo | None:
    """Return the latest release when it is newer than this version, else None."""
    with _request(LATEST_URL) as resp:
        release = json.load(resp)
    if release.get("draft") or release.get("prerelease"):
        return None
    version = str(release.get("tag_name", "")).lstrip("vV")
    if not version or not is_newer(version):
        log.info("Up to date (%s, latest %s)", __version__, version or "?")
        return None

    info = UpdateInfo(version=version, page_url=release.get("html_url") or RELEASES_PAGE)
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        if name.lower().endswith("-setup.exe"):
            digest = asset.get("digest") or ""
            info.setup_url = asset["browser_download_url"]
            info.setup_name = name
            info.setup_size = int(asset.get("size") or 0)
            info.sha256 = digest.split(":", 1)[1] if digest.startswith("sha256:") else ""
            break
    log.info("Update available: %s -> %s", __version__, version)
    return info


def download(info: UpdateInfo, on_progress: Callable[[float], None] | None = None) -> Path:
    if not info.setup_url:
        raise RuntimeError("This release has no installer")
    shutil.rmtree(DOWNLOAD_DIR, ignore_errors=True)  # leftovers from earlier updates
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target = DOWNLOAD_DIR / info.setup_name
    part = target.with_suffix(".part")
    digest = hashlib.sha256()
    done = 0
    with _request(info.setup_url, accept="application/octet-stream") as resp, part.open("wb") as out:
        total = info.setup_size or int(resp.headers.get("Content-Length") or 0) or 1
        while chunk := resp.read(1 << 20):
            out.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if on_progress:
                on_progress(min(done / total, 1.0))
    if info.setup_size and done != info.setup_size:
        part.unlink(missing_ok=True)
        raise RuntimeError("Download incomplete")
    if info.sha256 and digest.hexdigest() != info.sha256.lower():
        part.unlink(missing_ok=True)
        raise RuntimeError("Checksum mismatch")
    part.replace(target)
    return target


def launch_installer(setup: Path) -> None:
    """Start the installer silently; it closes this app if needed and relaunches it when done.

    ShellExecute (os.startfile) is used so an all-users install can raise its UAC prompt.
    """
    args = "/SILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /relaunch=1"
    log.info("Starting installer %s %s", setup, args)
    os.startfile(str(setup), "open", args)
