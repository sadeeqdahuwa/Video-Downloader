"""
StreamVault Pro - Kotato-Style High-Performance Video Downloader & Archiver
==========================================================================
Faithful, modern desktop replica of the classic All Video Downloader Pro (Kotato):
  - Top Tabs: Download, Tasks, Convert, History
  - Action Toolbar: Paste Link, Start All, Pause All, Remove Completed, Clear All, Open Folder, Excel Tracker, Cloud Sync, Logs, Updates
  - Left Filter Sidebar: All, Processing, Paused, Completed, Failed with live counts
  - Kotato Data Grid: Thumbnail, Source URL, Clean Title, Quality, Duration, Size, Status & Speed
  - Bulletproof multi-link paste: automatically splits 1 or 200+ links onto their own lines with \n
  - High-performance in-place DOM updates: silky smooth even with 500+ tasks
  - Embedded application icon & Windows PE metadata
"""

from __future__ import annotations

import os
import subprocess
import sys

os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"
if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse

import yt_dlp
from flask import Flask, jsonify, render_template_string, request, send_file

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.config import APP_NAME, APP_TAGLINE, APP_VERSION, QUALITY_OPTIONS, find_ffmpeg, get_app_data_dir, get_default_download_dir, load_app_settings, save_app_settings
from core.downloader import Downloader, is_cookie_database_error
from core.title_sanitizer import sanitize_title

app = Flask(__name__)
downloader = Downloader()
_webview_window = None  # set in __main__ when running in the native window

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="theme-color" content="#0b0f19">
    <title>{{ app_name }} - {{ app_tagline }}</title>
    <link rel="icon" type="image/x-icon" href="/favicon.ico">
    <style>
        :root {
            --win-bg: #0b0f19;
            --win-header: #111827;
            --win-border: #1e293b;
            --win-text: #f1f5f9;
            --win-text-sub: #94a3b8;
            --win-card: #111827;
            --win-input: #0f172a;
            --win-hover: #1e293b;
            --win-active: #334155;
            --accent-blue: #3b82f6;
            --accent-green: #22c55e;
            --accent-amber: #f59e0b;
            --accent-red: #ef4444;
            --grid-line: #1e293b;
        }

        html { color-scheme: dark; }
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Tahoma, sans-serif; }
        button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, .sb-category:focus-visible {
            outline: 2px solid var(--accent-blue);
            outline-offset: 2px;
        }
        @media (prefers-reduced-motion: reduce) {
            *, *::before, *::after { transition-duration: 0.01ms !important; animation-duration: 0.01ms !important; }
        }
        body { background: var(--win-bg); color: var(--win-text); height: 100vh; display: flex; flex-direction: column; overflow: hidden; user-select: none; font-size: 12px; }

        /* Window Container */
        .app-window {
            background: var(--win-bg); width: 100%; height: 100%; display: flex; flex-direction: column;
            border: 1px solid var(--win-border);
        }

        /* Top Menu & Tab Strip */
        .app-header {
            background: var(--win-header); border-bottom: 1px solid var(--win-border); display: flex; flex-direction: column;
        }
        .app-menubar {
            height: 30px; display: flex; align-items: center; justify-content: space-between;
            padding: 0 10px; border-bottom: 1px solid var(--win-border); font-size: 12px; color: var(--win-text);
        }
        .app-title-tag { display: flex; align-items: center; gap: 8px; font-weight: 700; }
        .app-logo-badge {
            width: 18px; height: 18px; background: linear-gradient(135deg, #3b82f6, #8b5cf6);
            border-radius: 4px; display: flex; align-items: center; justify-content: center; color: white;
        }
        .app-logo-badge svg { width: 11px; height: 11px; fill: currentColor; }

        .app-tabs {
            height: 36px; display: flex; align-items: flex-end; padding: 0 8px; gap: 4px;
        }
        .tab-btn {
            height: 32px; padding: 0 22px; font-size: 12px; font-weight: 500; color: var(--win-text-sub);
            background: transparent; border: 1px solid transparent; border-bottom: none;
            border-top-left-radius: 4px; border-top-right-radius: 4px; cursor: pointer;
            display: flex; align-items: center; gap: 6px; transition: background-color 0.15s ease, color 0.15s ease;
        }
        .tab-btn:hover { background: var(--win-hover); color: var(--win-text); }
        .tab-btn.active {
            background: var(--win-bg); color: var(--accent-blue); font-weight: 700;
            border-color: var(--win-border); border-bottom: 1px solid var(--win-bg); position: relative; bottom: -1px;
        }

        /* Windows Action Toolstrip */
        .app-toolbar {
            background: var(--win-header); padding: 6px 10px; display: flex; align-items: center;
            gap: 5px; border-bottom: 1px solid var(--win-border); flex-wrap: wrap;
        }
        .tb-button {
            display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px;
            height: 30px; background: var(--win-hover); border: 1px solid #334155; border-radius: 4px;
            font-size: 12px; font-weight: 500; color: var(--win-text); cursor: pointer; transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        .tb-button:hover { background: #334155; border-color: #475569; }
        .tb-button:active { background: #475569; }
        .tb-button:disabled { opacity: 0.4; cursor: not-allowed; background: var(--win-header); border-color: var(--win-border); }
        
        .tb-button svg { width: 15px; height: 15px; flex-shrink: 0; }
        .tb-button.highlight {
            font-weight: 700; color: #4ade80; border-color: #166534; background: rgba(22, 101, 52, 0.25);
        }
        .tb-button.highlight:hover { background: rgba(22, 101, 52, 0.45); border-color: #22c55e; }
        .tb-separator { width: 1px; height: 20px; background: #334155; margin: 0 4px; }

        /* Main Workspace Container */
        .app-body { flex: 1; display: flex; overflow: hidden; background: var(--win-bg); position: relative; }

        /* View Panels */
        .view-panel { width: 100%; height: 100%; display: none; overflow: hidden; }
        .view-panel.active { display: flex; }

        /* --- DOWNLOAD COMPOSER VIEW --- */
        .composer-view {
            width: 100%; height: 100%; display: flex; flex-direction: column; padding: 20px 28px;
            background: var(--win-bg); overflow-y: auto;
        }
        .composer-card {
            background: var(--win-card); border: 1px solid var(--win-border); border-radius: 8px;
            padding: 20px 24px; box-shadow: 0 4px 16px rgba(0,0,0,0.35); max-width: 900px;
            display: flex; flex-direction: column; gap: 16px;
        }
        .composer-header-row { display: flex; justify-content: space-between; align-items: baseline; }
        .composer-title { font-size: 14px; font-weight: 700; color: var(--win-text); }
        .badge-count {
            font-size: 12px; font-weight: 700; background: rgba(59, 130, 246, 0.2); color: #60a5fa;
            padding: 3px 10px; border-radius: 12px; border: 1px solid rgba(59, 130, 246, 0.35);
        }

        .composer-textarea {
            width: 100%; height: 220px; padding: 12px 14px; border: 1px solid #334155;
            border-radius: 6px; font-family: "Consolas", "JetBrains Mono", monospace;
            font-size: 12px; line-height: 1.6; resize: vertical; outline: none;
            background: var(--win-input); color: var(--win-text);
        }
        .composer-textarea::placeholder { color: #64748b; }
        .composer-textarea:focus { border-color: var(--accent-blue); box-shadow: 0 0 0 2px rgba(59,130,246,0.25); }

        .composer-btn-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
        .action-group-left { display: flex; gap: 8px; flex-wrap: wrap; }
        .composer-btn {
            height: 32px; padding: 0 14px; border: 1px solid #334155; border-radius: 5px;
            background: var(--win-hover); font-size: 12px; font-weight: 600; color: var(--win-text); cursor: pointer;
            display: inline-flex; align-items: center; gap: 6px; transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
        }
        .composer-btn:hover { background: #334155; border-color: #475569; }
        .composer-btn.danger:hover { background: rgba(239, 68, 68, 0.2); border-color: #ef4444; color: #fca5a5; }

        .composer-grid-settings {
            display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-top: 4px;
        }
        .setting-field { display: flex; flex-direction: column; gap: 6px; }
        .setting-label { font-size: 11px; font-weight: 700; color: var(--win-text-sub); text-transform: uppercase; letter-spacing: 0.5px; }
        .setting-select, .setting-input {
            height: 34px; padding: 0 10px; border: 1px solid #334155; border-radius: 5px;
            font-size: 12px; background: var(--win-input); color: var(--win-text); outline: none;
        }
        .setting-select:focus, .setting-input:focus { border-color: var(--accent-blue); }

        .folder-row { display: flex; gap: 8px; }
        .folder-row input { flex: 1; }

        .btn-download-hero {
            height: 44px; background: linear-gradient(135deg, #2563eb, #1d4ed8);
            border: none; border-radius: 6px; color: #ffffff; font-size: 14px; font-weight: 700;
            display: inline-flex; align-items: center; justify-content: center; gap: 8px;
            cursor: pointer; box-shadow: 0 2px 8px rgba(37,99,235,0.35); transition: background-color 0.15s ease, transform 0.15s ease;
            margin-top: 8px;
        }
        .btn-download-hero:hover { background: linear-gradient(135deg, #3b82f6, #2563eb); transform: translateY(-1px); }
        .btn-download-hero:active { transform: translateY(0); }
        .btn-download-hero svg { width: 18px; height: 18px; fill: currentColor; }

        /* --- TASKS GRID VIEW (Kotato Style) --- */
        .tasks-view { width: 100%; height: 100%; display: flex; }

        /* Left Filter Sidebar */
        .app-sidebar {
            width: 175px; background: var(--win-header); border-right: 1px solid var(--win-border);
            padding: 10px 8px; display: flex; flex-direction: column; gap: 3px; flex-shrink: 0;
        }
        .sb-category {
            display: flex; align-items: center; gap: 8px; padding: 7px 10px; border-radius: 5px;
            font-size: 12px; color: var(--win-text-sub); cursor: pointer; border: 1px solid transparent;
            transition: background-color 0.1s ease, color 0.1s ease;
        }
        .sb-category:hover { background: var(--win-hover); color: var(--win-text); }
        .sb-category.active {
            background: var(--accent-blue); color: #ffffff; font-weight: 600;
        }
        .sb-category svg { width: 14px; height: 14px; flex-shrink: 0; fill: currentColor; }
        .sb-count {
            margin-left: auto; font-size: 11px; padding: 1px 6px; border-radius: 10px;
            background: var(--win-hover); color: var(--win-text-sub); font-weight: 700;
            font-variant-numeric: tabular-nums;
        }
        .sb-category.active .sb-count { background: rgba(255,255,255,0.25); color: #ffffff; }

        /* Main Data Grid */
        .grid-container {
            flex: 1; display: flex; flex-direction: column; overflow: hidden; background: var(--win-bg);
        }
        .grid-header {
            display: grid;
            grid-template-columns: 46px 1fr 1.6fr 105px 75px 125px 230px 105px;
            background: var(--win-header); border-bottom: 1px solid var(--win-border);
            font-size: 11px; font-weight: 700; color: var(--win-text-sub); text-transform: uppercase;
            letter-spacing: 0.5px; line-height: 32px; padding: 0 10px;
        }
        .grid-header > div { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

        .grid-body {
            flex: 1; overflow-y: auto; overflow-x: hidden; display: flex; flex-direction: column;
        }

        .task-row {
            display: grid;
            grid-template-columns: 46px 1fr 1.6fr 105px 75px 125px 230px 105px;
            padding: 8px 10px; border-bottom: 1px solid var(--grid-line);
            align-items: center; font-size: 12px; transition: background 0.1s;
        }
        .task-row:hover { background: var(--win-hover); }

        .cell-thumb {
            width: 32px; height: 28px; background: var(--win-hover); border-radius: 4px;
            display: flex; align-items: center; justify-content: center; color: var(--win-text-sub);
            border: 1px solid #334155;
        }
        .cell-thumb svg { width: 16px; height: 16px; fill: currentColor; }

        .cell-source {
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 12px;
            font-family: monospace; font-size: 11px; color: var(--win-text-sub);
        }
        .cell-title {
            overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-right: 12px;
            font-weight: 600; color: var(--win-text);
        }

        .quality-pill {
            display: inline-block; padding: 2px 7px; border-radius: 4px;
            font-size: 10px; font-weight: 700; background: var(--win-hover); color: var(--win-text-sub);
            border: 1px solid #334155; text-align: center;
        }

        .cell-duration { color: var(--win-text-sub); font-size: 11px; font-variant-numeric: tabular-nums; }
        .cell-size { font-size: 11px; color: #cbd5e1; font-variant-numeric: tabular-nums; }

        /* Progress Cell */
        .cell-progress { display: flex; flex-direction: column; gap: 4px; padding-right: 12px; }
        .progress-bar-bg {
            width: 100%; height: 6px; background: #1e293b; border-radius: 3px; overflow: hidden;
        }
        .progress-bar-fill {
            height: 100%; background: var(--accent-green); width: 0%; transition: width 0.2s ease;
        }
        .progress-meta {
            display: flex; justify-content: space-between; font-size: 10.5px; color: var(--win-text-sub);
            font-variant-numeric: tabular-nums;
        }
        .status-badge {
            font-weight: 700;
        }
        .status-badge.DOWNLOADING { color: var(--accent-blue); }
        .status-badge.COMPLETED { color: var(--accent-green); }
        .status-badge.ERROR { color: var(--accent-red); }
        .status-badge.PAUSED { color: var(--accent-amber); }
        .status-badge.QUEUED { color: #94a3b8; }

        .cell-actions { display: flex; gap: 4px; }
        .row-action-btn {
            width: 26px; height: 26px; border: 1px solid #334155; border-radius: 4px;
            background: var(--win-hover); color: var(--win-text-sub); display: flex; align-items: center; justify-content: center;
            cursor: pointer; transition: background-color 0.1s ease, color 0.1s ease, border-color 0.1s ease;
        }
        .row-action-btn:hover { background: #334155; color: var(--win-text); border-color: #475569; }
        .row-action-btn.delete-btn:hover { background: rgba(239, 68, 68, 0.2); color: #f87171; border-color: #ef4444; }
        .row-action-btn:disabled { opacity: 0.35; cursor: not-allowed; }
        .row-action-btn svg { width: 13px; height: 13px; fill: currentColor; }

        .grid-empty-state {
            margin: auto; display: flex; flex-direction: column; align-items: center;
            justify-content: center; gap: 12px; color: #64748b; padding: 60px 0;
        }
        .grid-empty-state svg { width: 44px; height: 44px; fill: #334155; }
        .grid-empty-state span { font-size: 13px; }

        /* Bottom Status Bar */
        .app-statusbar {
            height: 26px; background: var(--win-header); border-top: 1px solid var(--win-border);
            display: flex; align-items: center; padding: 0 12px; font-size: 11px; color: var(--win-text-sub);
            gap: 16px;
        }
        .sb-status-item { display: flex; align-items: center; gap: 6px; }
        .sb-status-item.right { margin-left: auto; font-weight: 600; color: var(--accent-green); }

        /* Modals */
        .modal-backdrop {
            position: fixed; inset: 0; background: rgba(0, 0, 0, 0.65); display: none;
            align-items: center; justify-content: center; z-index: 1000;
        }
        .modal-card {
            background: var(--win-card); border: 1px solid #334155; border-radius: 8px;
            width: 640px; max-width: 95vw; box-shadow: 0 16px 36px rgba(0,0,0,0.5);
            display: flex; flex-direction: column; overflow: hidden; color: var(--win-text);
            overscroll-behavior: contain;
        }
        .modal-close-btn {
            background: transparent; border: none; color: var(--win-text-sub); font-size: 15px;
            cursor: pointer; padding: 2px 6px; border-radius: 4px; line-height: 1;
        }
        .modal-close-btn:hover { background: var(--win-active); color: var(--win-text); }
        .modal-header {
            background: var(--win-hover); padding: 10px 16px; border-bottom: 1px solid var(--win-border);
            display: flex; align-items: center; justify-content: space-between;
            font-size: 13px; font-weight: 700; color: var(--win-text);
        }
        .modal-body { padding: 18px 20px; display: flex; flex-direction: column; gap: 12px; max-height: 75vh; overflow-y: auto; overscroll-behavior: contain; }
        .modal-footer {
            background: var(--win-header); padding: 10px 16px; border-top: 1px solid var(--win-border);
            display: flex; justify-content: flex-end; gap: 8px;
        }
    </style>
</head>
<body>

<div class="app-window">
    <!-- Header -->
    <div class="app-header">
        <div class="app-menubar">
            <div class="app-title-tag">
                <div class="app-logo-badge">
                    <svg viewBox="0 0 24 24"><path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM17 13l-5 5-5-5h3V9h4v4h3z"/></svg>
                </div>
                <span>{{ app_name }}</span>
                <span style="font-weight: 400; color: #64748b;">— {{ app_tagline }} (v{{ app_version }})</span>
            </div>
            <div style="font-size: 11px; color: #64748b;">
                Bundled Portable Engine • Clean Title Filter Active
            </div>
        </div>

        <!-- Top Navigation Tabs (Kotato Style) -->
        <div class="app-tabs">
            <button class="tab-btn active" id="tab-download-btn" onclick="switchTab('download')">
                <svg viewBox="0 0 24 24" style="width: 14px; height: 14px; fill: currentColor;"><path d="M19 13h-6v6h-2v-6H5v-2h6V5h2v6h6v2z"/></svg>
                <span>Download</span>
            </button>
            <button class="tab-btn" id="tab-tasks-btn" onclick="switchTab('tasks')">
                <svg viewBox="0 0 24 24" style="width: 14px; height: 14px; fill: currentColor;"><path d="M4 6h16v2H4zm0 5h16v2H4zm0 5h16v2H4z"/></svg>
                <span>Tasks (<span id="tab-task-count">0</span>)</span>
            </button>
            <button class="tab-btn" id="tab-convert-btn" onclick="switchTab('convert')">
                <svg viewBox="0 0 24 24" style="width: 14px; height: 14px; fill: currentColor;"><path d="M12 3v10.55c-.59-.34-1.27-.55-2-.55-2.21 0-4 1.79-4 4s1.79 4 4 4 4-1.79 4-4V7h4V3h-6z"/></svg>
                <span>Convert</span>
            </button>
            <button class="tab-btn" id="tab-history-btn" onclick="switchTab('history')">
                <svg viewBox="0 0 24 24" style="width: 14px; height: 14px; fill: currentColor;"><path d="M13 3a9 9 0 0 0-9 9H1l3.89 3.89.07.14L9 12H6c0-3.87 3.13-7 7-7s7 3.13 7 7-3.13 7-7 7c-1.93 0-3.68-.79-4.94-2.06l-1.42 1.42A8.954 8.954 0 0 0 13 21a9 9 0 0 0 0-18zm-1 5v5l4.28 2.54.72-1.21-3.5-2.08V8H12z"/></svg>
                <span>History</span>
            </button>
        </div>

        <!-- Action Toolbar -->
        <div class="app-toolbar">
            <button id="btn-paste-detect" class="tb-button highlight" onclick="try{var p=pasteClipboardDirect();if(p&&p.catch)p.catch(function(e){var el=document.getElementById('composer-notice');if(el){el.style.display='block';el.style.color='#b91c1c';el.textContent='Paste failed: '+((e&&e.message)||e);}});}catch(e){var el=document.getElementById('composer-notice');if(el){el.style.display='block';el.style.color='#b91c1c';el.textContent='UI not ready: '+((e&&e.message)||e);}}" title="Read clipboard, auto-extract all links line-by-line, and open Download composer">
                <svg viewBox="0 0 24 24" fill="#15803d"><path d="M19 2h-4.18C14.4.84 13.3 0 12 0c-1.3 0-2.4.84-2.82 2H5c-1.1 0-2 .9-2 2v16c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm-7 0c.55 0 1 .45 1 1s-.45 1-1 1-1-.45-1-1 .45-1 1-1zm7 18H5V4h2v3h10V4h2v16z"/></svg>
                <span>Paste Link</span>
            </button>

            <button class="tb-button" id="btn-start-all" onclick="startAllTasks()" title="Start or resume all queued / paused downloads">
                <svg viewBox="0 0 24 24" fill="#15803d"><path d="M8 5v14l11-7z"/></svg>
                <span>Start All</span>
            </button>

            <button class="tb-button" id="btn-pause-all" onclick="pauseAllTasks()" title="Pause all active downloads">
                <svg viewBox="0 0 24 24" fill="#d97706"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>
                <span>Pause All</span>
            </button>

            <div class="tb-separator"></div>

            <button class="tb-button" onclick="removeCompletedTasks()" title="Remove all completed tasks from the grid">
                <svg viewBox="0 0 24 24" fill="#64748b"><path d="M9 16.2L4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4L9 16.2z"/></svg>
                <span>Remove Completed</span>
            </button>

            <button class="tb-button" onclick="clearAllTasks()" title="Clear all tasks from the grid">
                <svg viewBox="0 0 24 24" fill="#dc2626"><path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/></svg>
                <span>Clear All</span>
            </button>

            <div class="tb-separator"></div>

            <button class="tb-button" onclick="openDownloadFolder()" title="Open the current save folder in Windows Explorer">
                <svg viewBox="0 0 24 24" fill="#2563eb"><path d="M10 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/></svg>
                <span>Open Folder</span>
            </button>

            <button class="tb-button" onclick="openExcelTracker()" title="Open Excel history spreadsheet tracking all titles and full descriptions">
                <svg viewBox="0 0 24 24" fill="#15803d"><path d="M19 3H5c-1.1 0-2 .9-2 2v14c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V5c0-1.1-.9-2-2-2zm-2 10h-4v4h-2v-4H7v-2h4V7h2v4h4v2z"/></svg>
                <span>Excel Tracker</span>
            </button>

            <button class="tb-button" onclick="syncTrackerCloud()" title="Sync download history to GitHub cloud">
                <svg viewBox="0 0 24 24" fill="#0284c7"><path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM14 13v4h-4v-4H7l5-5 5 5h-3z"/></svg>
                <span>Cloud Sync</span>
            </button>

            <button class="tb-button" onclick="openLogsModal()" title="View live engine and execution logs">
                <svg viewBox="0 0 24 24" fill="#475569"><path d="M14 2H6c-1.1 0-1.99.9-1.99 2L4 20c0 1.1.89 2 1.99 2H18c1.1 0 2-.9 2-2V8l-6-6zm2 16H8v-2h8v2zm0-4H8v-2h8v2zm-3-5V3.5L18.5 9H13z"/></svg>
                <span>Logs</span>
            </button>

            <button class="tb-button" onclick="openUpdateModal()" title="Check for app updates or dynamic extractor updates">
                <svg viewBox="0 0 24 24" fill="#7c3aed"><path d="M12 4V1L8 5l4 4V6c3.31 0 6 2.69 6 6 0 1.01-.25 1.97-.7 2.8l1.46 1.46A7.93 7.93 0 0 0 20 12c0-4.42-3.58-8-8-8zm0 14c-3.31 0-6-2.69-6-6 0-1.01.25-1.97.7-2.8L5.24 7.74A7.93 7.93 0 0 0 4 12c0 4.42 3.58 8 8 8v3l4-4-4-4v3z"/></svg>
                <span>Updates</span>
            </button>
        </div>
    </div>

    <!-- Main Workspace -->
    <div class="app-body">

        <!-- 1. DOWNLOAD COMPOSER VIEW -->
        <div class="view-panel active" id="view-download">
            <div class="composer-view">
                <div class="composer-card">
                    <div class="composer-header-row">
                        <span class="composer-title">Video or audio links (One link per line):</span>
                        <span class="badge-count" id="composer-count-badge">0 links detected</span>
                    </div>

                    <!-- Large Multi-Line Textarea with Auto-Break Formatter -->
                    <textarea id="composer-urls-input" class="composer-textarea" oninput="updateComposerCount()" onchange="updateComposerCount()" onkeyup="updateComposerCount()" onpaste="setTimeout(formatTextareaWithLineBreakers, 30)" placeholder="Paste video or audio links here (one link per line)...&#10;Paste individual links, comma-separated lists, or large blocks: links will automatically be extracted and formatted onto individual lines with line breaks!&#10;&#10;Supports: Facebook (Videos & Reels), YouTube, Instagram, TikTok, Twitter/X, and 1,000+ sources."></textarea>

                    <div class="composer-btn-bar">
                        <div class="action-group-left">
                            <button class="composer-btn" onclick="pasteClipboardToComposer()">
                                <svg viewBox="0 0 24 24" style="width: 14px; height: 14px; fill: #60a5fa;"><path d="M19 2h-4.18C14.4.84 13.3 0 12 0c-1.3 0-2.4.84-2.82 2H5c-1.1 0-2 .9-2 2v16c0 1.1.9 2 2 2h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2zm-7 0c.55 0 1 .45 1 1s-.45 1-1 1-1-.45-1-1 .45-1 1-1zm7 18H5V4h2v3h10V4h2v16z"/></svg>
                                <span>Paste Link</span>
                            </button>
                            <label class="composer-btn" style="cursor: pointer;" title="Import links from any .txt or .csv file">
                                <svg viewBox="0 0 24 24" style="width: 14px; height: 14px; fill: #fbbf24;"><path d="M20 6h-8l-2-2H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2zm0 12H4V8h16v10z"/></svg>
                                <span>Load from File...</span>
                                <input type="file" id="file-link-input" accept=".txt,.csv" style="display: none;" onchange="importLinksFromFile(event)">
                            </label>
                            <button class="composer-btn danger" onclick="clearComposer()">
                                <span>Clear</span>
                            </button>
                        </div>
                        <div style="font-size: 11px; color: #64748b;">
                            Smart Breaker active: Multiple URLs are automatically split line-by-line.
                        </div>
                    </div>

                    <div class="composer-grid-settings">
                        <div class="setting-field">
                            <label class="setting-label">Quality Preset</label>
                            <select id="composer-quality-select" class="setting-select">
                                <option value="Best Quality" selected>⭐ Best (Original Uploaded Quality - No Upscaling)</option>
                                <option value="1080p">1080p Full HD (Max 1080p)</option>
                                <option value="720p">720p HD (Max 720p)</option>
                                <option value="480p">480p SD (Standard)</option>
                                <option value="360p">360p Low (Mobile / Data Saver)</option>
                                <option value="Audio Only">🎵 Audio Only (MP3 192k / Best Audio)</option>
                            </select>
                        </div>

                        <div class="setting-field">
                            <label class="setting-label">Simultaneous Parallel Downloads</label>
                            <select id="composer-parallel-select" class="setting-select">
                                <option value="2" selected>2 Simultaneous (Balanced / Recommended)</option>
                                <option value="1">1 by 1 (Best for Slow Internet)</option>
                                <option value="4">4 Simultaneous (Fast Internet)</option>
                                <option value="6">6 Simultaneous</option>
                            </select>
                        </div>
                    </div>

                    <div class="setting-field">
                        <label class="setting-label">Stop at link (optional) — for profile/page links</label>
                        <input type="text" id="composer-stop-at" class="setting-input" placeholder="Paste a video link. When expanding a page/profile, it will stop when this link is found.">
                    </div>

                    <div class="setting-field">
                        <label class="setting-label">Save To Folder</label>
                        <div class="folder-row">
                            <input type="text" id="composer-save-dir" class="setting-input" value="{{ default_dir }}">
                            <button class="composer-btn" onclick="pickSaveFolder()">Browse...</button>
                        </div>
                    </div>

                    <div class="setting-field">
                        <label class="setting-label">Login / Browser Cookies (Optional — helps with TikTok rate limits &amp; private videos)</label>
                        <div class="folder-row">
                            <select id="cookies-browser-select" class="setting-select" onchange="onCookiesSourceChange()">
                                <option value="">No Cookies (Default)</option>
                                <option value="firefox">Use Firefox Login Cookies</option>
                                <option value="chrome">Use Chrome Login Cookies</option>
                                <option value="edge">Use Edge Login Cookies</option>
                                <option value="brave">Use Brave Login Cookies</option>
                                <option value="file">Use cookies.txt File...</option>
                            </select>
                            <span id="cookies-status-badge" style="font-size:11px; color:#64748b; white-space:nowrap;"></span>
                        </div>
                        <div id="cookies-file-row" class="folder-row" style="display:none; margin-top:6px;">
                            <input type="text" id="cookies-file-input" class="setting-input" placeholder="Path to exported cookies.txt" onchange="saveCookiesFilePath()">
                            <button class="composer-btn" onclick="pickCookiesFile()">Browse...</button>
                            <input type="file" id="cookies-file-picker" accept=".txt,text/plain" style="display:none;" onchange="onCookiesFileChosen(this)">
                        </div>
                    </div>

                    <div style="display:flex; gap:10px; flex-wrap:wrap;">
                        <button id="btn-download-now" class="btn-download-hero" onclick="try{submitComposerDownload().catch(function(e){var el=document.getElementById('composer-notice');if(el){el.style.display='block';el.style.color='#b91c1c';el.textContent='Download failed: '+(e&&e.message||e);}})}catch(e){var el=document.getElementById('composer-notice');if(el){el.style.display='block';el.style.color='#b91c1c';el.textContent='UI not ready: '+(e&&e.message||e);}}" style="flex:1; min-width:220px;">
                            <svg viewBox="0 0 24 24"><path d="M19.35 10.04C18.67 6.59 15.64 4 12 4 9.11 4 6.6 5.64 5.35 8.04 2.34 8.36 0 10.91 0 14c0 3.31 2.69 6 6 6h13c2.76 0 5-2.24 5-5 0-2.64-2.05-4.78-4.65-4.96zM17 13l-5 5-5-5h3V9h4v4h3z"/></svg>
                            <span>Download Now</span>
                        </button>
                        <button class="composer-btn" onclick="expandPageLinks()" style="min-width:220px; height:42px; font-size:12px; font-weight:700;">
                            Get Videos From Page/Profile
                        </button>
                    </div>
                    <p id="composer-notice" style="font-size:11px; color:#15803d; min-height:16px; display:none;"></p>
                    <p id="expand-status" style="font-size:11px; color:#64748b; min-height:16px;"></p>
                </div>
            </div>
        </div>

        <!-- 2. TASKS GRID VIEW -->
        <div class="view-panel" id="view-tasks">
            <div class="tasks-view">
                <!-- Left Sidebar Filters -->
                <div class="app-sidebar">
                    <div class="sb-category active" id="filter-all" onclick="setFilter('All')">
                        <svg viewBox="0 0 24 24"><path d="M4 6h16v2H4zm0 5h16v2H4zm0 5h16v2H4z"/></svg>
                        <span>All</span>
                        <span class="sb-count" id="count-all">0</span>
                    </div>

                    <div class="sb-category" id="filter-processing" onclick="setFilter('Processing')">
                        <svg viewBox="0 0 24 24"><path d="M12 4V1L8 5l4 4V6c3.31 0 6 2.69 6 6 0 1.01-.25 1.97-.7 2.8l1.46 1.46A7.93 7.93 0 0 0 20 12c0-4.42-3.58-8-8-8zm0 14c-3.31 0-6-2.69-6-6 0-1.01.25-1.97.7-2.8L5.24 7.74A7.93 7.93 0 0 0 4 12c0 4.42 3.58 8 8 8v3l4-4-4-4v3z"/></svg>
                        <span>Processing</span>
                        <span class="sb-count" id="count-processing">0</span>
                    </div>

                    <div class="sb-category" id="filter-paused" onclick="setFilter('Paused')">
                        <svg viewBox="0 0 24 24"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>
                        <span>Paused</span>
                        <span class="sb-count" id="count-paused">0</span>
                    </div>

                    <div class="sb-category" id="filter-completed" onclick="setFilter('Completed')">
                        <svg viewBox="0 0 24 24"><path d="M9 16.2L4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4L9 16.2z"/></svg>
                        <span>Completed</span>
                        <span class="sb-count" id="count-completed">0</span>
                    </div>

                    <div class="sb-category" id="filter-failed" onclick="setFilter('Failed')">
                        <svg viewBox="0 0 24 24"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm1 15h-2v-2h2v2zm0-4h-2V7h2v6z"/></svg>
                        <span>Failed</span>
                        <span class="sb-count" id="count-failed">0</span>
                    </div>
                </div>

                <!-- Kotato Table Grid -->
                <div class="grid-container">
                    <div class="grid-header">
                        <div>Icon</div>
                        <div>Source URL</div>
                        <div>Destination (Clean Title)</div>
                        <div>Quality</div>
                        <div>Duration</div>
                        <div>Size</div>
                        <div>Status & Progress</div>
                        <div>Actions</div>
                    </div>

                    <div class="grid-body" id="grid-items">
                        <div class="grid-empty-state" id="empty-state">
                            <svg viewBox="0 0 24 24"><path d="M10 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/></svg>
                            <span>No download tasks. Click <strong>Paste Link</strong> or use the <strong>Download</strong> tab to add videos.</span>
                        </div>
                    </div>
                </div>
            </div>
        </div>

        <!-- 3. CONVERT VIEW -->
        <div class="view-panel" id="view-convert">
            <div class="composer-view">
                <div class="composer-card">
                    <span class="composer-title">Audio / Video Converter</span>
                    <p style="color: #64748b; font-size: 12px; line-height: 1.5;">
                        StreamVault Pro automatically extracts and converts audio directly to MP3 or M4A using bundled FFmpeg.
                        To download audio directly from any video, select <strong>Audio Only (MP3 192k)</strong> in the Quality selector.
                    </p>
                    <button class="composer-btn" style="width: fit-content;" onclick="selectQualityAndSwitch('Audio Only')">
                        🎵 Switch to Audio Only (MP3) Mode
                    </button>
                </div>
            </div>
        </div>

        <!-- 4. HISTORY VIEW -->
        <div class="view-panel" id="view-history">
            <div class="composer-view">
                <div class="composer-card">
                    <div class="composer-header-row">
                        <span class="composer-title">Download History & Metadata Archive</span>
                        <button class="composer-btn" onclick="openExcelTracker()">📊 Open Excel Spreadsheet (.xlsx)</button>
                    </div>
                    <p style="color: #64748b; font-size: 12px; line-height: 1.5;">
                        All downloaded videos, original URLs, clean titles, and complete Facebook descriptions are recorded in the Excel history tracker.
                    </p>
                    <div style="display: flex; gap: 8px;">
                        <button class="composer-btn" onclick="openDownloadFolder()">📁 Open Downloads Folder</button>
                        <button class="composer-btn" onclick="syncTrackerCloud()">☁️ Sync Tracker to GitHub</button>
                    </div>
                </div>
            </div>
        </div>

    </div>

    <!-- Status Bar -->
    <div class="app-statusbar">
        <div class="sb-status-item">
            <span id="sb-status-text">Ready</span>
        </div>
        <div class="sb-status-item">
            <span>Folder:</span>
            <span id="sb-folder-text" style="font-family: monospace; color: #2563eb; cursor: pointer;" onclick="openDownloadFolder()">{{ default_dir }}</span>
        </div>
        <div class="sb-status-item right">
            <span id="sb-speed-text">Speed: 0.00 KB/s</span>
        </div>
    </div>
</div>

<!-- Modal: Execution Logs -->
<div class="modal-backdrop" id="logs-modal">
    <div class="modal-card" style="width: 780px;">
        <div class="modal-header">
            <span>Engine &amp; Multi-Threading Execution Logs</span>
            <button type="button" class="modal-close-btn" aria-label="Close logs modal" onclick="closeLogsModal()">✕</button>
        </div>
        <div class="modal-body">
            <textarea id="logs-textarea" readonly style="height: 340px; background: #0f172a; color: #4ade80; font-family: monospace; font-size: 11px; padding: 12px; border-radius: 4px; resize: none;"></textarea>
        </div>
        <div class="modal-footer">
            <button class="composer-btn" onclick="fetchLogs()">Refresh</button>
            <button class="composer-btn" onclick="copyLogs()">Copy Logs</button>
            <button class="composer-btn" onclick="closeLogsModal()">Close</button>
        </div>
    </div>
</div>

<!-- Modal: Updates -->
<div class="modal-backdrop" id="update-modal">
    <div class="modal-card">
        <div class="modal-header">
            <span>Software &amp; Video Extractor Updates</span>
            <button type="button" class="modal-close-btn" aria-label="Close updates modal" onclick="closeUpdateModal()">✕</button>
        </div>
        <div class="modal-body">
            <div id="update-status-box" style="padding: 12px; background: var(--win-hover); border: 1px solid #334155; border-radius: 4px; font-size: 12px;">
                Checking for updates...
            </div>
            <div style="border-top: 1px solid var(--win-border); padding-top: 10px; margin-top: 6px;">
                <strong>Apply Local Update ZIP (no GitHub release needed):</strong>
                <p style="color: #64748b; font-size: 11px; margin-top: 4px;">
                    For testing/bundled fixes: build or receive a <code>StreamVaultPro.zip</code>, then apply it here. This updates the installed app in place without publishing to GitHub.
                </p>
                <div style="display:flex; gap:8px; margin-top:8px; flex-wrap:wrap; align-items:center;">
                    <input type="text" id="local-update-zip" class="setting-input" placeholder="Path to StreamVaultPro.zip (optional - you can browse)" style="flex:1; min-width:240px;">
                    <button class="composer-btn" onclick="pickLocalUpdateZip()">Browse ZIP...</button>
                    <button class="composer-btn" style="background:#0f766e; color:white;" onclick="applyLocalUpdateZip()">Apply Local ZIP</button>
                </div>
                <p style="color: #94a3b8; font-size: 10px; margin-top: 6px;">
                    Tip: for small code fixes, run from source (<code>.venv&#92;Scripts&#92;python.exe web_app.py</code>) so changes apply immediately with no build. Bundle fixes and publish one GitHub release when ready.
                </p>
            </div>
            <div style="border-top: 1px solid var(--win-border); padding-top: 10px; margin-top: 6px;">
                <strong>Dynamic Extractor Engine:</strong>
                <p style="color: #64748b; font-size: 11px; margin-top: 4px;">
                    When video platforms update their video player algorithms, you can update extraction algorithms on-the-fly without reinstalling.
                </p>
                <button class="composer-btn" style="margin-top: 8px;" onclick="updateEngine()">Update Extraction Algorithms</button>
            </div>
        </div>
        <div class="modal-footer">
            <button class="composer-btn" onclick="closeUpdateModal()">Close</button>
        </div>
    </div>
</div>

<script>
    // State
    let currentTab = 'download';
    let currentFilter = 'All';
    let isPolling = false;
    let allTasks = [];
    let pageNameByUrl = {};

    // --- TAB SWITCHING ---
    function switchTab(tab) {
        currentTab = tab;
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.view-panel').forEach(p => p.classList.remove('active'));

        const btn = document.getElementById('tab-' + tab + '-btn');
        const view = document.getElementById('view-' + tab);
        if (btn) btn.classList.add('active');
        if (view) view.classList.add('active');

        if (tab === 'history') {
            setFilter('Completed');
        }
    }

    function selectQualityAndSwitch(q) {
        document.getElementById('composer-quality-select').value = q;
        switchTab('download');
    }

    // --- URL EXTRACTION & FORMATTING ---
    // Bulletproof: handles spaces, tabs, commas, newlines, quotes, brackets.
    function extractUrls(text) {
        if (!text) return [];
        // Auto-prefix domains without protocol
        let normalized = text.replace(/(^|[\\s,;])((?:www\\.|facebook\\.com|fb\\.watch|youtube\\.com|youtu\\.be|instagram\\.com|tiktok\\.com|twitter\\.com|x\\.com)[^\\s"',<>\\u3000]+)/gi, '$1https://$2');
        const regex = /https?:\\/\\/[^\\s"',<>\\u3000]+/gi;
        const matches = normalized.match(regex) || [];
        return Array.from(new Set(matches.map(u => u.trim().replace(/[)\\]'",;]+$/, '')))).filter(u => u.length > 10);
    }
    window.extractUrls = extractUrls;

    function updateComposerCount() {
        const input = document.getElementById('composer-urls-input');
        if (!input) return;
        const urls = extractUrls(input.value);
        const badge = document.getElementById('composer-count-badge');
        if (badge) {
            badge.textContent = `${urls.length} link(s) detected`;
        }
    }
    window.updateComposerCount = updateComposerCount;

    function formatTextareaWithLineBreakers() {
        const input = document.getElementById('composer-urls-input');
        const urls = extractUrls(input.value);
        if (urls.length > 0) {
            input.value = urls.join('\\n');
        }
        updateComposerCount();
    }

    function showComposerNotice(msg, isError) {
        const el = document.getElementById('composer-notice');
        if (el) {
            el.textContent = msg;
            el.style.color = isError ? '#b91c1c' : '#15803d';
            el.style.display = msg ? 'block' : 'none';
            if (msg && !isError) setTimeout(() => { if (el.textContent === msg) { el.style.display = 'none'; el.textContent = ''; } }, 4000);
        }
        if (isError) {
            try { console.warn(msg); } catch (_) {}
        }
    }

    async function pasteClipboardToComposer() {
        let text = '';
        const isWebview = !!(window.pywebview);
        // In desktop webview, browser clipboard permission can hang or be denied.
        // Prefer the server-side clipboard endpoint (works reliably on Windows).
        if (!isWebview) {
            try {
                if (navigator.clipboard && navigator.clipboard.readText) {
                    const clipPromise = navigator.clipboard.readText();
                    const timeout = new Promise((_, reject) => setTimeout(() => reject(new Error('clipboard timeout')), 1200));
                    text = await Promise.race([clipPromise, timeout]);
                }
            } catch (err) {
                // Fall through to server clipboard
            }
        }
        if (!text) {
            try {
                const resp = await fetch('/api/clipboard');
                const data = await resp.json();
                text = (data && data.text) ? data.text : '';
            } catch (err) {
                showComposerNotice('Could not read clipboard: ' + (err.message || err), true);
                return;
            }
        }
        if (text) {
            const urls = extractUrls(text);
            const input = document.getElementById('composer-urls-input');
            const existing = extractUrls(input.value);
            const merged = Array.from(new Set([...existing, ...urls]));
            input.value = merged.join('\\n');
            updateComposerCount();
            if (merged.length > 0) {
                showComposerNotice(merged.length + ' link(s) ready.', false);
            } else {
                showComposerNotice('Clipboard text found, but no video links were detected. Paste the links directly into the box.', true);
            }
        } else {
            showComposerNotice('Clipboard is empty or access was restricted. Click inside the box and press Ctrl+V.', true);
        }
    }

    async function pasteClipboardDirect() {
        switchTab('download');
        await pasteClipboardToComposer();
    }

    function clearComposer() {
        const input = document.getElementById('composer-urls-input');
        input.value = '';
        pageNameByUrl = {};
        updateComposerCount();
    }

    function importLinksFromFile(event) {
        const file = event.target.files && event.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = function(e) {
            const content = e.target.result;
            if (content) {
                const urls = extractUrls(content);
                const input = document.getElementById('composer-urls-input');
                const existing = extractUrls(input.value);
                const merged = Array.from(new Set([...existing, ...urls]));
                input.value = merged.join('\\n');
                updateComposerCount();
            }
        };
        reader.readAsText(file);
    }

    // --- EXPAND PAGE/PROFILE LINKS (yt-dlp) ---
    async function expandPageLinks() {
        const input = document.getElementById('composer-urls-input');
        const stopInput = document.getElementById('composer-stop-at');
        const statusEl = document.getElementById('expand-status');
        const urls = extractUrls(input.value);

        if (urls.length === 0) {
            showComposerNotice('Paste a public profile/page/channel URL first (TikTok/Instagram/Facebook/YouTube etc.).', true);
            return;
        }

        const stopAt = (stopInput?.value || '').trim();
        statusEl.textContent = 'Scanning page/profile for videos... this can take a moment for large pages.';

        try {
            const resp = await fetch('/api/expand_links', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    urls: urls,
                    stop_at: stopAt,
                    max_items: 5000
                })
            });
            const data = await resp.json();
            if (!resp.ok || data.error) {
                throw new Error(data.error || ('HTTP ' + resp.status));
            }

            const found = Array.isArray(data.urls) ? data.urls : [];
            const existing = extractUrls(input.value);
            const merged = Array.from(new Set([...existing, ...found]));
            input.value = merged.join('\\n');

            // Remember which page/profile each expanded video came from so the
            // Excel tracker can store the page name with every download.
            const sources = Array.isArray(data.sources) ? data.sources : [];
            let mappedFromSource = false;
            for (const src of sources) {
                const pageName = ((src && (src.title || src.source)) || '').trim();
                const srcUrls = Array.isArray(src && src.urls) ? src.urls : [];
                if (pageName && srcUrls.length) {
                    for (const u of srcUrls) pageNameByUrl[u] = pageName;
                    mappedFromSource = true;
                }
            }
            if (!mappedFromSource && found.length) {
                const fallbackName = ((sources[0] && (sources[0].title || sources[0].source)) || '').trim();
                if (fallbackName) {
                    for (const u of found) pageNameByUrl[u] = fallbackName;
                }
            }
            const keptPageNames = {};
            for (const u of merged) {
                if (pageNameByUrl[u]) keptPageNames[u] = pageNameByUrl[u];
            }
            pageNameByUrl = keptPageNames;

            updateComposerCount();

            const stoppedText = data.stopped_at_link ? ' (stopped at stop-link)' : '';
            const pageText = Object.keys(pageNameByUrl).length
                ? ' Page name will be saved in the tracker.'
                : '';
            statusEl.textContent = `Found ${found.length} video link(s)${stoppedText}. Total in box: ${merged.length}.${pageText}`;
            if (found.length === 0) {
                showComposerNotice('No video links found. Make sure the page is public and the URL is correct.', true);
            }
        } catch (e) {
            statusEl.textContent = 'Failed to expand links: ' + e.message;
            showComposerNotice('Failed to expand page/profile links: ' + e.message, true);
        }
    }

    // --- SUBMIT DOWNLOADS ---
    async function submitComposerDownload() {
        const input = document.getElementById('composer-urls-input');
        let urls = extractUrls(input.value);

        // If box is empty, try clipboard automatically (common desktop flow).
        if (urls.length === 0 && !input.value.trim()) {
            showComposerNotice('Reading clipboard...', false);
            await pasteClipboardToComposer();
            urls = extractUrls(input.value);
        }

        if (urls.length === 0) {
            showComposerNotice('No valid video links detected. Paste links (one per line) or click Paste & Detect.', true);
            input.focus();
            return;
        }

        const quality = document.getElementById('composer-quality-select').value;
        const parallel = parseInt(document.getElementById('composer-parallel-select').value) || 4;
        const saveDir = document.getElementById('composer-save-dir').value;

        try {
            const resp = await fetch('/api/download', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    urls: urls,
                    quality: quality,
                    parallel: parallel,
                    save_dir: saveDir,
                    page_names: pageNameByUrl,
                })
            });
            const data = await resp.json();
            if (data.success) {
                // Clear composer
                input.value = '';
                pageNameByUrl = {};
                updateComposerCount();
                // Switch immediately to Tasks tab to view progress!
                switchTab('tasks');
                fetchStatus();
            } else {
                showComposerNotice('Download error: ' + (data.error || 'Unknown error'), true);
            }
        } catch (e) {
            showComposerNotice('Network connection error: ' + e, true);
        }
    }

    // --- SIDEBAR FILTERS ---
    function setFilter(filter) {
        currentFilter = filter;
        document.querySelectorAll('.sb-category').forEach(c => c.classList.remove('active'));
        const el = document.getElementById('filter-' + filter.toLowerCase());
        if (el) el.classList.add('active');
        renderTasksGrid();
    }

    // --- IN-PLACE ULTRA-RESPONSIVE TASK RENDERING ---
    function renderTasksGrid() {
        const container = document.getElementById('grid-items');
        const emptyState = document.getElementById('empty-state');

        // Filter tasks
        const filtered = allTasks.filter(t => {
            if (currentFilter === 'All') return true;
            if (currentFilter === 'Processing') return ['CONNECTING', 'DOWNLOADING', 'POST_PROCESSING'].includes(t.status);
            if (currentFilter === 'Paused') return ['PAUSED', 'CANCELLED'].includes(t.status);
            if (currentFilter === 'Completed') return t.status === 'COMPLETED';
            if (currentFilter === 'Failed') return t.status === 'ERROR';
            return true;
        });

        if (filtered.length === 0) {
            if (emptyState) emptyState.style.display = 'flex';
            // Remove existing task rows
            document.querySelectorAll('.task-row').forEach(r => r.remove());
            return;
        }

        if (emptyState) emptyState.style.display = 'none';

        const existingRowIds = new Set();
        document.querySelectorAll('.task-row').forEach(row => {
            const id = parseInt(row.id.replace('task-row-', ''));
            if (!filtered.some(t => t.id === id)) {
                row.remove();
            } else {
                existingRowIds.add(id);
            }
        });

        filtered.forEach(task => {
            let row = document.getElementById('task-row-' + task.id);
            if (!row) {
                row = document.createElement('div');
                row.className = 'task-row';
                row.id = 'task-row-' + task.id;
                row.innerHTML = `
                    <div class="cell-thumb">
                        <svg viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>
                    </div>
                    <div class="cell-source" title="${task.url}">${task.url}</div>
                    <div class="cell-title" id="title-${task.id}" title="${task.title || task.url}">${task.title || 'Connecting...'}</div>
                    <div><span class="quality-pill" id="qual-${task.id}">Best</span></div>
                    <div class="cell-duration" id="dur-${task.id}">—</div>
                    <div class="cell-size" id="size-${task.id}">—</div>
                    <div class="cell-progress">
                        <div class="progress-bar-bg">
                            <div class="progress-bar-fill" id="pbar-${task.id}" style="width: 0%;"></div>
                        </div>
                        <div class="progress-meta">
                            <span class="status-badge" id="badge-${task.id}">QUEUED</span>
                            <span id="speed-${task.id}">—</span>
                        </div>
                    </div>
                    <div class="cell-actions" id="actions-${task.id}">
                        <button class="row-action-btn" id="toggle-btn-${task.id}" onclick="toggleTask(${task.id})" title="Pause / Resume" aria-label="Pause or resume task">
                            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>
                        </button>
                        <button class="row-action-btn" onclick="openDownloadFolder()" title="Open Folder" aria-label="Open download folder">
                            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M10 4H4c-1.1 0-1.99.9-1.99 2L2 18c0 1.1.9 2 2 2h16c1.1 0 2-.9 2-2V8c0-1.1-.9-2-2-2h-8l-2-2z"/></svg>
                        </button>
                        <button class="row-action-btn delete-btn" onclick="deleteTask(${task.id})" title="Delete this task" aria-label="Delete this task">
                            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="M6 19c0 1.1.9 2 2 2h8c1.1 0 2-.9 2-2V7H6v12zM19 4h-3.5l-1-1h-5l-1 1H5v2h14V4z"/></svg>
                        </button>
                    </div>
                `;
                container.appendChild(row);
            }

            // In-place text/attribute updates (lightweight, zero DOM rebuild)
            const titleEl = document.getElementById('title-' + task.id);
            if (titleEl && task.title && titleEl.textContent !== task.title) {
                titleEl.textContent = task.title;
                titleEl.title = task.error_message ? `${task.title}\nError: ${task.error_message}` : task.title;
            }

            const pbar = document.getElementById('pbar-' + task.id);
            if (pbar) {
                pbar.style.width = task.percent + '%';
                if (task.status === 'ERROR') pbar.style.background = '#ef4444';
                else if (task.status === 'COMPLETED') pbar.style.background = '#22c55e';
                else if (task.status === 'PAUSED') pbar.style.background = '#f59e0b';
                else pbar.style.background = '#3b82f6';
            }

            const badge = document.getElementById('badge-' + task.id);
            if (badge) {
                badge.className = 'status-badge ' + task.status;
                badge.textContent = `${task.status} (${task.percent}%)`;
                if (task.error_message) badge.title = task.error_message;
            }

            const speed = document.getElementById('speed-' + task.id);
            if (speed) {
                if (task.status === 'ERROR' && task.error_message) {
                    speed.textContent = task.error_message.slice(0, 28) + (task.error_message.length > 28 ? '…' : '');
                    speed.title = task.error_message;
                } else {
                    speed.textContent = task.speed !== '—' ? `${task.speed} • ETA ${task.eta}` : task.status;
                }
            }

            const toggleBtn = document.getElementById('toggle-btn-' + task.id);
            if (toggleBtn) {
                const isActive = ['DOWNLOADING', 'CONNECTING', 'QUEUED', 'POST_PROCESSING'].includes(task.status);
                const isError = task.status === 'ERROR';
                const isCompleted = task.status === 'COMPLETED';
                if (isCompleted) {
                    toggleBtn.disabled = true;
                    toggleBtn.title = 'Completed';
                    toggleBtn.setAttribute('aria-label', 'Completed');
                    toggleBtn.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M9 16.2L4.8 12l-1.4 1.4L9 19 21 7l-1.4-1.4L9 16.2z"/></svg>';
                } else if (isActive) {
                    toggleBtn.disabled = false;
                    toggleBtn.title = 'Pause this task';
                    toggleBtn.setAttribute('aria-label', 'Pause this task');
                    toggleBtn.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M6 19h4V5H6v14zm8-14v14h4V5h-4z"/></svg>';
                } else if (isError) {
                    toggleBtn.disabled = false;
                    toggleBtn.title = 'Retry / Restart this task';
                    toggleBtn.setAttribute('aria-label', 'Retry or restart this task');
                    toggleBtn.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M17.65 6.35A7.958 7.958 0 0 0 12 4c-4.42 0-7.99 3.58-7.99 8s3.57 8 7.99 8c3.73 0 6.84-2.55 7.73-6h-2.08A5.99 5.99 0 0 1 12 18c-3.31 0-6-2.69-6-6s2.69-6 6-6c1.66 0 3.14.69 4.22 1.78L13 11h7V4l-2.35 2.35z"/></svg>';
                } else {
                    toggleBtn.disabled = false;
                    toggleBtn.title = 'Start / Resume this task';
                    toggleBtn.setAttribute('aria-label', 'Start or resume this task');
                    toggleBtn.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>';
                }
            }

            const dur = document.getElementById('dur-' + task.id);
            if (dur && task.duration_str) dur.textContent = task.duration_str;

            const size = document.getElementById('size-' + task.id);
            if (size && task.total_bytes) size.textContent = `${task.downloaded_bytes} / ${task.total_bytes}`;
        });
    }

    // --- STATUS POLLING ---
    async function fetchStatus() {
        if (isPolling) return;
        isPolling = true;

        try {
            const resp = await fetch('/api/status');
            const data = await resp.json();

            allTasks = data.tasks || [];

            // Update tab badge
            document.getElementById('tab-task-count').textContent = allTasks.length;

            // Update sidebar counts
            document.getElementById('count-all').textContent = data.total || 0;
            document.getElementById('count-processing').textContent = data.active || 0;
            document.getElementById('count-paused').textContent = data.paused || 0;
            document.getElementById('count-completed').textContent = data.completed || 0;
            document.getElementById('count-failed').textContent = data.errors || 0;

            // Update status bar
            const sbStatus = document.getElementById('sb-status-text');
            if (data.is_busy) {
                sbStatus.textContent = `Downloading ${data.active} of ${data.total} tasks (${data.overall_percent}%) • Sleep Prevention Active`;
                document.getElementById('btn-pause-all').disabled = false;
            } else {
                sbStatus.textContent = data.total > 0 ? `Ready (${data.completed}/${data.total} completed)` : 'Ready';
                document.getElementById('btn-pause-all').disabled = true;
            }

            // Calculate aggregate speed
            let totalSpeedBytes = 0;
            allTasks.forEach(t => {
                if (['DOWNLOADING', 'CONNECTING'].includes(t.status) && t.speed && t.speed.includes('/s')) {
                    const parts = t.speed.split(' ');
                    const val = parseFloat(parts[0]);
                    const unit = parts[1];
                    if (!isNaN(val)) {
                        if (unit.startsWith('KiB')) totalSpeedBytes += val * 1024;
                        else if (unit.startsWith('MiB')) totalSpeedBytes += val * 1024 * 1024;
                        else if (unit.startsWith('GiB')) totalSpeedBytes += val * 1024 * 1024 * 1024;
                        else totalSpeedBytes += val;
                    }
                }
            });

            const speedText = totalSpeedBytes > 1024 * 1024
                ? (totalSpeedBytes / (1024 * 1024)).toFixed(2) + ' MB/s'
                : (totalSpeedBytes / 1024).toFixed(1) + ' KB/s';
            document.getElementById('sb-speed-text').textContent = 'Total Speed: ' + speedText;

            // In-place update grid
            renderTasksGrid();

        } catch (e) {
            // Ignore temporary network interruptions
        } finally {
            isPolling = false;
        }
    }

    // --- ACTIONS ---
    async function startAllTasks() {
        const input = document.getElementById('composer-urls-input');
        if (input && currentTab === 'download') {
            const urls = extractUrls(input.value);
            if (urls.length > 0) {
                await submitComposerDownload();
                return;
            }
        }
        const parallelEl = document.getElementById('composer-parallel-select');
        const parallel = (parallelEl && parseInt(parallelEl.value)) || 2;
        await fetch('/api/start_all', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ parallel: parallel }) });
        fetchStatus();
    }

    async function pauseAllTasks() {
        await fetch('/api/pause_all', { method: 'POST' });
        fetchStatus();
    }

    async function removeCompletedTasks() {
        await fetch('/api/remove_completed', { method: 'POST' });
        fetchStatus();
    }

    async function clearAllTasks() {
        if (confirm('Clear all tasks from the download list?')) {
            await fetch('/api/clear_all', { method: 'POST' });
            fetchStatus();
        }
    }

    async function toggleTask(taskId) {
        const task = allTasks.find(t => t.id === taskId);
        const currentStatus = task ? task.status : 'PAUSED';
        if (['DOWNLOADING', 'CONNECTING', 'QUEUED', 'POST_PROCESSING'].includes(currentStatus)) {
            await fetch('/api/pause_task', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_id: taskId }) });
        } else {
            await fetch('/api/resume_task', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_id: taskId }) });
        }
        fetchStatus();
    }

    async function deleteTask(taskId) {
        const resp = await fetch('/api/remove_task', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task_id: taskId }) });
        if (resp.ok) {
            const row = document.getElementById('task-row-' + taskId);
            if (row) row.remove();
        }
        fetchStatus();
    }

    async function openDownloadFolder() {
        const folder = document.getElementById('composer-save-dir').value;
        await fetch('/api/open_folder', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ folder: folder }) });
    }

    async function pickSaveFolder() {
        try {
            const resp = await fetch('/api/pick_folder', { method: 'POST' });
            const data = await resp.json();
            if (data.cancelled) return;
            if (!resp.ok || data.success === false) throw new Error(data.error || ('HTTP ' + resp.status));
            if (data.path) {
                document.getElementById('composer-save-dir').value = data.path;
                const sb = document.getElementById('sb-folder-text');
                if (sb) sb.textContent = data.path;
            }
        } catch (e) {
            alert('Could not open folder picker: ' + (e.message || e) + '. You can also type or paste the folder path in the box.');
        }
    }

    async function openExcelTracker() {
        const folder = document.getElementById('composer-save-dir').value;
        await fetch('/api/open_tracker', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ folder: folder }) });
    }

    async function syncTrackerCloud() {
        alert('Syncing Excel download history to GitHub cloud...');
        const resp = await fetch('/api/sync_cloud', { method: 'POST' });
        const data = await resp.json();
        alert(data.message || (data.success ? 'Successfully synced to cloud!' : 'Sync notice: ' + (data.error || 'Done')));
    }

    // --- MODALS ---
    let logsPollTimer = null;
    function openLogsModal() {
        document.getElementById('logs-modal').style.display = 'flex';
        fetchLogs();
        if (logsPollTimer) clearInterval(logsPollTimer);
        logsPollTimer = setInterval(fetchLogs, 1500);
    }
    function closeLogsModal() {
        document.getElementById('logs-modal').style.display = 'none';
        if (logsPollTimer) clearInterval(logsPollTimer);
        logsPollTimer = null;
    }

    async function fetchLogs() {
        try {
            const resp = await fetch('/api/logs');
            const data = await resp.json();
            const ta = document.getElementById('logs-textarea');
            if (ta) {
                const logs = data.logs || [];
                ta.value = logs.length > 0 ? logs.join('\\n') : '[No logs recorded yet. Start a download to view live engine output.]';
                ta.scrollTop = ta.scrollHeight;
            }
        } catch (e) {}
    }

    function copyLogs() {
        const text = document.getElementById('logs-textarea').value;
        navigator.clipboard.writeText(text);
        alert('Logs copied to clipboard!');
    }

    function openUpdateModal() {
        document.getElementById('update-modal').style.display = 'flex';
        checkUpdates();
    }
    function closeUpdateModal() { document.getElementById('update-modal').style.display = 'none'; }

    function escapeHtml(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
        });
    }

    async function checkUpdates() {
        const box = document.getElementById('update-status-box');
        box.innerHTML = 'Checking GitHub releases for updates...';
        try {
            // If an update is already running, show live progress instead of overwriting it.
            try {
                const sresp = await fetch('/api/update_status');
                const st = await sresp.json();
                if (st && st.active) { startUpdatePolling(); return; }
            } catch (e) { /* ignore */ }

            const resp = await fetch('/api/check_update');
            const data = await resp.json();
            const latest = escapeHtml(data.latest_version || 'unknown');
            const current = escapeHtml(data.current_version || '1.0.0');
            const hasUpdate = Boolean(data.has_update);
            const heading = hasUpdate
                ? `New Upload Available: v${latest}`
                : `You are up to date (v${current})`;
            const buttonLabel = hasUpdate
                ? 'Download & Apply Latest Upload'
                : 'Download / Re-apply Latest Upload';
            const notesLink = data.release_page
                ? `<a href="${escapeHtml(data.release_page)}" target="_blank" rel="noopener" style="margin-top:8px; color:#2563eb; font-size:12px;">View release notes</a>`
                : '';
            const errorText = data.error
                ? `<div style="margin-top:8px; color:#dc2626;">${escapeHtml(data.error)}</div>`
                : '';

            box.innerHTML = `
                <strong style="color: #16a34a;">${heading}</strong><br>
                <span style="color: #64748b;">Installed: ${current} &nbsp;|&nbsp; Latest upload: ${latest}</span><br>
                <div style="margin-top: 10px; display: flex; gap: 10px; flex-wrap: wrap; align-items: center;">
                    <button class="composer-btn" style="background: #2563eb; color: white;" onclick="applyLatestUpdate()">
                        ${buttonLabel}
                    </button>
                    ${notesLink}
                </div>
                <p style="color: #64748b; font-size: 11px; margin-top: 8px;">
                    Downloads the newest release from GitHub and updates this app in place - no manual reinstall needed.
                </p>
                ${errorText}
            `;
        } catch (e) {
            box.innerHTML = 'Unable to check for updates: ' + escapeHtml(e.message || e);
        }
    }

    let updatePollTimer = null;

    function renderUpdateProgress(status) {
        const box = document.getElementById('update-status-box');
        const pct = Math.max(0, Math.min(100, Number(status.percent || 0)));
        const phase = escapeHtml(status.phase || 'working');
        const msg = escapeHtml(status.message || 'Working...');
        const err = status.error ? `<div style="color:#dc2626; margin-top:8px;">${escapeHtml(status.error)}</div>` : '';
        const bytes = (status.total_bytes > 0)
            ? `<div style="color:#64748b; font-size:11px; margin-top:4px;">${(Number(status.downloaded_bytes||0)/(1024*1024)).toFixed(1)} / ${(Number(status.total_bytes||0)/(1024*1024)).toFixed(1)} MB</div>`
            : (status.downloaded_bytes > 0 ? `<div style="color:#64748b; font-size:11px; margin-top:4px;">${(Number(status.downloaded_bytes||0)/(1024*1024)).toFixed(1)} MB</div>` : '');
        box.innerHTML = `
            <div style="display:flex; justify-content:space-between; gap:10px; align-items:center;">
                <strong style="color:#0f172a;">${msg}</strong>
                <span style="font-size:11px; color:#475569;">${pct}%</span>
            </div>
            <div style="margin-top:8px; height:10px; background:#e2e8f0; border-radius:999px; overflow:hidden; border:1px solid #cbd5e1;">
                <div style="height:100%; width:${pct}%; background:linear-gradient(90deg,#0f766e,#22c55e); transition:width .25s ease;"></div>
            </div>
            <div style="margin-top:6px; font-size:11px; color:#64748b; text-transform:capitalize;">Stage: ${phase}</div>
            ${bytes}
            ${err}
        `;
    }

    async function pollUpdateStatus() {
        try {
            const resp = await fetch('/api/update_status');
            const status = await resp.json();
            renderUpdateProgress(status);
            if (status.active) {
                updatePollTimer = setTimeout(pollUpdateStatus, 700);
                return;
            }
            if (status.success === true && status.phase === 'restarting') {
                // app is exiting; keep final message visible
                return;
            }
            if (status.success === true && status.phase === 'extracted') {
                return;
            }
            if (status.success === false) {
                return;
            }
            // idle/no active update; don't keep polling
        } catch (e) {
            const box = document.getElementById('update-status-box');
            box.innerHTML = '<span style="color:#dc2626;">Could not read update progress: ' + escapeHtml(e.message || e) + '</span>';
        }
    }

    function startUpdatePolling() {
        if (updatePollTimer) { clearTimeout(updatePollTimer); updatePollTimer = null; }
        pollUpdateStatus();
    }

    async function applyLatestUpdate() {
        if (!confirm('Download the latest upload and apply it now? The app will close, update, and relaunch automatically.')) return;
        const box = document.getElementById('update-status-box');
        box.innerHTML = 'Starting update...';
        try {
            const resp = await fetch('/api/apply_latest', { method: 'POST' });
            const data = await resp.json();
            if (!resp.ok || data.success === false) {
                throw new Error(data.error || ('HTTP ' + resp.status));
            }
            renderUpdateProgress({ phase: 'starting', percent: 1, message: `Downloading v${data.latest_version || ''} update...` });
            startUpdatePolling();
        } catch (e) {
            box.innerHTML = 'Update failed: ' + escapeHtml(e.message || e);
            alert('Could not start the update: ' + (e.message || e));
        }
    }

    async function applyUpdate(url) {
        if (!confirm('Download and apply update now? The app will close, update, and relaunch.')) return;
        const box = document.getElementById('update-status-box');
        box.innerHTML = 'Starting update...';
        try {
            const resp = await fetch('/api/apply_update', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ download_url: url }) });
            const data = await resp.json();
            if (!resp.ok || data.success === false) throw new Error(data.error || ('HTTP ' + resp.status));
            renderUpdateProgress({ phase: 'starting', percent: 1, message: 'Starting update download...' });
            startUpdatePolling();
        } catch (e) {
            box.innerHTML = '<span style="color:#dc2626;">Update failed: ' + escapeHtml(e.message || e) + '</span>';
            alert('Could not start the update: ' + (e.message || e));
        }
    }

    async function pickLocalUpdateZip() {
        try {
            const resp = await fetch('/api/pick_update_zip', { method: 'POST' });
            const data = await resp.json();
            if (data.cancelled) return;
            if (!resp.ok || data.success === false) throw new Error(data.error || ('HTTP ' + resp.status));
            document.getElementById('local-update-zip').value = data.path || '';
        } catch (e) {
            alert('Could not open file picker: ' + (e.message || e));
        }
    }

    async function applyLocalUpdateZip() {
        const zipPath = (document.getElementById('local-update-zip').value || '').trim();
        if (!zipPath) { alert('Select a local StreamVaultPro.zip first.'); return; }
        if (!confirm('Apply this local update ZIP now? If this is the installed app, it will close, update, and relaunch automatically.')) return;
        const box = document.getElementById('update-status-box');
        box.innerHTML = 'Starting local ZIP update...';
        try {
            const resp = await fetch('/api/apply_update', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ local_path: zipPath })
            });
            const data = await resp.json();
            if (!resp.ok || data.success === false) throw new Error(data.error || ('HTTP ' + resp.status));
            renderUpdateProgress({ phase: 'starting', percent: 1, message: 'Applying local update ZIP...' });
            startUpdatePolling();
        } catch (e) {
            box.innerHTML = '<span style="color:#dc2626;">Local update failed: ' + escapeHtml(e.message || e) + '</span>';
        }
    }

    async function updateEngine() {
        const box = document.getElementById('update-status-box');
        box.innerHTML = 'Updating extraction algorithms from PyPI in background...';
        const resp = await fetch('/api/update_engine', { method: 'POST' });
        const data = await resp.json();
        alert(data.message || (data.success ? 'Extraction engine updated successfully!' : 'Engine update status: ' + data.error));
        box.innerHTML = data.message || 'Extractor updated.';
    }

    async function loadCookiesSettings() {
        try {
            const resp = await fetch('/api/cookies_settings');
            const data = await resp.json();
            const sel = document.getElementById('cookies-browser-select');
            const fileRow = document.getElementById('cookies-file-row');
            const fileInput = document.getElementById('cookies-file-input');
            const badge = document.getElementById('cookies-status-badge');
            if (!sel) return;
            badge.style.color = '#64748b';
            badge.title = '';
            if (data.cookies_file) {
                sel.value = 'file';
                fileRow.style.display = 'flex';
                fileInput.value = data.cookies_file;
                if (data.cookies_file_missing) {
                    badge.textContent = 'cookies.txt file not found — please choose it again';
                    badge.style.color = '#dc2626';
                } else {
                    badge.textContent = 'Using cookies.txt';
                    badge.style.color = '#16a34a';
                }
            } else if (data.cookies_browser) {
                sel.value = data.cookies_browser;
                fileRow.style.display = 'none';
                badge.textContent = 'Using ' + data.cookies_browser;
            } else {
                sel.value = '';
                fileRow.style.display = 'none';
                badge.textContent = '';
            }
            if (data.cookies_note && !data.cookies_file) {
                badge.textContent = data.cookies_note;
                badge.style.color = '#d97706';
                badge.title = data.cookies_note + '. Public videos do not need cookies. Close Chrome fully and re-select it only for private/login videos.';
            }
        } catch (e) {}
    }

    async function saveCookiesSettings(browserVal, fileVal) {
        try {
            const resp = await fetch('/api/cookies_settings', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ cookies_browser: browserVal, cookies_file: fileVal })
            });
            await resp.json();
            await loadCookiesSettings();
        } catch (e) {}
    }

    function onCookiesSourceChange() {
        const sel = document.getElementById('cookies-browser-select');
        const fileRow = document.getElementById('cookies-file-row');
        const fileInput = document.getElementById('cookies-file-input');
        const badge = document.getElementById('cookies-status-badge');
        if (sel.value === 'file') {
            fileRow.style.display = 'flex';
            if (fileInput.value.trim()) {
                saveCookiesSettings('', fileInput.value.trim());
            } else {
                if (badge) { badge.textContent = 'Choose a cookies.txt file...'; badge.style.color = '#64748b'; }
                pickCookiesFile();
            }
        } else {
            fileRow.style.display = 'none';
            saveCookiesSettings(sel.value, '');
        }
    }

    function pickCookiesFile() {
        // A normal file input always lets the user choose from their
        // computer, in the native window and in a browser alike. The old
        // server-side dialog could open hidden behind the app window.
        const picker = document.getElementById('cookies-file-picker');
        if (picker) picker.click();
    }

    async function onCookiesFileChosen(input) {
        const file = input.files && input.files[0];
        input.value = '';
        if (!file) return;
        try {
            const form = new FormData();
            form.append('file', file);
            const resp = await fetch('/api/upload_cookies_file', { method: 'POST', body: form });
            const data = await resp.json();
            if (!resp.ok || data.success === false) throw new Error(data.error || ('HTTP ' + resp.status));
            document.getElementById('cookies-file-input').value = data.path;
            await loadCookiesSettings();
            alert('Cookies file saved: ' + file.name);
        } catch (e) {
            alert('Could not save cookies file: ' + (e.message || e));
        }
    }

    async function saveCookiesFilePath() {
        const path = document.getElementById('cookies-file-input').value.trim();
        if (path) await saveCookiesSettings('', path);
    }

    // --- SETUP LISTENERS ---
    window.addEventListener('DOMContentLoaded', () => {
        const textarea = document.getElementById('composer-urls-input');
        if (textarea) {
            textarea.addEventListener('paste', () => {
                setTimeout(formatTextareaWithLineBreakers, 20);
            });
            textarea.addEventListener('input', updateComposerCount);
        }

        loadCookiesSettings();

        // Poll status every 1000ms
        setInterval(fetchStatus, 1000);
        fetchStatus();
    });
</script>
</body>
</html>
"""


@app.route("/favicon.ico")
def favicon():
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.ico")
    if os.path.isfile(icon_path):
        return send_file(icon_path, mimetype="image/vnd.microsoft.icon")
    return "", 204


@app.route("/")
def index():
    return render_template_string(
        HTML_TEMPLATE,
        default_dir=get_default_download_dir(),
        app_name=APP_NAME,
        app_tagline=APP_TAGLINE,
        app_version=APP_VERSION,
    )


@app.route("/api/clipboard")
def get_clipboard():
    text = ""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32

        user32.OpenClipboard.argtypes = [wintypes.HWND]
        user32.OpenClipboard.restype = wintypes.BOOL
        user32.CloseClipboard.argtypes = []
        user32.CloseClipboard.restype = wintypes.BOOL
        user32.GetClipboardData.argtypes = [wintypes.UINT]
        user32.GetClipboardData.restype = wintypes.HANDLE
        user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
        user32.IsClipboardFormatAvailable.restype = wintypes.BOOL

        kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalLock.restype = wintypes.LPVOID
        kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        kernel32.GlobalUnlock.restype = wintypes.BOOL

        CF_UNICODETEXT = 13
        if user32.OpenClipboard(None):
            try:
                if user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                    h_mem = user32.GetClipboardData(CF_UNICODETEXT)
                    if h_mem:
                        p_mem = kernel32.GlobalLock(h_mem)
                        if p_mem:
                            try:
                                text = ctypes.wstring_at(p_mem)
                            finally:
                                kernel32.GlobalUnlock(h_mem)
            finally:
                user32.CloseClipboard()
    except Exception:
        pass
    return jsonify({"text": text or ""})


@app.route("/api/cleaned_links")
def get_cleaned_links():
    search_dirs = [
        os.path.dirname(os.path.abspath(__file__)),
        os.path.dirname(sys.executable),
        os.getcwd(),
    ]
    all_urls = []
    for d in search_dirs:
        p = os.path.join(d, "cleaned_facebook_links.txt")
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    all_urls = [line.strip() for line in f if line.strip().startswith("http")]
                break
            except Exception:
                pass

    completed_urls = set()
    for t in downloader.tasks:
        if t.status == "COMPLETED":
            completed_urls.add(t.url)

    history_csv = os.path.join(get_default_download_dir(), "download_history.csv")
    if os.path.isfile(history_csv):
        try:
            import csv
            with open(history_csv, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    u = row.get("Video URL", "").strip()
                    if u and row.get("Status", "").strip().upper() == "COMPLETED":
                        completed_urls.add(u)
        except Exception:
            pass

    remaining_urls = [u for u in all_urls if u not in completed_urls]
    return jsonify({
        "urls": all_urls,
        "remaining_urls": remaining_urls,
        "completed_urls": list(completed_urls),
        "count": len(all_urls),
        "remaining_count": len(remaining_urls),
        "completed_count": len(completed_urls),
    })


def _normalize_video_url_for_compare(raw_url: str) -> str:
    """Normalize URLs so stop-at matching works across tracking params/www/mobile variants."""
    value = (raw_url or "").strip()
    if not value:
        return ""
    if not re.match(r"^https?://", value, re.IGNORECASE):
        value = "https://" + value
    try:
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        if host.startswith("m."):
            host = host[2:]
        if host.startswith("web."):
            host = host[4:]

        path = parsed.path or "/"
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]

        # Drop common tracking params but keep meaningful IDs like v=...
        drop_keys = {
            "fbclid", "gclid", "igshid", "igsh", "utm_source", "utm_medium",
            "utm_campaign", "utm_term", "utm_content", "ttclid", "feature",
            "mibextid", "rdid", "share_url", "_r", "_t"
        }
        kept = []
        for k, v in parse_qsl(parsed.query, keep_blank_values=True):
            lk = k.lower()
            if lk in drop_keys:
                continue
            if host.endswith("facebook.com") and (lk.startswith("__cft__") or lk.startswith("__tn__") or lk == "ref"):
                continue
            kept.append((k, v))
        kept.sort()
        query = urlencode(kept, doseq=True)
        return f"{host}{path}?{query}" if query else f"{host}{path}"
    except Exception:
        return value.strip().lower()


def _extract_entry_url(entry: dict, parent_url: str = "") -> str:
    """Best-effort URL extraction from yt-dlp flat entries."""
    if not isinstance(entry, dict):
        return ""
    for key in ("webpage_url", "original_url", "url"):
        val = entry.get(key)
        if isinstance(val, str) and val.startswith("http"):
            return val

    # Fallback: build URL from ie_key/id when possible
    ie_key = str(entry.get("ie_key") or "").lower()
    vid = str(entry.get("id") or "").strip()
    extractor = str(entry.get("extractor") or entry.get("extractor_key") or "").lower()
    uploader = str(entry.get("uploader_id") or entry.get("uploader") or entry.get("channel") or "").strip()
    if uploader.startswith("@"):
        uploader = uploader[1:]

    if vid:
        if "tiktok" in ie_key or "tiktok" in extractor:
            if uploader:
                return f"https://www.tiktok.com/@{uploader}/video/{vid}"
            return f"https://www.tiktok.com/video/{vid}"
        if "instagram" in ie_key or "instagram" in extractor:
            return f"https://www.instagram.com/reel/{vid}/"
        if "facebook" in ie_key or "facebook" in extractor:
            if vid.isdigit():
                return f"https://www.facebook.com/watch/?v={vid}"

    # Last resort: if parent is a direct URL and no entries, return parent
    if isinstance(entry.get("url"), str) and entry.get("url").startswith("http"):
        return entry["url"]
    return ""


def _expand_video_links_from_page(page_url: str, stop_at: str = "", max_items: int = 2000) -> dict:
    """Use yt-dlp extract_flat to collect video links from a profile/page/playlist URL."""
    stop_norm = _normalize_video_url_for_compare(stop_at)
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": True,
        "noplaylist": False,
        "ignoreerrors": True,
        "socket_timeout": 30,
        "source_address": "0.0.0.0",
        "retries": 2,
    }
    settings = load_app_settings()
    if settings.get("cookies_file") and os.path.isfile(settings["cookies_file"]):
        ydl_opts["cookiefile"] = settings["cookies_file"]
    elif settings.get("cookies_browser") in ("chrome", "edge", "firefox", "brave", "opera", "vivaldi", "chromium"):
        ydl_opts["cookiesfrombrowser"] = (settings["cookies_browser"],)

    collected = []
    seen = set()
    stopped = False
    scanned_entries = 0
    source_title = ""

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(page_url, download=False)
    except Exception as e:
        if not (is_cookie_database_error(str(e)) and "cookiesfrombrowser" in ydl_opts):
            raise
        # Browser (e.g. Chrome) is open and locks its cookie database.
        # Public pages do not need cookies, so retry once without them and
        # turn browser cookies off for queued downloads as well.
        browser_name = ydl_opts.pop("cookiesfrombrowser")[0]
        try:
            downloader._disable_browser_cookies_after_error(browser_name)
        except Exception:
            pass
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(page_url, download=False)

    if not info:
        return {"urls": [], "stopped_at_link": False, "scanned_entries": 0, "source_title": ""}

    source_title = str(info.get("title") or info.get("webpage_url_basename") or "")

    # Direct single video page
    if info.get("_type") not in ("playlist", "multi_video") and not info.get("entries"):
        direct = _extract_entry_url(info, page_url) or page_url
        norm = _normalize_video_url_for_compare(direct)
        if norm and (not stop_norm or norm != stop_norm):
            collected.append(direct)
        return {"urls": collected, "stopped_at_link": bool(stop_norm and norm == stop_norm), "scanned_entries": 1, "source_title": source_title}

    entries = info.get("entries") or []
    for entry in entries:
        if entry is None:
            continue
        scanned_entries += 1
        url = _extract_entry_url(entry, page_url)
        if not url:
            continue
        norm = _normalize_video_url_for_compare(url)
        if not norm:
            continue
        if stop_norm and norm == stop_norm:
            stopped = True
            break
        if norm in seen:
            continue
        seen.add(norm)
        collected.append(url)
        if len(collected) >= max_items:
            break

    return {
        "urls": collected,
        "stopped_at_link": stopped,
        "scanned_entries": scanned_entries,
        "source_title": source_title,
    }


@app.route("/api/expand_links", methods=["POST"])
def expand_links():
    data = request.get_json() or {}
    raw_urls = data.get("urls", [])
    stop_at = str(data.get("stop_at", "") or "").strip()
    max_items = int(data.get("max_items", 5000) or 5000)
    max_items = max(1, min(max_items, 20000))

    if not isinstance(raw_urls, list) or not raw_urls:
        return jsonify({"error": "No URLs provided"}), 400

    # Normalize/de-dupe input URLs
    input_urls = []
    seen_inputs = set()
    for u in raw_urls:
        if not isinstance(u, str):
            continue
        s = u.strip()
        if not s:
            continue
        if not re.match(r"^https?://", s, re.IGNORECASE):
            s = "https://" + s
        key = _normalize_video_url_for_compare(s)
        if key in seen_inputs:
            continue
        seen_inputs.add(key)
        input_urls.append(s)

    if not input_urls:
        return jsonify({"error": "No valid URLs provided"}), 400

    all_urls = []
    seen_out = set()
    stopped_at_link = False
    per_source = []

    for src in input_urls:
        try:
            result = _expand_video_links_from_page(src, stop_at=stop_at, max_items=max_items - len(all_urls))
            source_urls = list(result.get("urls", []))
            per_source.append({
                "source": src,
                "count": len(source_urls),
                "stopped_at_link": bool(result.get("stopped_at_link")),
                "title": result.get("source_title", ""),
                "urls": source_urls,
            })
            for u in result.get("urls", []):
                norm = _normalize_video_url_for_compare(u)
                if not norm or norm in seen_out:
                    continue
                seen_out.add(norm)
                all_urls.append(u)
                if len(all_urls) >= max_items:
                    break
            if result.get("stopped_at_link"):
                stopped_at_link = True
                break
            if len(all_urls) >= max_items:
                break
        except Exception as e:
            per_source.append({"source": src, "count": 0, "error": str(e)})
            downloader.log(f"Expand links error for {src}: {e}")

    return jsonify({
        "success": True,
        "urls": all_urls,
        "count": len(all_urls),
        "stopped_at_link": stopped_at_link,
        "sources": per_source,
        "stop_at": stop_at,
    })


@app.route("/api/download", methods=["POST"])
def start_download():
    data = request.get_json() or {}
    urls = data.get("urls", [])
    quality = data.get("quality", "Best Quality")
    parallel = int(data.get("parallel", 4))
    save_dir = data.get("save_dir", "").strip() or get_default_download_dir()
    raw_page_names = data.get("page_names", {})
    page_names = {
        str(k): str(v or "")
        for k, v in raw_page_names.items()
    } if isinstance(raw_page_names, dict) else {}

    if not urls:
        return jsonify({"error": "No URLs provided"}), 400

    format_str = QUALITY_OPTIONS.get(quality, "bestvideo+bestaudio/best")
    os.makedirs(save_dir, exist_ok=True)
    downloader.log(f"Download request received: starting batch of {len(urls)} URLs.")

    downloader.start_download_async(
        urls=urls,
        save_dir=save_dir,
        format_str=format_str,
        max_parallel=parallel,
        page_names=page_names,
    )
    return jsonify({"success": True})


@app.route("/api/status")
def status():
    return jsonify(downloader.get_status_payload())


@app.route("/api/start_all", methods=["POST"])
def start_all():
    data = request.get_json() or {}
    parallel = int(data.get("parallel", 4))
    resumed = downloader.start_all_unfinished(max_parallel=parallel)
    return jsonify({"success": True, "resumed_count": resumed})


@app.route("/api/pause_all", methods=["POST"])
def pause_all():
    downloader.pause_all()
    return jsonify({"success": True})


@app.route("/api/cancel", methods=["POST"])
def cancel_all():
    downloader.pause_all()
    return jsonify({"success": True})


@app.route("/api/resume_task", methods=["POST"])
def resume_task_endpoint():
    data = request.get_json() or {}
    task_id = int(data.get("task_id", 0))
    res = downloader.resume_task(task_id)
    return jsonify({"success": res})


@app.route("/api/pause_task", methods=["POST"])
def pause_task_endpoint():
    data = request.get_json() or {}
    task_id = int(data.get("task_id", 0))
    res = downloader.pause_task(task_id)
    return jsonify({"success": res})


@app.route("/api/remove_task", methods=["POST"])
def remove_task_endpoint():
    data = request.get_json() or {}
    task_id = int(data.get("task_id", 0))
    downloader.remove_task(task_id)
    return jsonify({"success": True})


@app.route("/api/remove_completed", methods=["POST"])
def remove_completed_endpoint():
    downloader.remove_completed()
    return jsonify({"success": True})


@app.route("/api/clear_all", methods=["POST"])
def clear_all_endpoint():
    downloader.clear_all()
    return jsonify({"success": True})


@app.route("/api/open_folder", methods=["POST"])
def open_folder_endpoint():
    data = request.get_json() or {}
    folder = data.get("folder", "").strip() or get_default_download_dir()
    if not os.path.exists(folder):
        os.makedirs(folder, exist_ok=True)
    if sys.platform == "win32":
        try:
            os.startfile(folder)
        except Exception as e:
            return jsonify({"error": f"Could not open folder: {e}"}), 500
    elif sys.platform == "darwin":
        subprocess.run(["open", folder])
    else:
        subprocess.run(["xdg-open", folder])
    return jsonify({"success": True})


@app.route("/api/logs")
def get_logs_endpoint():
    return jsonify({"logs": downloader.get_logs()})


@app.route("/api/open_tracker", methods=["POST"])
def open_tracker_endpoint():
    data = request.get_json() or {}
    folder = data.get("folder", "").strip() or get_default_download_dir()
    os.makedirs(folder, exist_ok=True)
    import threading

    from core.history_tracker import get_tracker_path, migrate_tracker, record_download_history
    xlsx_path = get_tracker_path(folder)
    if not os.path.isfile(xlsx_path):
        record_download_history({
            "status": "INITIALIZED",
            "clean_title": f"{APP_NAME} Tracker",
            "filename": "",
            "raw_title": "",
            "description": "This Excel spreadsheet automatically tracks all downloaded video URLs, clean filenames, and full description captions.",
            "url": "https://github.com/sadeeqdahuwa/Video-Downloader",
            "page_name": "System",
            "size": "—",
            "duration": "—",
            "format": "System",
            "file_path": folder,
        }, folder)

    migration = migrate_tracker(folder)
    if migration.get("changed"):
        from core.history_tracker import sync_tracker_to_cloud
        threading.Thread(
            target=sync_tracker_to_cloud,
            args=(downloader.log,),
            daemon=True,
        ).start()

    if sys.platform == "win32":
        try:
            os.startfile(xlsx_path)
        except Exception as e:
            return jsonify({"error": f"Could not launch Excel: {e}"}), 500
    return jsonify({"success": True, "path": xlsx_path})


@app.route("/api/cookies_settings", methods=["GET", "POST"])
def cookies_settings_endpoint():
    if request.method == "GET":
        settings = load_app_settings()
        cookie_file = settings.get("cookies_file", "")
        return jsonify({
            **settings,
            "cookies_note": getattr(downloader, "_cookies_fallback_note", ""),
            "cookies_file_missing": bool(cookie_file) and not os.path.isfile(cookie_file),
        })
    data = request.get_json() or {}
    allowed_browsers = {"", "firefox", "chrome", "edge", "brave", "opera", "vivaldi", "chromium"}
    browser_val = str(data.get("cookies_browser", "") or "").strip().lower()
    if browser_val not in allowed_browsers:
        browser_val = ""
    file_val = str(data.get("cookies_file", "") or "").strip()
    updated = save_app_settings({
        "cookies_browser": browser_val,
        "cookies_file": file_val,
    })
    # Explicit user choice: give the selected cookie source a fresh chance.
    try:
        downloader.reset_cookie_fallback_state()
    except Exception:
        pass
    return jsonify({"success": True, **updated})


def _native_pick(title, tk_filetypes=None, webview_filetypes=(), folder=False):
    """Open a native file/folder picker in front of the app window.

    Prefer pywebview's own dialog (parented to the app window). The old
    tkinter dialog used a withdrawn root, so on Windows it often opened
    behind the app and the user could not see or select anything.
    Returns the chosen path, or "" if cancelled.
    """
    if _webview_window is not None:
        try:
            import webview
            dialog_type = webview.FOLDER_DIALOG if folder else webview.OPEN_DIALOG
            result = _webview_window.create_file_dialog(
                dialog_type, allow_multiple=False, file_types=tuple(webview_filetypes)
            )
            if result:
                return str(result[0])
            return ""
        except Exception:
            pass  # fall through to tkinter
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.title(title)
    root.geometry("1x1+100+100")
    try:
        root.attributes("-topmost", True)
        root.lift()
        root.focus_force()
        root.update()
    except Exception:
        pass
    try:
        if folder:
            path = filedialog.askdirectory(title=title, parent=root, mustexist=True)
        else:
            path = filedialog.askopenfilename(title=title, parent=root, filetypes=tk_filetypes)
    finally:
        try:
            root.destroy()
        except Exception:
            pass
    return path or ""


@app.route("/api/pick_folder", methods=["POST"])
def pick_folder_endpoint():
    if sys.platform != "win32":
        return jsonify({"success": False, "error": "Folder picker is supported on Windows only."}), 400
    try:
        path = _native_pick("Select save folder", folder=True)
        if not path:
            return jsonify({"success": False, "cancelled": True})
        return jsonify({"success": True, "path": path})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/upload_cookies_file", methods=["POST"])
def upload_cookies_file_endpoint():
    """Save a cookies.txt chosen in the UI file picker to app data."""
    uploaded = request.files.get("file")
    if uploaded is None or not uploaded.filename:
        return jsonify({"success": False, "error": "No file selected."}), 400
    data = uploaded.read(5 * 1024 * 1024 + 1)
    if not data:
        return jsonify({"success": False, "error": "That file is empty."}), 400
    if len(data) > 5 * 1024 * 1024:
        return jsonify({"success": False, "error": "That file is too large to be a cookies.txt (over 5 MB)."}), 400
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return jsonify({"success": False, "error": "That does not look like a text cookies.txt file."}), 400
    sample_lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    has_netscape_rows = any(len(line.split("\t")) >= 6 for line in sample_lines)
    if not has_netscape_rows and "netscape http cookie file" not in text.lower():
        return jsonify({
            "success": False,
            "error": "That file does not look like a Netscape-format cookies.txt export. Export cookies using a Netscape cookies.txt exporter (not JSON) and try again.",
        }), 400
    dest = os.path.join(get_app_data_dir(), "cookies.txt")
    with open(dest, "wb") as f:
        f.write(data)
    save_app_settings({"cookies_browser": "", "cookies_file": dest})
    try:
        downloader.reset_cookie_fallback_state()
    except Exception:
        pass
    return jsonify({"success": True, "path": dest})


@app.route("/api/pick_cookies_file", methods=["POST"])
def pick_cookies_file_endpoint():
    if sys.platform != "win32":
        return jsonify({"success": False, "error": "File picker is supported on Windows only."}), 400
    try:
        path = _native_pick(
            "Select exported cookies.txt file",
            tk_filetypes=[("Cookies text file", "*.txt"), ("All files", "*.*")],
            webview_filetypes=("Cookies text file (*.txt)", "All files (*.*)"),
        )
        if not path:
            return jsonify({"success": False, "cancelled": True})
        return jsonify({"success": True, "path": path})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/sync_cloud", methods=["POST"])
def sync_cloud_endpoint():
    from core.history_tracker import sync_tracker_to_cloud
    res = sync_tracker_to_cloud(log_callback=downloader.log)
    return jsonify(res)


@app.route("/api/check_update")
def check_update_endpoint():
    from core.updater import check_for_app_updates
    res = check_for_app_updates()
    return jsonify(res)


@app.route("/api/update_status")
def update_status_endpoint():
    from core.updater import get_update_status
    return jsonify(get_update_status())


@app.route("/api/pick_update_zip", methods=["POST"])
def pick_update_zip_endpoint():
    """Open a native file picker for a local update ZIP (dev/testing convenience)."""
    if sys.platform != "win32":
        return jsonify({"success": False, "error": "Local ZIP picker is currently supported on Windows only."}), 400
    try:
        path = _native_pick(
            "Select StreamVault Pro update ZIP",
            tk_filetypes=[("ZIP files", "*.zip"), ("All files", "*.*")],
            webview_filetypes=("ZIP files (*.zip)", "All files (*.*)"),
        )
        if not path:
            return jsonify({"success": False, "cancelled": True})
        return jsonify({"success": True, "path": path})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/apply_update", methods=["POST"])
def apply_update_endpoint():
    data = request.get_json() or {}
    download_url = (data.get("download_url") or data.get("local_path") or "").strip()
    if not download_url:
        return jsonify({"success": False, "error": "No update package selected."}), 400
    from core.updater import download_and_apply_update, get_update_status
    status = get_update_status()
    if status.get("active"):
        return jsonify({"success": False, "error": "An update is already in progress.", "status": status}), 409
    t = threading.Thread(target=download_and_apply_update, kwargs={"download_url": download_url, "log_callback": downloader.log}, daemon=True)
    t.start()
    return jsonify({"success": True, "started": True, "message": "Update started."})


@app.route("/api/apply_latest", methods=["POST"])
def apply_latest_endpoint():
    """One-click: find the newest GitHub release, download it, and apply in place."""
    from core.updater import check_for_app_updates, download_and_apply_update, get_update_status

    status = get_update_status()
    if status.get("active"):
        return jsonify({"success": False, "error": "An update is already in progress.", "status": status}), 409

    info = check_for_app_updates()
    download_url = str(info.get("download_url") or "")
    if not download_url.startswith(("http://", "https://")):
        return jsonify({
            "success": False,
            "error": info.get("error") or "No downloadable release asset was found.",
        }), 502

    t = threading.Thread(target=download_and_apply_update, kwargs={"download_url": download_url, "log_callback": downloader.log}, daemon=True)
    t.start()
    return jsonify({"success": True, "started": True, "latest_version": info.get("latest_version", ""), "message": "Update started."})


@app.route("/api/update_engine", methods=["POST"])
def update_engine_endpoint():
    from core.updater import update_extractor_engine
    res = update_extractor_engine(log_callback=downloader.log)
    return jsonify(res)


if __name__ == "__main__":
    import sys
    import threading
    import time
    import socket
    import webbrowser

    def _find_free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def _focus_existing_window(title: str) -> bool:
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = user32.FindWindowW(None, title)
            if hwnd:
                if user32.IsIconic(hwnd):
                    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
                return True
        except Exception:
            pass
        return False

    port = 5000
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", port))
    except OSError:
        try:
            import urllib.request
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=0.5) as r:
                if r.status == 200:
                    if not _focus_existing_window(f"{APP_NAME}"):
                        webbrowser.open(f"http://127.0.0.1:{port}")
                    sys.exit(0)
        except Exception:
            pass
        port = _find_free_port()

    # Suppress werkzeug logging for desktop cleanliness
    import logging
    log = logging.getLogger("werkzeug")
    log.setLevel(logging.ERROR)

    server_thread = threading.Thread(
        target=lambda: app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True),
        daemon=True,
    )
    server_thread.start()

    # Ensure Flask server is fully initialized and responding before creating window
    import urllib.request
    for _ in range(50):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=0.3) as r:
                if r.status == 200:
                    break
        except Exception:
            time.sleep(0.05)

    # Prefer Native Desktop Window
    use_browser = "--browser" in sys.argv
    opened_native = False

    if not use_browser:
        try:
            import webview

            window = webview.create_window(
                title=f"{APP_NAME}",
                url=f"http://127.0.0.1:{port}",
                width=1240,
                height=840,
                min_size=(960, 600),
                background_color="#FFFFFF",
            )
            opened_native = True
            globals()["_webview_window"] = window
            try:
                webview.start(gui="edgechromium")
            except Exception:
                webview.start()
            sys.exit(0)
        except Exception as e:
            print(f"[StreamVault Pro] Native window unavailable ({e}), falling back to browser.")

    if not opened_native:
        time.sleep(0.5)
        webbrowser.open(f"http://127.0.0.1:{port}")
        server_thread.join()
