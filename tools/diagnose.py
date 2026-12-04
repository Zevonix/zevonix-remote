# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Try a connection with several FreeRDP option sets and report which ones work.

Usage (from the project folder):  python3 tools/diagnose.py [FILE.rdp]

Asks for the password once (it is never shown, saved or logged), then waits for a
fresh .rdp download if no file is given. Each option set connects for real; when
the remote desktop window appears it counts as a success and is closed after a
couple of seconds. Results (no secrets) are saved to ~/.cache/zevonix-remote/.
"""

from __future__ import annotations

import getpass
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from zvxremote.freerdp import LOG_DIR, Credentials, Session, build_args, find_client  # noqa: E402
from zvxremote.rdpfile import RdpFile  # noqa: E402
from zvxremote.store import user_home  # noqa: E402

WINDOW_TIMEOUT = 30


def without(args, *prefixes):
    return [a for a in args if not a.startswith(prefixes)]


def variants(base):
    base = without(base, "+auto-reconnect")
    minimal = [a for a in base if a.startswith(("/v:", "/u:", "/d:", "/p:", "/gateway:", "/size:", "/f",
                                                 "/cert:", "/t:", "/wm-class:"))]
    return [
        ("1 app defaults", base),
        ("2 no dynamic resize", without(base, "+dynamic-resolution")),
        ("3 no dynamic resize, no GFX", without(base, "+dynamic-resolution") + ["-gfx"]),
        ("4 #3 + LAN speed instead of auto", without(base, "+dynamic-resolution", "/network:") + ["-gfx", "/network:lan"]),
        ("5 minimal options", minimal),
        ("6 minimal, no GFX", minimal + ["-gfx"]),
        ("7 minimal, 24-bit color, no GFX", minimal + ["-gfx", "/bpp:24"]),
    ]


def wait_for_download(since: float) -> Path:
    dl = user_home() / "Downloads"
    print(f"\nNow download a fresh .rdp file from the portal into {dl} ...")
    while True:
        files = [p for p in dl.glob("*.rdp") if p.stat().st_mtime >= since]
        if files:
            time.sleep(1)
            return max(files, key=lambda p: p.stat().st_mtime)
        time.sleep(0.5)


def run_variant(client, args) -> tuple[str, str]:
    done = threading.Event()
    result = {}
    s = Session(client, args, lambda _l: None, lambda: done.set(),
                lambda code, log, conn: (result.update(code=code, log=log), done.set()))
    s.start()
    done.wait(WINDOW_TIMEOUT)
    if s.connected:
        time.sleep(2.5)
        s.cancel()
        return "WORKS", f"window opened ({s.log_path.name})"
    if not result:
        s.cancel()
        return "TIMEOUT", f"no window after {WINDOW_TIMEOUT}s ({s.log_path.name})"
    errors = [l for l in result["log"].splitlines() if "ERROR" in l or "ERRINFO" in l]
    key = next((e for e in errors if "ERRCONNECT" in e or "ERRINFO" in e), errors[-1] if errors else "")
    key = key.split("] - ", 1)[-1][:160]
    return "FAILED", f"exit {result['code']}: {key} ({s.log_path.name})"


def main() -> int:
    if not shutil.which("xdotool"):
        print("xdotool is needed to detect the window: sudo apt install xdotool")
        return 1
    client = find_client()
    started = time.time()
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    rdp_user = RdpFile.load(path).get("username") if path else ""
    user = rdp_user or input("User name (blank = from the .rdp file): ").strip()
    if user:
        print(f"User: {user}")
    password = getpass.getpass("Password (not shown): ")
    if not path:
        path = wait_for_download(started)
    rdp = RdpFile.load(path)
    user = user or rdp.get("username")
    left = rdp.token_seconds_left()
    print(f"\nUsing {path.name}; gateway access left: {int(left) if left is not None else '?'} s\n")
    if left is not None and left <= 0:
        print("That file has already expired. Download a new one and run this again.")
        return 1

    base = build_args(rdp, Credentials(user, password), wm_class=f"zvxdiag-{int(time.time())}")
    lines = []
    for name, args in variants(base):
        left = rdp.token_seconds_left()
        if left is not None and left < 10:
            lines.append(f"{name:38} SKIPPED  gateway access expired")
            print(lines[-1])
            continue
        status, detail = run_variant(client, args)
        lines.append(f"{name:38} {status:8} {detail}")
        print(lines[-1])
        if any(k in detail for k in ("LOGON_FAILURE", "AUTHENTICATION_FAILED", "WRONG_PASSWORD", "LOGON_DENIED",
                                     "ACCOUNT_LOCKED", "E_PROXY")):
            lines.append("Stopped: sign-in or gateway problem, not a display option. "
                         "Stopping so repeated failed sign-ins can't lock the account.")
            print(lines[-1])
            break
        time.sleep(1)

    report = LOG_DIR / f"diagnose-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    report.write_text(f"file: {path.name}\n" + "\n".join(lines) + "\n")
    report.chmod(0o600)
    print(f"\nSaved results to {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
