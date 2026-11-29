"""Optional NVIDIA libraries (cuBLAS + cuDNN) downloaded from inside the app.

The installer stays small for everyone; users with an NVIDIA card fetch the CUDA 12
runtime libraries once (~1 GB) from PyPI. The official nvidia-* wheels are plain zip files,
so only their DLLs are extracted into CUDA_DIR, which transcriber._register_cuda_dlls() adds
to the DLL search path. Source checkouts can keep using `pip install -r requirements-gpu.txt`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from typing import Callable

from . import __version__
from .config import CUDA_DIR

log = logging.getLogger(__name__)

# Versions known to work with the bundled CTranslate2 (CUDA 12, cuDNN 9).
PACKAGES = {
    "nvidia-cublas-cu12": "12.9.2.10",
    "nvidia-cudnn-cu12": "9.28.1.4",
    "nvidia-cuda-nvrtc-cu12": "12.9.86",
}
REQUIRED_DLLS = ("cublas64_12.dll", "cudnn64_9.dll")
USER_AGENT = f"Transcripto/{__version__}"


def nvidia_gpu_present() -> bool:
    if sys.platform != "win32":
        return False
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    return shutil.which("nvidia-smi") is not None or (system32 / "nvidia-smi.exe").exists()


def _pip_packages_present() -> bool:
    import importlib.util
    try:
        return all(importlib.util.find_spec(p) is not None for p in ("nvidia.cublas", "nvidia.cudnn"))
    except ModuleNotFoundError:
        return False


def installed() -> bool:
    return all((CUDA_DIR / dll).is_file() for dll in REQUIRED_DLLS) or _pip_packages_present()


def register() -> None:
    """Add CUDA_DIR to the DLL search path (safe to call repeatedly)."""
    if sys.platform != "win32" or not CUDA_DIR.is_dir():
        return
    os.add_dll_directory(str(CUDA_DIR))
    if str(CUDA_DIR) not in os.environ.get("PATH", ""):
        os.environ["PATH"] = str(CUDA_DIR) + os.pathsep + os.environ.get("PATH", "")


def _open(url: str):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60)


def _wheel_info(package: str, version: str) -> dict:
    with _open(f"https://pypi.org/pypi/{package}/{version}/json") as resp:
        files = json.load(resp)["urls"]
    for f in files:
        if f["filename"].endswith("win_amd64.whl"):
            return f
    raise RuntimeError(f"No Windows build of {package} {version} on PyPI")


def install(on_progress: Callable[[float], None] | None = None) -> None:
    """Download the wheels and extract their DLLs. Progress is reported as 0.0 – 1.0."""
    CUDA_DIR.mkdir(parents=True, exist_ok=True)
    wheels = [_wheel_info(p, v) for p, v in PACKAGES.items()]
    total = sum(w["size"] for w in wheels) or 1
    done = 0

    for w in wheels:
        part = CUDA_DIR / (w["filename"] + ".part")
        digest = hashlib.sha256()
        log.info("Downloading %s (%.0f MB)", w["filename"], w["size"] / 1e6)
        try:
            with _open(w["url"]) as resp, part.open("wb") as out:
                while chunk := resp.read(1 << 20):
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if on_progress:
                        on_progress(min(done / total, 0.999))
            if digest.hexdigest() != w["digests"]["sha256"]:
                raise RuntimeError(f"Checksum mismatch for {w['filename']}")
            with zipfile.ZipFile(part) as zf:
                for name in zf.namelist():
                    p = PurePosixPath(name)
                    if p.suffix.lower() == ".dll" and "bin" in p.parts:
                        with zf.open(name) as src, (CUDA_DIR / p.name).open("wb") as dst:
                            shutil.copyfileobj(src, dst)
        finally:
            part.unlink(missing_ok=True)

    register()
    if on_progress:
        on_progress(1.0)
    log.info("CUDA libraries installed in %s", CUDA_DIR)
