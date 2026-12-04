# Third-party software

Zevonix Remote Connection uses the following software. None of it is included in
this repository: each one is installed separately, normally from your Linux
distribution's packages. If you build a package that bundles any of these, you
must also ship its license text and meet its terms.

| Software | Used for | License | Source |
|---|---|---|---|
| FreeRDP 3 (`xfreerdp`) | The remote desktop session. Run as a separate program. | Apache License 2.0 | https://github.com/FreeRDP/FreeRDP |
| Qt for Python (PySide6) and Qt 6 | The user interface | GNU LGPL v3 (or a commercial Qt license) | https://code.qt.io/cgit/pyside/pyside-setup.git |
| keyring | Saving passwords in the system keyring | MIT | https://github.com/jaraco/keyring |
| Python 3 | Runtime | Python Software Foundation License | https://www.python.org |
| xdotool (optional) | Detecting when the session window opens | BSD 3-Clause | https://github.com/jordansissel/xdotool |

## Notes on the LGPL (Qt / PySide6)

Zevonix Remote Connection loads PySide6 and Qt as separate, unmodified shared
libraries. Users can replace them with their own builds, as the LGPL v3 requires.
A bundled distribution (AppImage, Flatpak, PyInstaller) must keep Qt and PySide6
as replaceable shared libraries, include the LGPL v3 text, and point to their
source code.
