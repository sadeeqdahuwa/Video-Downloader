"""
History & Metadata Tracker with Cloud Sync
==========================================
Records detailed metadata for every download into an Excel (.xlsx) spreadsheet
and CSV backup in:
  1. The user's local save directory (e.g. C:\\Users\\sadee\\Videos)
  2. The project's tracker/ directory (synced to the GitHub cloud repository)

Excel layout:
  - One worksheet per month (named YYYY-MM, e.g. 2026-12).
  - Every day is its own category via the "Day" column; rows are grouped by day
    and day blocks are colour-coded.
  - Each download link is a real clickable Excel hyperlink cell.
  - Each row also records the page/profile name it came from.

Captures:
  - Download Date & Time (YYYY-MM-DD HH:MM:SS)
  - Day category and Month sheet
  - Status (COMPLETED / FAILED)
  - Page / Profile Name
  - Clean Title
  - Saved Filename on Disk
  - Raw / Original Title
  - Full Description Text (full video post text, paragraphs intact)
  - Video Source URL (clickable in Excel)
  - File Size, Duration, Format
  - File Path on Disk
"""

from __future__ import annotations

import csv
import datetime
import os
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable

_LOCK = threading.Lock()
_GIT_LOCK = threading.Lock()

EXCEL_FILENAME = "download_history.xlsx"
CSV_FILENAME = "download_history.csv"

# Root project
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_TRACKER_DIR = os.path.join(PROJECT_ROOT, "tracker")

HEADERS = [
    "Download Date & Time",
    "Day",
    "Month",
    "Status",
    "Page / Profile Name",
    "Clean Title",
    "Video URL",
    "Saved Filename",
    "Raw Title",
    "Full Description (Full Post Text)",
    "File Size",
    "Duration",
    "Quality / Format",
    "File Path",
]

# Old tracker column names -> new canonical names.  Used when migrating old
# download_history.xlsx / download_history.csv files without losing history.
LEGACY_HEADER_MAP = {
    "date & time": "Download Date & Time",
    "download date & time": "Download Date & Time",
    "timestamp": "Download Date & Time",
    "day": "Day",
    "month": "Month",
    "status": "Status",
    "page / profile name": "Page / Profile Name",
    "page name": "Page / Profile Name",
    "page_name": "Page / Profile Name",
    "profile name": "Page / Profile Name",
    "clean title": "Clean Title",
    "title": "Clean Title",
    "video url": "Video URL",
    "download link": "Video URL",
    "url": "Video URL",
    "saved filename": "Saved Filename",
    "filename": "Saved Filename",
    "raw title": "Raw Title",
    "full description (full post text)": "Full Description (Full Post Text)",
    "full description": "Full Description (Full Post Text)",
    "description": "Full Description (Full Post Text)",
    "file size": "File Size",
    "size": "File Size",
    "duration": "Duration",
    "quality / format": "Quality / Format",
    "format": "Quality / Format",
    "file path": "File Path",
    "path": "File Path",
}

DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
DAY_FORMAT = "%Y-%m-%d (%a)"
MONTH_FORMAT = "%Y-%m"

URL_COLUMN = HEADERS.index("Video URL") + 1


def get_tracker_path(save_dir: str | None = None) -> str:
    """Return path to download_history.xlsx, preferring save_dir then repo tracker."""
    if save_dir and os.path.isdir(save_dir):
        return os.path.join(save_dir, EXCEL_FILENAME)
    return os.path.join(REPO_TRACKER_DIR, EXCEL_FILENAME)


def _parse_datetime(value: Any, fallback: datetime.datetime | None = None) -> datetime.datetime:
    """Parse a tracker timestamp, falling back to now when the value is odd."""
    text = str(value or "").strip()
    for fmt in (DATE_FORMAT, "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.datetime.strptime(text, fmt)
        except (ValueError, TypeError):
            continue
    return fallback or datetime.datetime.now()


def _canonical_from_mapping(source: dict[str, Any], fallback_ts: str) -> dict[str, Any]:
    """Convert an old or new tracker row into the current HEADERS schema."""
    normalized: dict[str, Any] = {}
    for key, value in source.items():
        if key is None:
            continue
        clean_key = str(key).strip().lower()
        canonical = LEGACY_HEADER_MAP.get(clean_key)
        if canonical:
            normalized[canonical] = value

    raw_ts = str(normalized.get("Download Date & Time") or "").strip() or fallback_ts
    dt = _parse_datetime(raw_ts)
    timestamp = dt.strftime(DATE_FORMAT)
    day = str(normalized.get("Day") or "").strip() or dt.strftime(DAY_FORMAT)
    month = str(normalized.get("Month") or "").strip() or dt.strftime(MONTH_FORMAT)

    desc = str(normalized.get("Full Description (Full Post Text)") or "")
    if len(desc) > 32000:
        desc = desc[:32000] + "... [truncated]"

    return {
        "Download Date & Time": timestamp,
        "Day": day,
        "Month": month,
        "Status": str(normalized.get("Status") or "COMPLETED"),
        "Page / Profile Name": str(normalized.get("Page / Profile Name") or ""),
        "Clean Title": str(normalized.get("Clean Title") or ""),
        "Video URL": str(normalized.get("Video URL") or ""),
        "Saved Filename": str(normalized.get("Saved Filename") or ""),
        "Raw Title": str(normalized.get("Raw Title") or ""),
        "Full Description (Full Post Text)": desc,
        "File Size": str(normalized.get("File Size") or "—"),
        "Duration": str(normalized.get("Duration") or "—"),
        "Quality / Format": str(normalized.get("Quality / Format") or ""),
        "File Path": str(normalized.get("File Path") or ""),
    }


def _row_identity(row: dict[str, Any]) -> tuple[str, str, str, str]:
    """Identity used to de-duplicate the CSV and XLSX copies of the same event."""
    return (
        str(row.get("Download Date & Time") or ""),
        str(row.get("Video URL") or ""),
        str(row.get("Clean Title") or ""),
        str(row.get("Saved Filename") or ""),
    )


def _read_rows_csv(csv_path: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not os.path.isfile(csv_path):
        return rows
    try:
        with open(csv_path, "r", newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for raw in reader:
                if not any(str(v or "").strip() for v in raw.values()):
                    continue
                rows.append(_canonical_from_mapping(raw, ""))
    except Exception as e:
        print(f"[Tracker] CSV read error in {csv_path}: {e}")
    return rows


def _read_rows_xlsx(xlsx_path: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not os.path.isfile(xlsx_path):
        return rows
    try:
        import openpyxl

        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        try:
            for ws in wb.worksheets:
                values = list(ws.iter_rows(values_only=True))
                if not values:
                    continue
                header_values = [str(v or "").strip() for v in values[0]]
                mapped_headers = [
                    LEGACY_HEADER_MAP.get(h.lower(), h) for h in header_values
                ]
                if "Video URL" not in mapped_headers and "Clean Title" not in mapped_headers:
                    # Not a tracker sheet; ignore unrelated sheets.
                    continue
                for raw_row in values[1:]:
                    if not any(str(v or "").strip() for v in raw_row):
                        continue
                    raw = {
                        mapped_headers[i]: raw_row[i]
                        for i in range(min(len(mapped_headers), len(raw_row)))
                        if mapped_headers[i]
                    }
                    rows.append(_canonical_from_mapping(raw, ""))
        finally:
            wb.close()
    except Exception as e:
        print(f"[Tracker] Excel read error in {xlsx_path}: {e}")
    return rows


def _collect_existing_rows(xlsx_path: str, csv_path: str) -> list[dict[str, Any]]:
    """Merge both copies of the tracker without duplicating the same event."""
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for row in _read_rows_xlsx(xlsx_path) + _read_rows_csv(csv_path):
        identity = _row_identity(row)
        if identity in seen:
            continue
        seen.add(identity)
        merged.append(row)
    return merged


def _csv_value(row: dict[str, Any], header: str) -> str:
    return str(row.get(header, "") or "")


def _write_csv(csv_path: str, rows: list[dict[str, Any]]) -> None:
    try:
        with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow(HEADERS)
            for row in rows:
                writer.writerow([_csv_value(row, h) for h in HEADERS])
    except Exception as e:
        print(f"[Tracker] CSV write error in {csv_path}: {e}")


def _set_text(cell: Any, value: Any) -> None:
    """Write text safely so titles beginning with '=' are not treated as formulas."""
    cell.value = str(value if value is not None else "")
    if cell.value.startswith("="):
        cell.data_type = "s"


def _write_xlsx(xlsx_path: str, rows: list[dict[str, Any]]) -> None:
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
    except Exception as e:
        print(f"[Tracker] openpyxl is unavailable: {e}")
        return

    try:
        wb = openpyxl.Workbook()
        wb.remove(wb.active)

        month_groups: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            month = str(row.get("Month") or "Unknown").strip()[:31] or "Unknown"
            month_groups.setdefault(month, []).append(row)

        header_fill = PatternFill(fill_type="solid", fgColor="1F4E79")
        header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
        regular_font = Font(name="Segoe UI", size=10)
        link_font = Font(name="Segoe UI", size=10, color="0563C1", underline="single")
        day_font = Font(name="Segoe UI", size=10, bold=True, color="1E3A8A")
        day_fills = [
            PatternFill(fill_type="solid", fgColor="F8FAFC"),
            PatternFill(fill_type="solid", fgColor="EEF2FF"),
        ]
        day_border = Border(top=Side(style="thin", color="CBD5E1"))

        widths = {
            1: 22,  # Download Date & Time
            2: 22,  # Day
            3: 11,  # Month
            4: 14,  # Status
            5: 30,  # Page / Profile Name
            6: 35,  # Clean Title
            7: 42,  # Video URL
            8: 35,  # Saved Filename
            9: 35,  # Raw Title
            10: 60,  # Full Description
            11: 14,  # File Size
            12: 12,  # Duration
            13: 18,  # Quality / Format
            14: 50,  # File Path
        }

        for month in sorted(month_groups):
            ws = wb.create_sheet(title=month)
            for col_idx, header in enumerate(HEADERS, start=1):
                cell = ws.cell(row=1, column=col_idx)
                _set_text(cell, header)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = Border()
            ws.row_dimensions[1].height = 28

            last_day = ""
            day_index = 0
            for excel_row_idx, row in enumerate(month_groups[month], start=2):
                day = str(row.get("Day") or "")
                if day != last_day:
                    last_day = day
                    day_index += 1
                    first_of_day = True
                else:
                    first_of_day = False

                fill = day_fills[(day_index - 1) % len(day_fills)]
                for col_idx, header in enumerate(HEADERS, start=1):
                    cell = ws.cell(row=excel_row_idx, column=col_idx)
                    _set_text(cell, row.get(header, ""))
                    cell.font = regular_font
                    cell.fill = fill
                    cell.alignment = Alignment(vertical="center")
                    if first_of_day:
                        cell.border = day_border

                    if header == "Full Description (Full Post Text)":
                        cell.alignment = Alignment(vertical="top", wrap_text=True)
                    elif header == "Day" and first_of_day:
                        cell.font = day_font

                url_cell = ws.cell(row=excel_row_idx, column=URL_COLUMN)
                url = str(row.get("Video URL") or "").strip()
                if url.startswith(("http://", "https://")):
                    url_cell.hyperlink = url
                    url_cell.font = link_font

                ws.row_dimensions[excel_row_idx].height = 24

            for col_idx, width in widths.items():
                ws.column_dimensions[get_column_letter(col_idx)].width = width
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{ws.max_row}"

        wb.save(xlsx_path)
    except Exception as e:
        print(f"[Tracker] Excel write error in {xlsx_path}: {e}")
    finally:
        try:
            wb.close()
        except Exception:
            pass


def _write_single_location(entry: dict[str, Any], target_dir: str, timestamp: str) -> str:
    """Rewrite CSV and month-sheet XLSX inside a given directory with a new row."""
    os.makedirs(target_dir, exist_ok=True)
    xlsx_path = os.path.join(target_dir, EXCEL_FILENAME)
    csv_path = os.path.join(target_dir, CSV_FILENAME)

    new_row = _canonical_from_mapping(
        {
            **entry,
            "Download Date & Time": timestamp,
        },
        timestamp,
    )

    rows = _collect_existing_rows(xlsx_path, csv_path)
    rows.append(new_row)

    seen: set[tuple[str, str, str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for row in rows:
        identity = _row_identity(row)
        if identity in seen:
            continue
        seen.add(identity)
        deduped.append(row)

    deduped.sort(key=lambda r: _parse_datetime(r.get("Download Date & Time")))
    _write_csv(csv_path, deduped)
    _write_xlsx(xlsx_path, deduped)

    return xlsx_path


def _migrate_single_location(target_dir: str) -> tuple[bool, str]:
    """Rewrite one tracker folder into the current month-sheet layout."""
    os.makedirs(target_dir, exist_ok=True)
    xlsx_path = os.path.join(target_dir, EXCEL_FILENAME)
    csv_path = os.path.join(target_dir, CSV_FILENAME)

    rows = _collect_existing_rows(xlsx_path, csv_path)
    if not rows:
        return False, xlsx_path

    seen: set[tuple[str, str, str, str]] = set()
    deduped: list[dict[str, Any]] = []
    for row in rows:
        identity = _row_identity(row)
        if identity in seen:
            continue
        seen.add(identity)
        deduped.append(row)
    deduped.sort(key=lambda r: _parse_datetime(r.get("Download Date & Time")))

    _write_csv(csv_path, deduped)
    _write_xlsx(xlsx_path, deduped)
    return True, xlsx_path


def migrate_tracker(save_dir: str) -> dict[str, Any]:
    """
    Upgrade an existing tracker to month worksheets + day categories without
    adding a new download row.  Also upgrades the cloud-synced repo copy.
    """
    with _LOCK:
        changed, local_xlsx = _migrate_single_location(save_dir)
        repo_changed = False
        if os.path.abspath(save_dir) != os.path.abspath(REPO_TRACKER_DIR):
            repo_changed, _ = _migrate_single_location(REPO_TRACKER_DIR)
    return {
        "success": True,
        "changed": bool(changed or repo_changed),
        "path": local_xlsx,
    }


def record_download_history(
    entry: dict[str, Any],
    save_dir: str,
    sync_cloud: bool = True,
    log_callback: Callable[[str], None] | None = None,
) -> str:
    """
    Append download record to both the local save directory and the repository
    tracker directory, and optionally push to GitHub cloud in the background.
    """
    timestamp = datetime.datetime.now().strftime(DATE_FORMAT)

    with _LOCK:
        # Write to local save_dir
        local_xlsx = _write_single_location(entry, save_dir, timestamp)

        # Write to repo tracker_dir if different from save_dir
        if os.path.abspath(save_dir) != os.path.abspath(REPO_TRACKER_DIR):
            _write_single_location(entry, REPO_TRACKER_DIR, timestamp)

    # Sync to GitHub Cloud in a background thread
    if sync_cloud:
        threading.Thread(
            target=sync_tracker_to_cloud,
            args=(log_callback,),
            daemon=True,
        ).start()

    return local_xlsx


def sync_tracker_to_cloud(log_callback: Callable[[str], None] | None = None) -> dict[str, Any]:
    """
    Commit and push the tracker directory (Excel + CSV) to GitHub cloud.
    """
    def _log(msg: str) -> None:
        if log_callback:
            log_callback(f"[CLOUD SYNC] {msg}")
        else:
            print(f"[CLOUD SYNC] {msg}")

    with _GIT_LOCK:
        try:
            os.makedirs(REPO_TRACKER_DIR, exist_ok=True)
            # Check if git is available
            status = subprocess.run(
                ["git", "status", "--porcelain", "tracker/"],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
            )

            if not status.stdout.strip():
                _log("Tracker spreadsheets are already up to date on GitHub cloud.")
                return {"success": True, "message": "Already up to date"}

            # Stage tracker files
            subprocess.run(["git", "add", "tracker/"], cwd=PROJECT_ROOT, check=True)

            # Commit
            now_str = datetime.datetime.now().strftime(DATE_FORMAT)
            commit_msg = f"tracker: sync download history to cloud ({now_str})"
            subprocess.run(["git", "commit", "-m", commit_msg], cwd=PROJECT_ROOT, check=True)

            # Push to origin main
            push_res = subprocess.run(
                ["git", "push", "origin", "main"],
                cwd=PROJECT_ROOT,
                capture_output=True,
                text=True,
            )

            if push_res.returncode == 0:
                _log(f"Successfully pushed Excel and CSV trackers to GitHub cloud ({now_str})")
                return {"success": True, "message": "Pushed to GitHub cloud"}
            else:
                _log(f"Git push warning: {push_res.stderr.strip()}")
                return {"success": False, "error": push_res.stderr.strip()}

        except Exception as e:
            _log(f"Failed to sync to GitHub cloud: {e}")
            return {"success": False, "error": str(e)}
