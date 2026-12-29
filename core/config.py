"""
Application Configuration
=========================
Default paths, preferences, and constants for the Video Downloader app.
"""

import os
import sys
from pathlib import Path


def _load_env_file() -> None:
    """Load key-value pairs from .env into os.environ if present."""
    env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if os.path.isfile(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
        except Exception:
            pass


_load_env_file()


def get_app_data_dir() -> str:
    """Return persistent user application data folder: %LOCALAPPDATA%\\StreamVaultPro or fallback."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
    d = os.path.join(base, "StreamVaultPro")
    os.makedirs(d, exist_ok=True)
    return d


def load_app_settings() -> dict[str, str]:
    """Load persisted user settings (e.g. cookies_browser, cookies_file)."""
    import json
    path = os.path.join(get_app_data_dir(), "settings.json")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return {str(k): str(v or "") for k, v in data.items()}
        except Exception:
            pass
    return {"cookies_browser": "", "cookies_file": ""}


def save_app_settings(updates: dict[str, str]) -> dict[str, str]:
    """Persist user settings to settings.json and return the updated dict."""
    import json
    current = load_app_settings()
    for k, v in updates.items():
        current[str(k)] = str(v or "").strip()
    path = os.path.join(get_app_data_dir(), "settings.json")
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)
    except Exception:
        pass
    return current


# ---------------------------------------------------------------------------
# Default download directory
# ---------------------------------------------------------------------------
def get_default_download_dir() -> str:
    """Return the user's Videos folder, falling back to Downloads, then home."""
    for folder_name in ("Videos", "Downloads"):
        candidate = Path.home() / folder_name
        if candidate.is_dir():
            return str(candidate)
    return str(Path.home())


# ---------------------------------------------------------------------------
# Quality presets  (label -> yt-dlp format string)
# ---------------------------------------------------------------------------
QUALITY_OPTIONS: dict[str, str] = {
    "Best Quality":  "bestvideo+bestaudio/best",
    "1080p":         "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
    "720p":          "bestvideo[height<=720]+bestaudio/best[height<=720]/best",
    "480p":          "bestvideo[height<=480]+bestaudio/best[height<=480]/best",
    "360p":          "bestvideo[height<=360]+bestaudio/best[height<=360]/best",
    "Audio Only":    "bestaudio/best",
}

# ---------------------------------------------------------------------------
# Concurrency / performance
# ---------------------------------------------------------------------------
DEFAULT_CONCURRENT_FRAGMENTS: int = 2

# ---------------------------------------------------------------------------
# FFmpeg detection
# ---------------------------------------------------------------------------
def find_ffmpeg() -> str | None:
    """
    Return the path to ffmpeg if it is installed, else None.
    Checks PATH first, then common Windows install locations.
    """
    import shutil

    path = shutil.which("ffmpeg")
    if path:
        return path

    # Check current working directory, executable dir, and app root
    current_dir = os.getcwd()
    app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    local_candidates = [
        os.path.join(current_dir, "ffmpeg.exe"),
        os.path.join(app_dir, "ffmpeg.exe"),
        os.path.join(current_dir, "_internal", "ffmpeg.exe"),
        os.path.join(app_dir, "_internal", "ffmpeg.exe"),
    ]
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        local_candidates.insert(0, os.path.join(exe_dir, "ffmpeg.exe"))
        local_candidates.insert(1, os.path.join(exe_dir, "_internal", "ffmpeg.exe"))
    for c in local_candidates:
        if os.path.isfile(c):
            return c

    # Check common Windows install locations and existing software
    common_dirs = [
        os.path.join(os.environ.get("ProgramFiles", ""), "Softdeluxe", "Free Download Manager"),
        os.path.join(os.environ.get("ProgramFiles", ""), "iTubeGo"),
        os.path.join(os.environ.get("ProgramFiles", ""), "iDownerGo"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Wondershare", "UniConverter 16"),
        os.path.join(os.environ.get("ProgramFiles", ""), "ffmpeg", "bin"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "ffmpeg", "bin"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ffmpeg", "bin"),
        os.path.join(os.environ.get("USERPROFILE", ""), "ffmpeg", "bin"),
    ]
    for d in common_dirs:
        candidate = os.path.join(d, "ffmpeg.exe")
        if os.path.isfile(candidate):
            return candidate

    return None


# ---------------------------------------------------------------------------
# App metadata
# ---------------------------------------------------------------------------
APP_NAME = "StreamVault Pro"
APP_TAGLINE = "High-Performance Multi-Source Video Downloader & Archiver"
APP_VERSION = "1.0.22"




