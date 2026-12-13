# Third-party software

Zevonix Remote Connection uses the following software. None of it is included in
this repository or in the `.deb` package: each one is installed separately from
your Linux distribution's packages. The snap package bundles them (FreeRDP and
xdotool from Ubuntu, PySide6/Qt and keyring from PyPI), with their license files.
The Flatpak builds FreeRDP, xdotool and pcsc-lite from their official source releases,
uses Flathub's PySide6 base (built from Qt's source) and jeepney from PyPI, and takes
Python and the other system libraries from the KDE/freedesktop runtime.

| Software | Used for | License | Source |
|---|---|---|---|
| FreeRDP 3 (`xfreerdp`) | The remote desktop session. Run as a separate program. | Apache License 2.0 | https://github.com/FreeRDP/FreeRDP |
| Qt for Python (PySide6) and Qt 6 | The user interface | GNU LGPL v3 (or a commercial Qt license) | https://code.qt.io/cgit/pyside/pyside-setup.git |
| keyring | Saving passwords in the system keyring | MIT | https://github.com/jaraco/keyring |
| jeepney (Flatpak only) | Talking to the system keyring over D-Bus | MIT | https://gitlab.com/takluyver/jeepney |
| pcsc-lite client library (Flatpak only) | Smart card redirection | BSD 3-Clause | https://pcsclite.apdu.fr |
| Python 3 | Runtime | Python Software Foundation License | https://www.python.org |
| xdotool (optional) | Detecting when the session window opens | BSD 3-Clause | https://github.com/jordansissel/xdotool |

## Notes on the LGPL (Qt / PySide6)

Zevonix Remote Connection loads PySide6 and Qt as separate, unmodified shared
libraries. Users can replace them with their own builds, as the LGPL v3 requires.
The snap and the Flatpak keep Qt and PySide6 as separate, unmodified shared libraries from the
official PySide6 wheels (snap) or Flathub's io.qt.PySide.BaseApp (Flatpak), with their
LGPL v3 license text. Their source code is
available from https://code.qt.io and https://download.qt.io/official_releases/QtForPython/.
Any other bundled distribution must do the same.
