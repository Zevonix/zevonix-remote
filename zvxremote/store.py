# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Recent connections (plain JSON, no secrets) and saved passwords (system keyring)."""

from __future__ import annotations

import json
import os
from pathlib import Path

SERVICE = "zevonix-remote"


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


def _key(computer: str, username: str) -> str:
    return f"{username.lower()}@{computer.lower()}"


def get_password(computer: str, username: str) -> str:
    try:
        import keyring
        return keyring.get_password(SERVICE, _key(computer, username)) or ""
    except Exception:
        return ""


def set_password(computer: str, username: str, password: str) -> bool:
    try:
        import keyring
        keyring.set_password(SERVICE, _key(computer, username), password)
        return True
    except Exception:
        return False


def delete_password(computer: str, username: str) -> None:
    try:
        import keyring
        keyring.delete_password(SERVICE, _key(computer, username))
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
