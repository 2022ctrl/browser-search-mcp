"""
Cross-platform browser data path detection.

Supports: Chrome, Firefox, Edge (Chromium), Brave, Vivaldi
Platforms: Windows, macOS, Linux
"""

import json
import os
import platform
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class BrowserProfile:
    """Represents a browser profile with its data paths."""
    name: str           # e.g. "Chrome", "Firefox"
    profile_dir: str    # Profile directory path
    bookmarks_path: Optional[str] = None   # JSON bookmarks file
    history_path: Optional[str] = None     # SQLite history database


def _get_platform() -> str:
    return platform.system().lower()


def _chrome_base() -> Optional[Path]:
    """Get the Chrome User Data base directory."""
    system = _get_platform()
    if system == "windows":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "User Data"
    elif system == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    else:
        return Path.home() / ".config" / "google-chrome"


def _edge_base() -> Optional[Path]:
    """Get the Edge User Data base directory."""
    system = _get_platform()
    if system == "windows":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Edge" / "User Data"
    elif system == "darwin":
        return Path.home() / "Library" / "Application Support" / "Microsoft Edge"
    else:
        return Path.home() / ".config" / "microsoft-edge"


def _brave_base() -> Optional[Path]:
    """Get the Brave User Data base directory."""
    system = _get_platform()
    if system == "windows":
        return Path(os.environ.get("LOCALAPPDATA", "")) / "BraveSoftware" / "Brave-Browser" / "User Data"
    elif system == "darwin":
        return Path.home() / "Library" / "Application Support" / "BraveSoftware" / "Brave-Browser"
    else:
        return Path.home() / ".config" / "BraveSoftware" / "Brave-Browser"


def _firefox_profiles() -> list[BrowserProfile]:
    """Find Firefox profiles."""
    system = _get_platform()
    if system == "windows":
        base = Path(os.environ.get("APPDATA", "")) / "Mozilla" / "Firefox" / "Profiles"
        profiles_ini = Path(os.environ.get("APPDATA", "")) / "Mozilla" / "Firefox" / "profiles.ini"
    elif system == "darwin":
        base = Path.home() / "Library" / "Application Support" / "Firefox" / "Profiles"
        profiles_ini = Path.home() / "Library" / "Application Support" / "Firefox" / "profiles.ini"
    else:
        base = Path.home() / ".mozilla" / "firefox" / "Profiles"
        profiles_ini = Path.home() / ".mozilla" / "firefox" / "profiles.ini"

    profiles = []

    # Parse profiles.ini for profile directories
    if profiles_ini.exists():
        import configparser
        config = configparser.ConfigParser()
        config.read(profiles_ini)

        for section in config.sections():
            if section.startswith("Profile"):
                path = config.get(section, "Path", fallback=None)
                if not path:
                    continue
                profile_path = Path(path)
                if not profile_path.is_absolute():
                    profile_path = base.parent / profile_path
                if profile_path.exists():
                    name = config.get(section, "Name", fallback="default")
                    is_default = config.get(section, "Default", fallback="0") == "1"
                    label = f"Firefox ({name})" + (" [default]" if is_default else "")
                    profiles.append(BrowserProfile(
                        name=label,
                        profile_dir=str(profile_path),
                        history_path=str(profile_path / "places.sqlite"),
                    ))

    # Fallback: scan the Profiles directory directly
    if not profiles and base.exists():
        for d in sorted(base.iterdir()):
            if d.is_dir() and (d / "places.sqlite").exists():
                profiles.append(BrowserProfile(
                    name=f"Firefox ({d.name})",
                    profile_dir=str(d),
                    history_path=str(d / "places.sqlite"),
                ))

    return profiles


def _chromium_profiles(base: Path, browser_name: str) -> list[BrowserProfile]:
    """Find Chromium-based browser profiles (Chrome, Edge, Brave, etc.)."""
    profiles = []
    if not base.exists():
        return profiles

    # Read Local State to find profile names
    local_state = base / "Local State"
    profile_names = {}
    if local_state.exists():
        try:
            with open(local_state, "r", encoding="utf-8") as f:
                state = json.load(f)
            info = state.get("profile", {}).get("info_cache", {})
            for profile_id, info_data in info.items():
                profile_names[profile_id] = info_data.get("name", profile_id)
        except (json.JSONDecodeError, OSError):
            pass

    # Scan for profile directories
    for d in sorted(base.iterdir()):
        if not d.is_dir():
            continue
        # Profile dirs are "Default", "Profile 1", "Profile 2", etc.
        if d.name == "Default" or d.name.startswith("Profile "):
            history = d / "History"
            bookmarks = d / "Bookmarks"
            if history.exists() or bookmarks.exists():
                display_name = profile_names.get(d.name, d.name)
                label = f"{browser_name} ({display_name})"
                if d.name == "Default":
                    label += " [default]"
                profiles.append(BrowserProfile(
                    name=label,
                    profile_dir=str(d),
                    bookmarks_path=str(bookmarks) if bookmarks.exists() else None,
                    history_path=str(history) if history.exists() else None,
                ))

    return profiles


def list_all_browsers() -> list[BrowserProfile]:
    """Discover all available browser profiles on this system."""
    profiles = []

    # Chromium-based browsers
    for name, base_fn in [("Chrome", _chrome_base), ("Edge", _edge_base), ("Brave", _brave_base)]:
        base = base_fn()
        if base:
            profiles.extend(_chromium_profiles(base, name))

    # Firefox
    profiles.extend(_firefox_profiles())

    return profiles


def read_bookmarks_chromium(bookmarks_path: str) -> list[dict]:
    """Read bookmarks from a Chromium-format Bookmarks JSON file."""
    results = []
    try:
        with open(bookmarks_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return results

    def walk(node: dict, folder: str = ""):
        if node.get("type") == "url":
            results.append({
                "title": node.get("name", ""),
                "url": node.get("url", ""),
                "folder": folder,
                "date_added": node.get("date_added", ""),
            })
        elif node.get("type") == "folder":
            folder_name = f"{folder}/{node.get('name', '')}" if folder else node.get("name", "")
            for child in node.get("children", []):
                walk(child, folder_name)

    roots = data.get("roots", {})
    for root_name, root_node in roots.items():
        if isinstance(root_node, dict):
            walk(root_node, root_name)

    return results


def copy_sqlite_db(db_path: str) -> str:
    """Copy a SQLite database to a temp file (avoids lock issues)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    tmp.close()
    shutil.copy2(db_path, tmp.name)
    return tmp.name


def query_history(db_path: str, query: Optional[str] = None,
                  days: int = 30, limit: int = 50) -> list[dict]:
    """Query browser history from an SQLite History/places database."""
    tmp_path = copy_sqlite_db(db_path)
    results = []
    try:
        conn = sqlite3.connect(tmp_path)
        cursor = conn.cursor()

        # Detect if this is Firefox (places.sqlite) or Chromium (History)
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row[0] for row in cursor.fetchall()}

        if "moz_places" in tables:
            # Firefox
            sql = """
                SELECT p.url, p.title, p.visit_count, p.last_visit_date
                FROM moz_places p
                WHERE p.visit_count > 0
            """
            params = []
            if query:
                sql += " AND (p.url LIKE ? OR p.title LIKE ?)"
                params.extend([f"%{query}%", f"%{query}%"])

            # Firefox stores timestamps in microseconds since Unix epoch
            if days > 0:
                import time
                cutoff = int((time.time() - days * 86400) * 1_000_000)
                sql += " AND p.last_visit_date > ?"
                params.append(cutoff)

            sql += " ORDER BY p.last_visit_date DESC LIMIT ?"
            params.append(limit)

            cursor.execute(sql, params)
            for row in cursor.fetchall():
                url, title, visit_count, last_visit = row
                results.append({
                    "url": url or "",
                    "title": title or "",
                    "visit_count": visit_count or 0,
                })

        elif "urls" in tables:
            # Chromium-based
            sql = """
                SELECT url, title, visit_count, last_visit_time
                FROM urls
                WHERE visit_count > 0
            """
            params = []
            if query:
                sql += " AND (url LIKE ? OR title LIKE ?)"
                params.extend([f"%{query}%", f"%{query}%"])

            # Chromium stores timestamps in microseconds since 1601-01-01
            if days > 0:
                import time
                # Convert: Chromium epoch offset = 11644473600 seconds
                chrome_epoch_offset = 11644473600
                cutoff_us = int((time.time() - days * 86400 + chrome_epoch_offset) * 1_000_000)
                sql += " AND last_visit_time > ?"
                params.append(cutoff_us)

            sql += " ORDER BY last_visit_time DESC LIMIT ?"
            params.append(limit)

            cursor.execute(sql, params)
            for row in cursor.fetchall():
                url, title, visit_count, last_visit = row
                results.append({
                    "url": url or "",
                    "title": title or "",
                    "visit_count": visit_count or 0,
                })

        conn.close()
    finally:
        os.unlink(tmp_path)

    return results
