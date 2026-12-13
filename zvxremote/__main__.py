# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Entry point: ``python3 -m zvxremote [--edit] [FILE.rdp]``."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__


# Qt names the window class (WM_CLASS) after argv[0]; it must match StartupWMClass in the
# .desktop file so the dock shows this app's name and icon instead of "__main__.py".
QT_ARGV = ["zevonix-remote"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="zvxremote", description="Windows-style Remote Desktop Connection for .rdp files")
    p.add_argument("file", nargs="?", help=".rdp file to connect to")
    p.add_argument("--edit", action="store_true", help="open the settings dialog instead of connecting right away")
    p.add_argument("--dry-run", action="store_true", help="print the FreeRDP arguments (secrets hidden) and exit")
    p.add_argument("--info", action="store_true", help="print the file's settings (secrets hidden) and exit")
    p.add_argument("--register", action="store_true", help="add to the app menu and make it the .rdp handler")
    p.add_argument("--unregister", action="store_true", help="undo --register")
    p.add_argument("--version", action="version", version=__version__)
    a = p.parse_args(argv)

    if a.register or a.unregister:
        from .register import register, unregister
        (register if a.register else unregister)()
        return 0

    from .rdpfile import RdpError, RdpFile
    rdp = None
    if a.file:
        try:
            rdp = RdpFile.load(a.file)
        except (OSError, RdpError) as e:
            if a.dry_run or a.info:
                print(f"zvxremote: {e}", file=sys.stderr)
                return 1
            return _gui_error(f"Couldn't open {a.file}:\n\n{e}")

    if a.info or a.dry_run:
        if not rdp:
            p.error("--info and --dry-run need a FILE")
        if a.info:
            print(rdp.redacted())
        else:
            from .freerdp import Credentials, build_args
            from .gui import describe_token
            try:
                print("\n".join(build_args(rdp, Credentials(rdp.get("username"), "x"), for_display=True)))
            except RdpError as e:
                print(f"zvxremote: {e}", file=sys.stderr)
                return 1
            msg, _ = describe_token(rdp)
            if msg:
                print(f"# {msg}", file=sys.stderr)
        return 0

    from .register import ensure_user_integration
    ensure_user_integration(__version__)

    from PySide6.QtWidgets import QApplication
    from .gui import Controller, app_icon, apply_style
    app = QApplication(QT_ARGV)
    app.setApplicationName("Zevonix Remote Connection")
    app.setDesktopFileName(os.environ.get("FLATPAK_ID", "zevonix-remote"))
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    apply_style(app)
    _controller = Controller(app, rdp, a.edit)  # noqa: F841 (keep a reference)
    return app.exec()


def _gui_error(text: str) -> int:
    from PySide6.QtWidgets import QApplication, QMessageBox
    from .gui import apply_style
    app = QApplication(QT_ARGV)
    apply_style(app)
    QMessageBox.critical(None, "Zevonix Remote Connection", text)
    return 1


if __name__ == "__main__":
    sys.exit(main())
