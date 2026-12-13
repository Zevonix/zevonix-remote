# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Install Zevonix Remote Connection in the app menu and as the .rdp handler (current user, Linux)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

DESKTOP = "zevonix-remote.desktop"
DATA = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
APPS = DATA / "applications"
MIME = DATA / "mime"
ICONS = DATA / "icons" / "hicolor"
ASSETS = Path(__file__).resolve().parent / "assets"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
MIME_TYPES = ["application/x-rdp", "application/rdp"]

MIME_XML = """<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
  <mime-type type="application/x-rdp">
    <comment>Remote Desktop connection</comment>
    <icon name="application-x-rdp"/>
    <glob pattern="*.rdp"/>
  </mime-type>
</mime-info>
"""


def _exec_line() -> str:
    """Exec= line that runs the zvxremote.sh launcher, quoted per the desktop-entry spec."""
    script = str(Path(__file__).resolve().parent.parent / "zvxremote.sh")
    quoted = '"' + "".join("\\" + c if c in '"`$\\' else c for c in script) + '"'
    # The Exec value is itself a string: backslashes are escaped again, and % is doubled.
    return quoted.replace("\\", "\\\\").replace("%", "%%")


OVERRIDE_MARK = "X-Zevonix-Override=true"


def _freerdp_launchers() -> list[Path]:
    """System .desktop files that claim FreeRDP's windows (StartupWMClass=xfreerdp...)."""
    dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    found = []
    for d in dirs:
        for f in sorted((Path(d) / "applications").glob("*.desktop")):
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            if any(line.strip().lower() in ("startupwmclass=xfreerdp", "startupwmclass=xfreerdp3")
                   for line in text.splitlines()):
                found.append(f)
    return found


def _override_freerdp_launchers() -> None:
    """FreeRDP always names its window instance "xfreerdp", and GNOME matches that against
    StartupWMClass before the window class, so the session shows up as "xfreerdp" instead of
    Zevonix. A per-user copy of FreeRDP's launcher without that line lets our entry match.
    The xfreerdp launcher itself keeps working."""
    for src in _freerdp_launchers():
        dst = APPS / src.name
        if dst.exists() and OVERRIDE_MARK not in dst.read_text(errors="replace"):
            continue  # the user's own file: leave it alone
        lines = [l for l in src.read_text(errors="replace").splitlines()
                 if not l.strip().lower().startswith("startupwmclass=")]
        out, added = [], False
        for l in lines:
            out.append(l)
            if l.strip() == "[Desktop Entry]" and not added:
                out.append(OVERRIDE_MARK)
                added = True
        dst.write_text("\n".join(out) + "\n")


def _remove_freerdp_overrides() -> None:
    for f in APPS.glob("*.desktop"):
        try:
            if OVERRIDE_MARK in f.read_text(errors="replace"):
                f.unlink()
        except OSError:
            pass


def register() -> None:
    APPS.mkdir(parents=True, exist_ok=True)
    # Same icon for the app and for .rdp files (GNOME looks up "application-x-rdp" for that type).
    for size in ICON_SIZES:
        for context, name in (("apps", "zevonix-remote.png"), ("mimetypes", "application-x-rdp.png")):
            d = ICONS / f"{size}x{size}" / context
            d.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ASSETS / f"icon-{size}.png", d / name)
    (ICONS / "scalable" / "apps" / "zevonix-remote.svg").unlink(missing_ok=True)  # old monitor icon
    (APPS / DESKTOP).write_text(f"""[Desktop Entry]
Type=Application
Name=Zevonix Remote Connection
GenericName=Remote Desktop Connection
Comment=Connect to a remote computer or open .rdp files
Exec={_exec_line()} %f
Icon=zevonix-remote
Terminal=false
MimeType={';'.join(MIME_TYPES)};
Categories=Network;RemoteAccess;
StartupWMClass=zevonix-remote
""")
    _override_freerdp_launchers()
    (MIME / "packages").mkdir(parents=True, exist_ok=True)
    (MIME / "packages" / "zevonix-remote.xml").write_text(MIME_XML)
    for cmd in (["update-mime-database", str(MIME)], ["update-desktop-database", str(APPS)],
                ["gtk-update-icon-cache", "-q", "-f", "-t", str(ICONS)]):
        subprocess.run(cmd, capture_output=True)
    for mt in MIME_TYPES:
        r = subprocess.run(["xdg-mime", "default", DESKTOP, mt], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"xdg-mime failed (is xdg-utils installed?): {r.stderr.strip()}")
    print(f"Installed {APPS / DESKTOP}")
    print("Double-clicking an .rdp file now opens it with Zevonix Remote Connection.")


def unregister() -> None:
    for p in (APPS / DESKTOP, MIME / "packages" / "zevonix-remote.xml"):
        p.unlink(missing_ok=True)
    _remove_freerdp_overrides()
    for size in ICON_SIZES:
        (ICONS / f"{size}x{size}" / "apps" / "zevonix-remote.png").unlink(missing_ok=True)
        (ICONS / f"{size}x{size}" / "mimetypes" / "application-x-rdp.png").unlink(missing_ok=True)
    for cmd in (["update-mime-database", str(MIME)], ["update-desktop-database", str(APPS)]):
        subprocess.run(cmd, capture_output=True)
    print("Removed Zevonix Remote Connection file association.")


def ensure_user_integration(version: str) -> None:
    """Per-user setup for packaged installs (.deb), which can't run --register for each user.
    Runs once per version: hides FreeRDP's window claim so the dock shows Zevonix, and makes
    the app the .rdp default only when no default has been chosen yet."""
    from . import store
    if store.sandboxed():
        return  # the snap or Flatpak's own desktop file and confinement handle this
    if store.get_setting("integration_version") == version:
        return
    try:
        APPS.mkdir(parents=True, exist_ok=True)
        _override_freerdp_launchers()
        current = subprocess.run(["xdg-mime", "query", "default", MIME_TYPES[0]],
                                 capture_output=True, text=True, timeout=5).stdout.strip()
        if not current:
            for mt in MIME_TYPES:
                subprocess.run(["xdg-mime", "default", DESKTOP, mt], capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return
    store.set_setting("integration_version", version)
