# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Once-a-day check for a newer release on GitHub. Can be turned off in the About window.

Only an HTTPS request for the latest release's version number is made; nothing about the
user, their connections or their computer is sent. Snap and Flatpak installs skip it: their stores update them.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from typing import Callable

from . import __version__, store

RELEASES_API = "https://api.github.com/repos/Zevonix/zevonix-remote/releases/latest"
RELEASES_PAGE = "https://github.com/Zevonix/zevonix-remote/releases/latest"
INTERVAL = 24 * 3600


def _ver(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def is_newer(latest: str, current: str = __version__) -> bool:
    return bool(latest) and _ver(latest) > _ver(current)


def enabled() -> bool:
    return not store.sandboxed() and bool(store.get_setting("check_updates", True))


def set_enabled(on: bool) -> None:
    store.set_setting("check_updates", bool(on))


def cached() -> tuple[str, str]:
    """(latest version, page URL) from the last check, if it is newer than this version."""
    latest = store.get_setting("latest_version", "")
    return (latest, store.get_setting("latest_url", RELEASES_PAGE)) if is_newer(latest) else ("", "")


def check_async(on_result: Callable[[str, str], None]) -> None:
    """Call on_result(version, url) from a worker thread if a newer release exists."""
    if not enabled():
        return
    if time.time() - float(store.get_setting("last_update_check", 0)) < INTERVAL:
        latest, url = cached()
        if latest:
            on_result(latest, url)
        return

    def work():
        try:
            req = urllib.request.Request(RELEASES_API, headers={
                "Accept": "application/vnd.github+json", "User-Agent": f"zevonix-remote/{__version__}"})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.load(resp)
            tag = str(data.get("tag_name", "")).lstrip("v")
            url = str(data.get("html_url") or RELEASES_PAGE)
        except Exception:
            return  # offline or rate-limited: try again next time
        store.set_setting("last_update_check", time.time())
        store.set_setting("latest_version", tag)
        store.set_setting("latest_url", url)
        if is_newer(tag):
            on_result(tag, url)

    threading.Thread(target=work, daemon=True).start()
