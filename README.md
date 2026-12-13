# Zevonix Remote Connection

![Zevonix Remote Connection](docs/screenshots/store/banner.png)

A Windows-style Remote Desktop Connection for Linux, from [Zevonix Cloud](https://zevonix.cloud).
It opens `.rdp` files from the Zevonix portal (RD Gateway + access token) and works like the
Windows client: the same dialog with Show Options tabs, a credential prompt, certificate warnings
and a connecting window. [FreeRDP 3](https://www.freerdp.com) does the actual remote desktop session.

## Screenshots

<table>
  <tr>
    <td align="center"><img src="docs/screenshots/main.png" alt="Connection dialog" width="300"><br><sub>Connect</sub></td>
    <td align="center"><img src="docs/screenshots/display.png" alt="Display settings" width="300"><br><sub>Display settings</sub></td>
    <td align="center"><img src="docs/screenshots/resources.png" alt="Local resources" width="300"><br><sub>Local resources</sub></td>
  </tr>
</table>

## Install

### Ubuntu 24.04 or newer (recommended)

Download `zevonix-remote_<version>_all.deb` from the
[latest release](https://github.com/Zevonix/zevonix-remote/releases/latest) and double-click it,
or run:

```
sudo apt install ./zevonix-remote_*_all.deb
```

FreeRDP 3, PySide6 and the other dependencies are installed automatically. Open
**Zevonix Remote Connection** from the app menu, or double-click any `.rdp` file.

### Snap (Ubuntu App Center)

Zevonix Remote Connection is published in the Snap Store as
[`zevonix-remote`](https://snapcraft.io/zevonix-remote). Once the store's name review is
complete it is public in the Ubuntu App Center; until then, the snap is also attached to each
[release](https://github.com/Zevonix/zevonix-remote/releases/latest). Install it from the App
Center, or with:

```
sudo snap install zevonix-remote
```

FreeRDP is bundled inside the snap. To let a snap install save passwords, run once:

```
sudo snap connect zevonix-remote:password-manager-service
```

### Flatpak

For other distributions, the [0.1.1 release](https://github.com/Zevonix/zevonix-remote/releases/tag/v0.1.1)
includes a Flatpak file (`cloud.zevonix.remote`, x86_64). It is not on Flathub. Download
`zevonix-remote_<version>_x86_64.flatpak` and run:

```
flatpak install --user ./zevonix-remote_*_x86_64.flatpak
```

The first install downloads the shared KDE runtime from Flathub. The Flatpak doesn't update itself;
install the newer file to update. To build and install it from a source checkout instead (needs
`flatpak` and `flatpak-builder`):

```
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak-builder --user --install --force-clean --install-deps-from=flathub \
  build-flatpak packaging/flatpak/cloud.zevonix.remote.yml
flatpak run cloud.zevonix.remote
```

FreeRDP, xdotool and the smart card library are built into the Flatpak. Passwords are saved in
GNOME Keyring or KWallet like the other packages.

### From source

```
sudo apt install freerdp3-x11 python3-pyside6.qtwidgets python3-keyring xdotool
git clone https://github.com/Zevonix/zevonix-remote.git
cd zevonix-remote
./zvxremote.sh --register
```

`--register` adds the app to the menu and makes it the default app for `.rdp` files. Keep the
folder where you cloned it: the menu entry runs the app from there. `--unregister` removes it.

## Use

```
zvxremote FILE.rdp            # connect straight away, like double-clicking in Windows
zvxremote --edit FILE.rdp     # open the dialog with the file's settings first
zvxremote                     # empty dialog with recent computers
zvxremote --dry-run FILE.rdp  # show the FreeRDP arguments, secrets hidden
```

(From a source checkout, use `./zvxremote.sh` instead of `zvxremote`.)

## How it behaves

- **Portal tokens expire after about 5 minutes.** The app reads the token's expiry. If the file
  has expired, it tells you so and offers **Wait for download**: get a new file from the portal
  and it connects as soon as the file appears in `~/Downloads`.
- **Passwords** are asked for in the app. **Remember me** saves the password in the system keyring
  (GNOME Keyring / KWallet), only after a connection succeeds. A wrong password asks again.
- **Certificates:** with **Warn me** (Advanced tab), an unverified or changed server certificate
  shows a warning like Windows does; you can trust it once or always.
- **Local resources:** clipboard, printers, smart cards, your home folder, drives you plug in later
  and folders you choose (Local Resources > More...).
- **Signed files are never changed.** Settings you change in the dialog are passed to FreeRDP for
  that connection. Save As writes a separate, unsigned copy (UTF-16, like mstsc).
- **Secrets stay out of the process list.** All FreeRDP arguments, including the password and
  token, are passed through a pipe (`/args-from:fd`).
- **Clear errors:** FreeRDP errors are shown as plain messages (expired token, wrong password,
  computer not found, account locked, and so on), with the log under **Show Details**.
- **Compatibility:** if a server stops the session while setting up the display, the app retries
  once without the graphics pipeline.
- **Dock:** the remote session shows as Zevonix Remote Connection, not "xfreerdp". FreeRDP always
  names its window instance `xfreerdp`, so on first start the app writes a per-user copy of
  FreeRDP's launcher without its `StartupWMClass` line.

## Mapping from .rdp settings

| Dialog / .rdp key | FreeRDP |
|---|---|
| full address, username (`DOMAIN\user` or `user@domain`) | `/v:`, `/u:`, `/d:` |
| gatewayhostname, gatewayusagemethod, gatewayaccesstoken | `/gateway:g:…,type:http,access-token:…` |
| screen mode id, desktopwidth/height, use multimon | `/f`, `/size:`, `/multimon` |
| displayconnectionbar | `/floatbar` (fullscreen) |
| dynamic resolution, smart sizing, session bpp | `+dynamic-resolution`, `/smart-sizing`, `/bpp:` |
| audiomode, audiocapturemode | `/sound /audio-mode:`, `/microphone` |
| redirectclipboard, redirectprinters, redirectsmartcards | `+clipboard`, `/printer`, `/smartcard` |
| drivestoredirect: `*`, `DynamicDrives`, folder paths | `/drive:Home,~`, `/drive:hotplug,*`, `/drive:<name>,<path>` |
| connection type (only when not "detect automatically"), autoreconnection enabled | `/network:`, `+auto-reconnect` |
| authentication level 0 / 2 / 1, 3 | `/cert:ignore` / ask (certificate dialog) / `/cert:deny` |

## Troubleshooting

Each connection writes a log to `~/.cache/zevonix-remote/` (passwords and tokens hidden), and the
error window shows its path. To find FreeRDP options that work with a particular server, run
`python3 tools/diagnose.py [FILE.rdp]` from a source checkout: it asks for the password once and
tries several option sets. It stops after a failed sign-in so the account can't be locked.

## Development

```
python3 -m unittest discover -s tests -t .   # tests
packaging/build-deb.sh                        # builds dist/zevonix-remote_<version>_all.deb
```

To release: bump `__version__` in `zvxremote/__init__.py`, add `docs/release-notes/<version>.md`,
then push a tag `v<version>`. GitHub Actions tests, builds the `.deb` and snap, and creates the
release, and publishes the snap to the Snap Store stable channel (using the repository secret
`SNAPCRAFT_STORE_CREDENTIALS`, a store key limited to this snap). The store listing (description,
screenshots, banner) is edited on snapcraft.io; its images are in `docs/screenshots/store/`.

Known limits: Linux only (X11 or XWayland). The remote session opens in FreeRDP's own window.

## Privacy and security

The app sends no data to Zevonix or anyone else. It connects only to the gateway and computer
named in your `.rdp` file. If update checks are on (About window; not in the snap, which the store
updates), it asks GitHub for the latest version number once a day; nothing about you or your
connections is sent. See [SECURITY.md](SECURITY.md) for how passwords and tokens are handled, and
how to report a vulnerability.

Using Zevonix services is covered by the Zevonix
[Terms of Service](https://zevonix.cloud/legal/terms/),
[Privacy Policy](https://zevonix.cloud/legal/privacy/) and
[Acceptable Use Policy](https://zevonix.cloud/legal/aup/).

## License

The source code is licensed under the [Apache License 2.0](LICENSE). See [NOTICE](NOTICE).

The Zevonix name, logo and icons (everything in `zvxremote/assets/`) are trademarks of Zevonix LLC
and are **not** covered by the Apache License. See [TRADEMARKS.md](TRADEMARKS.md).

Third-party software and its licenses are listed in
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

Not affiliated with Microsoft. Windows and Remote Desktop are trademarks of the Microsoft group
of companies.
