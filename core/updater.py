"""
Application & Extractor Auto-Updater
====================================
Allows the application to receive updates without needing a manual reinstallation:
  1. Extractor Engine Updates (yt-dlp):
     Platforms (Facebook, YouTube, Instagram) change their video player formats frequently.
     The app can update the extraction algorithms on-the-fly without rebuilding the .exe!
  2. GitHub Release Updates & In-Place Self-Updating:
     Checks your GitHub repository for new releases, compares version tags,
     and allows 1-click in-app updating where the app automatically downloads,
     replaces its own files, and restarts—without requiring any manual installation wizard.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from typing import Any, Callable

from core.config import APP_VERSION

_update_state: dict[str, Any] = {
    "active": False,
    "phase": "idle",
    "percent": 0,
    "message": "",
    "error": "",
    "success": None,
    "downloaded_bytes": 0,
    "total_bytes": 0,
}
_update_lock = threading.Lock()


def get_update_status() -> dict[str, Any]:
    with _update_lock:
        return dict(_update_state)


def _set_update_state(**kwargs: Any) -> None:
    with _update_lock:
        _update_state.update(kwargs)

REPO_OWNER = "sadeeqdahuwa"
REPO_NAME = "Video-Downloader"
GITHUB_API_URL = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/releases/latest"


def _get_auth_headers(token: str | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": "StreamVaultPro-Updater",
        "Accept": "application/vnd.github.v3+json",
    }
    gh_token = token or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"
    return headers


def check_for_app_updates(token: str | None = None) -> dict[str, Any]:
    """
    Check GitHub Releases for a newer version of the application.
    Returns update status, latest version tag, release notes, and download link.
    """
    try:
        req = urllib.request.Request(
            GITHUB_API_URL,
            headers=_get_auth_headers(token),
        )
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.status == 200:
                data = json.loads(response.read().decode("utf-8"))
                latest_tag = data.get("tag_name", "").lstrip("v")
                current_clean = APP_VERSION.lstrip("v")

                def _parse_v(v: str) -> tuple[int, ...]:
                    parts = []
                    for x in v.split("."):
                        digits = "".join(ch for ch in x if ch.isdigit())
                        parts.append(int(digits) if digits else 0)
                    return tuple(parts)

                latest_tuple = _parse_v(latest_tag)
                current_tuple = _parse_v(current_clean)
                has_update = latest_tuple > current_tuple

                # Locate download asset
                download_url = data.get("html_url", "")
                assets = data.get("assets", [])
                for asset in assets:
                    if asset.get("name", "").endswith(".zip"):
                        download_url = asset.get("browser_download_url", download_url)
                        break

                return {
                    "has_update": has_update,
                    "current_version": APP_VERSION,
                    "latest_version": latest_tag,
                    "release_notes": data.get("body", "Bug fixes and performance enhancements."),
                    "download_url": download_url,
                    "release_page": data.get("html_url", ""),
                }
    except Exception as e:
        return {
            "has_update": False,
            "current_version": APP_VERSION,
            "error": str(e),
        }

    return {"has_update": False, "current_version": APP_VERSION}


def download_and_apply_update(
    download_url: str,
    token: str | None = None,
    log_callback: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """
    Downloads the new release zip file, unpacks it to a staging folder,
    and launches a detached Windows batch script that waits for this process
    to exit, replaces the files in-place, and relaunches the app.
    Zero manual re-installation needed!
    """
    def _log(msg: str) -> None:
        if log_callback:
            log_callback(f"[AUTO-UPDATER] {msg}")
        else:
            print(f"[AUTO-UPDATER] {msg}")

    try:
        _set_update_state(active=True, phase='starting', percent=1, message='Preparing update...', error='', success=None, downloaded_bytes=0, total_bytes=0)
        _log(f"Downloading update package from {download_url}...")
        temp_dir = os.path.join(tempfile.gettempdir(), "StreamVaultPro_Update")
        if os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except Exception:
                pass
        os.makedirs(temp_dir, exist_ok=True)

        zip_dest = os.path.join(temp_dir, "update.zip")
        extracted_dir = os.path.join(temp_dir, "extracted")

        local_source = (download_url or "").strip()
        # Support local ZIP path (for dev/testing without publishing a GitHub release).
        if local_source.lower().startswith("file://"):
            local_source = urllib.request.url2pathname(urllib.parse.urlparse(local_source).path)
        if local_source and os.path.isfile(local_source):
            _log(f"Using local update package: {local_source}")
            total = os.path.getsize(local_source)
            _set_update_state(phase='copying', percent=5, message='Copying local update ZIP...', total_bytes=total, downloaded_bytes=0)
            copied = 0
            with open(local_source, 'rb') as src, open(zip_dest, 'wb') as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    dst.write(chunk)
                    copied += len(chunk)
                    pct = 5 + int((copied / max(total, 1)) * 55)
                    _set_update_state(phase='copying', percent=min(60, pct), message=f'Copying local update ZIP... {copied // (1024*1024)} MB', downloaded_bytes=copied, total_bytes=total)
        else:
            req = urllib.request.Request(
                download_url,
                headers=_get_auth_headers(token),
            )
            _set_update_state(phase='downloading', percent=2, message='Connecting to GitHub...', downloaded_bytes=0, total_bytes=0)
            with urllib.request.urlopen(req, timeout=120) as resp, open(zip_dest, "wb") as f_out:
                total = int(resp.headers.get('Content-Length') or 0)
                downloaded = 0
                started = time.time()
                last_emit = 0.0
                _set_update_state(phase='downloading', percent=2, message='Downloading update...', downloaded_bytes=0, total_bytes=total)
                while True:
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    f_out.write(chunk)
                    downloaded += len(chunk)
                    now = time.time()
                    if now - last_emit >= 0.2 or (total and downloaded >= total):
                        pct = int((downloaded / total) * 70) if total else min(65, 5 + downloaded // (1024 * 1024))
                        speed = downloaded / max(now - started, 0.001)
                        if total:
                            msg = f'Downloading update... {downloaded / (1024*1024):.1f}/{total / (1024*1024):.1f} MB ({speed / (1024*1024):.1f} MB/s)'
                        else:
                            msg = f'Downloading update... {downloaded / (1024*1024):.1f} MB ({speed / (1024*1024):.1f} MB/s)'
                        _set_update_state(phase='downloading', percent=max(2, min(70, pct)), message=msg, downloaded_bytes=downloaded, total_bytes=total)
                        last_emit = now

        _set_update_state(phase='extracting', percent=75, message='Download complete. Extracting update archive...', downloaded_bytes=get_update_status().get('downloaded_bytes', 0), total_bytes=get_update_status().get('total_bytes', 0))
        _log("Download complete. Extracting update archive safely...")
        with zipfile.ZipFile(zip_dest, "r") as zf:
            target_base = os.path.abspath(extracted_dir)
            for member in zf.infolist():
                member_path = os.path.abspath(os.path.join(extracted_dir, member.filename))
                if not member_path.startswith(target_base + os.sep) and member_path != target_base:
                    raise ValueError(f"Unsafe path detected in update archive: {member.filename}")
            zf.extractall(extracted_dir)

        # Determine target application directory
        is_frozen = getattr(sys, "frozen", False)
        if is_frozen:
            target_app_dir = os.path.dirname(os.path.abspath(sys.executable))
            target_exe = sys.executable
        else:
            target_app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            target_exe = sys.executable  # python executable

        # Check if the extracted directory has a nested root folder
        source_dir = extracted_dir
        nested_candidates = [
            os.path.join(extracted_dir, "StreamVaultPro"),
            os.path.join(extracted_dir, "AllVideoDownloaderPro"),
            os.path.join(extracted_dir, "Video-Downloader"),
        ]
        for c in nested_candidates:
            if os.path.isdir(c):
                source_dir = c
                break

        _log(f"Target directory: {target_app_dir}")
        _log(f"Staging directory: {source_dir}")

        # In source/dev mode, replacing the running source tree and relaunching
        # is dangerous/unexpected. Extract only, so the ZIP can be tested safely.
        if not is_frozen:
            _log("Source/dev mode detected: extracted update for inspection (no files replaced, no relaunch).")
            _set_update_state(active=False, phase='extracted', percent=100, message='Update package extracted (source/dev mode). No files were replaced.', success=True, error='')
            return {
                "success": True,
                "mode": "source",
                "message": "Update package extracted (source mode). No files were replaced. Run/build from the release when ready.",
                "extracted_to": source_dir,
                "target_dir": target_app_dir,
            }

        _set_update_state(phase='applying', percent=90, message='Applying update and preparing restart...')
        # Create a detached Windows self-update script.  PowerShell is used
        # instead of a .bat because cmd's timeout/pipe behaviour is unreliable
        # in a detached process with no console.
        updater_script = os.path.join(temp_dir, "apply_update.ps1")
        pid = os.getpid()

        def _ps_quote(value: str) -> str:
            return "'" + str(value).replace("'", "''") + "'"

        ps_source = _ps_quote(source_dir)
        ps_target = _ps_quote(target_app_dir)
        ps_exe = _ps_quote(target_exe)
        ps_log = _ps_quote(os.path.join(temp_dir, "update_log.txt"))

        ps_content = f"""$ErrorActionPreference = 'Stop'
function Write-UpdateLog($message) {{
    Add-Content -LiteralPath {ps_log} -Value ("$(Get-Date -Format s) " + $message)
}}

Write-UpdateLog "Waiting for StreamVault Pro (PID {pid}) to exit..."
while (Get-Process -Id {pid} -ErrorAction SilentlyContinue) {{
    Start-Sleep -Milliseconds 500
}}

Write-UpdateLog "Copying new application files..."
Get-ChildItem -LiteralPath {ps_source} -Force | Copy-Item -Destination {ps_target} -Recurse -Force

Write-UpdateLog "Relaunching StreamVault Pro..."
Start-Process -FilePath {ps_exe} -WorkingDirectory {ps_target}
Write-UpdateLog "Update applied successfully."
"""
        with open(updater_script, "w", encoding="utf-8") as pf:
            pf.write(ps_content)

        _log("Update ready. Spawning background updater and restarting application...")

        # Spawn the updater detached so it survives app exit. Use a hidden
        # window + new process group (no DETACHED_PROCESS, which can prevent
        # PowerShell from starting reliably in some frozen-app contexts).
        if sys.platform == "win32":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = 0  # SW_HIDE
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-WindowStyle",
                    "Hidden",
                    "-File",
                    updater_script,
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                startupinfo=startupinfo,
                creationflags=creationflags,
                close_fds=True,
            )

        # Trigger clean exit of current application after 1 second
        def _delayed_exit():
            time.sleep(1.2)
            os._exit(0)

        threading.Thread(target=_delayed_exit, daemon=True).start()

        _set_update_state(active=True, phase='restarting', percent=100, message='Update applied. Restarting application...', success=True, error='')
        return {"success": True, "message": "Update downloaded. Restarting application..."}

    except Exception as e:
        _log(f"In-place update failed: {e}")
        _set_update_state(active=False, phase='error', percent=100, message='Update failed.', error=str(e), success=False)
        return {"success": False, "error": str(e)}


def update_extractor_engine(log_callback: Callable[[str], None] | None = None) -> dict[str, Any]:
    """
    Update yt-dlp extractor definitions directly so video downloading never breaks
    when Facebook or YouTube update their website designs.
    """
    def _log(msg: str) -> None:
        if log_callback:
            log_callback(f"[EXTRACTOR] {msg}")
        else:
            print(f"[EXTRACTOR] {msg}")

    # Check if running from frozen executable
    if getattr(sys, "frozen", False):
        _log("In standalone (.exe) mode, video extractors are bundled into application updates.")
        _log("Checking for upstream release package...")
        update_info = check_for_app_updates()
        if update_info.get("has_update"):
            msg = f"New version v{update_info['latest_version']} is available with updated extractors! Click 'Check Now' to update."
            _log(msg)
            return {"success": True, "output": msg, "has_app_update": True}
        else:
            msg = f"Your application (v{update_info.get('current_version', '')}) has the latest built-in extraction algorithms."
            _log(msg)
            return {"success": True, "output": msg}

    _log("Checking for upstream yt-dlp extractor definitions update via pip...")

    try:
        python_exe = sys.executable
        res = subprocess.run(
            [python_exe, "-m", "pip", "install", "--upgrade", "yt-dlp"],
            capture_output=True,
            text=True,
            timeout=45,
        )

        if res.returncode == 0:
            _log("yt-dlp engine updated to the latest available version successfully!")
            return {"success": True, "output": res.stdout.strip()}
        else:
            _log(f"Extractor update notice: {res.stderr.strip() or res.stdout.strip()}")
            return {"success": False, "error": res.stderr.strip() or res.stdout.strip()}

    except Exception as e:
        _log(f"Extractor update failed: {e}")
        return {"success": False, "error": str(e)}
