# Zevonix Remote Connection

A Windows-style Remote Desktop Connection for Linux, from [Zevonix Cloud](https://zevonix.cloud).
It opens `.rdp` files from the Zevonix portal (RD Gateway + access token) and works like the
Windows client: the same dialog with Show Options tabs, a credential prompt, and a connecting
window. [FreeRDP 3](https://www.freerdp.com) does the actual remote desktop session.

## Install (Ubuntu)

```
sudo apt install freerdp3-x11 python3-pyside6.qtwidgets python3-keyring xdotool
git clone https://github.com/zevonixit/zevonix-remote.git
cd zevonix-remote
./zvxremote.sh --register
```

`--register` adds **Zevonix Remote Connection** to the app menu and makes it the default app for
`.rdp` files. It also adds a per-user copy of FreeRDP's `xfreerdp` launcher without its
`StartupWMClass` line, so the dock shows the remote session as Zevonix Remote Connection rather
than "xfreerdp" (FreeRDP always names its window instance `xfreerdp`). `--unregister` removes it. Keep the folder where you cloned it: the menu entry runs the app from there.

`xdotool` lets the app see when the session window opens. Without it, the "Connecting" window
closes after 20 seconds.

## Use

```
./zvxremote.sh FILE.rdp          # connect straight away, like double-clicking in Windows
./zvxremote.sh --edit FILE.rdp   # open the dialog with the file's settings first
./zvxremote.sh                   # empty dialog with recent computers
./zvxremote.sh --dry-run FILE.rdp   # show the FreeRDP arguments, secrets hidden
./zvxremote.sh --register        # add to the app menu and make it the .rdp handler
./zvxremote.sh --unregister
```

## How it behaves

- **Portal tokens expire after about 5 minutes.** The app reads the token's expiry. If the file
  has expired, it tells you so and offers **Wait for download**: get a new file from the portal
  and it connects as soon as the file appears in `~/Downloads`.
- **Passwords** are asked for in the app. **Remember me** saves the password in the system keyring
  (GNOME Keyring / KWallet), only after a connection succeeds. A wrong password asks again.
- **Signed files are never changed.** Settings you change in the dialog are passed to FreeRDP for
  that connection. Save As writes a separate, unsigned copy (UTF-16, like mstsc).
- **Secrets stay out of the process list.** All FreeRDP arguments, including the password and
  token, are passed through a pipe (`/args-from:fd`).
- FreeRDP errors are shown as plain messages (expired token, wrong password, computer not found,
  account locked, and so on), with the raw log under **Show Details**.

## Mapping from .rdp settings

| Dialog / .rdp key | FreeRDP |
|---|---|
| full address, username (`DOMAIN\user` or `user@domain`) | `/v:`, `/u:`, `/d:` |
| gatewayhostname, gatewayusagemethod, gatewayaccesstoken | `/gateway:g:…,type:http,access-token:…` |
| screen mode id, desktopwidth/height, use multimon | `/f`, `/size:`, `/multimon` |
| displayconnectionbar | `/floatbar` (fullscreen) |
| dynamic resolution, smart sizing, session bpp | `+dynamic-resolution`, `/smart-sizing`, `/bpp:` |
| audiomode, audiocapturemode | `/sound /audio-mode:`, `/microphone` |
| clipboard, printers, smart cards, drives | `+clipboard`, `/printer`, `/smartcard`, `/drive:Home,~` |
| connection type, autoreconnection enabled | `/network:`, `+auto-reconnect` |
| authentication level 0 / 2 / 1-3 | `/cert:ignore` / `/cert:tofu` / `/cert:deny` |

## Troubleshooting

Each connection writes a log to `~/.cache/zevonix-remote/` (passwords and tokens hidden). To
find FreeRDP options that work with a server, run `python3 tools/diagnose.py [FILE.rdp]`: it asks
for the password once and tries several option sets.

## Tests

```
python3 -m unittest discover -s tests -t .
```

## Not done yet

- A full successful login has not been tested: every test used an expired token.
- "Warn me" for server certificates uses trust-on-first-use instead of a dialog.
- Drive redirection shares only your home folder.
- Linux (X11/XWayland) only.

## Privacy and security

The app sends no data to Zevonix or anyone else. It only starts FreeRDP, which connects to the
gateway and computer named in your `.rdp` file. See [SECURITY.md](SECURITY.md) for how passwords
and tokens are handled, and how to report a vulnerability.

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
