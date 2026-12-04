# Security

Please report security problems privately, following the Zevonix security policy:
https://zevonix.cloud/legal/security/

Don't open a public GitHub issue for a security vulnerability.

## How the app handles secrets

- Passwords are entered in the app and passed to FreeRDP through a private pipe
  (`/args-from:fd`), so they never appear on the command line, in the environment, or in logs.
- The RD Gateway access token from the `.rdp` file is handled the same way.
- **Remember me** stores the password in your desktop's keyring (GNOME Keyring or KWallet),
  only after a successful connection.
- The app sends no data to Zevonix or anyone else. It only starts FreeRDP, which connects to the
  gateway and computer named in the `.rdp` file. The optional update check (on by default, can be
  turned off in the About window) asks GitHub for the latest version number once a day.
- Session logs in `~/.cache/zevonix-remote/` are readable only by you and have passwords and
  tokens replaced with `<hidden>`.
- With **Warn me**, server certificates that can't be verified, or that changed since last time,
  are shown in a warning before connecting.
- `.rdp` files from the portal contain a short-lived access token. Treat them as secrets: don't
  commit or share them.
