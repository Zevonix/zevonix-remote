# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Recent connections (plain JSON, no secrets) and saved passwords (system keyring)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

SERVICE = "zevonix-remote"


def sandboxed() -> bool:
    """True in a snap or a Flatpak: the store updates the app and its package sets up the
    menu entry and .rdp association, so the app's own update check and setup are skipped."""
    return "SNAP" in os.environ or "FLATPAK_ID" in os.environ


SNAP_NAME = "zevonix-remote"


def snap_plug_missing(plug: str) -> bool:
    """True when running as a snap and the given interface isn't connected (snapctl exits 1).
    Store installs connect some interfaces only when the user runs `snap connect`."""
    if "SNAP" not in os.environ:
        return False
    try:
        return subprocess.run(["snapctl", "is-connected", plug], capture_output=True,
                              timeout=5).returncode == 1
    except (OSError, subprocess.SubprocessError):
        return False


def snap_connect_command(plug: str) -> str:
    return f"sudo snap connect {SNAP_NAME}:{plug}"


def user_home() -> Path:
    """The user's real home folder. In a snap, Path.home() is a private folder under ~/snap,
    but the user's Downloads and the folders they want to share live in the real one."""
    return Path(os.environ.get("SNAP_REAL_HOME") or Path.home())

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "zevonix-remote"
RECENT = CONFIG / "recent.json"


def load_recent() -> list[dict]:
    try:
        data = json.loads(RECENT.read_text())
        return [d for d in data if isinstance(d, dict) and d.get("computer")]
    except (OSError, ValueError):
        return []


def add_recent(computer: str, username: str) -> None:
    items = [d for d in load_recent() if d["computer"].lower() != computer.lower()]
    items.insert(0, {"computer": computer, "username": username})
    CONFIG.mkdir(parents=True, exist_ok=True)
    RECENT.write_text(json.dumps(items[:10], indent=1))


def recent_user(computer: str) -> str:
    for d in load_recent():
        if d["computer"].lower() == computer.lower():
            return d.get("username", "")
    return ""


def _keyring():
    """The `keyring` package, or in the Flatpak, which doesn't ship it, a small Secret Service
    client that stores items the same way."""
    try:
        import keyring
        return keyring
    except ImportError:
        from . import secretservice
        return secretservice


def _key(computer: str, username: str) -> str:
    return f"{username.lower()}@{computer.lower()}"


def get_password(computer: str, username: str) -> str:
    try:
        return _keyring().get_password(SERVICE, _key(computer, username)) or ""
    except Exception:
        return ""


def set_password(computer: str, username: str, password: str) -> bool:
    try:
        _keyring().set_password(SERVICE, _key(computer, username), password)
        return True
    except Exception:
        return False


def delete_password(computer: str, username: str) -> None:
    try:
        _keyring().delete_password(SERVICE, _key(computer, username))
    except Exception:
        pass


# ---------------------------------------------------------------------------
# App settings (plain JSON, no secrets)
# ---------------------------------------------------------------------------

SETTINGS = CONFIG / "settings.json"


def _load_settings() -> dict:
    try:
        data = json.loads(SETTINGS.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def get_setting(key: str, default=None):
    return _load_settings().get(key, default)


def set_setting(key: str, value) -> None:
    data = _load_settings()
    data[key] = value
    try:
        CONFIG.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1))
        tmp.replace(SETTINGS)
    except OSError:
        pass
