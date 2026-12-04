# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Turn an RdpFile + credentials into a running FreeRDP 3 session.

Arguments (including the password and gateway token) are written to a pipe and
read by FreeRDP with ``/args-from:fd:N``, so they never appear in ``ps`` or in
the environment.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .rdpfile import RdpError, RdpFile

CLIENT_NAMES = ["xfreerdp3", "xfreerdp"]
EXTRA_DIRS = ["/usr/bin", "/usr/local/bin", "/snap/bin"]

NETWORK = {1: "modem", 2: "broadband-low", 3: "broadband", 4: "broadband-high", 5: "wan", 6: "lan", 7: "auto"}


@dataclass
class Credentials:
    username: str = ""
    password: str = ""

    def split(self, file_domain: str = "") -> tuple[str, str]:
        """Return (user, domain). Accepts DOMAIN\\user, user@domain or plain user."""
        u = self.username.strip()
        if "\\" in u:
            d, u = u.split("\\", 1)
            return u, d
        return u, ("" if "@" in u else file_domain)


def find_client() -> str:
    """Locate a FreeRDP 3 X11 client."""
    for name in CLIENT_NAMES:
        candidates = [shutil.which(name)] + [str(Path(d) / name) for d in EXTRA_DIRS]
        for path in candidates:
            if path and os.access(path, os.X_OK) and _major_version(path) >= 3:
                return path
    raise RdpError(
        "FreeRDP 3 is not installed.\n\nInstall it with:\n"
        "  Ubuntu/Debian: sudo apt install freerdp3-x11\n"
        "  Fedora: sudo dnf install freerdp"
    )


def _major_version(path: str) -> int:
    try:
        out = subprocess.run([path, "/version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0
    m = re.search(r"version (\d+)\.", out)
    return int(m.group(1)) if m else 0


def _clean(value: str, what: str) -> str:
    if any(c in value for c in "\r\n\0"):
        raise RdpError(f"The {what} contains invalid characters.")
    return value


def build_args(rdp: RdpFile, creds: Credentials, wm_class: str = "", for_display: bool = False) -> list[str]:
    """Map .rdp settings to FreeRDP 3 arguments, one argument per item."""
    addr = rdp.address
    if not addr:
        raise RdpError("No computer name was specified.")
    args = [f"/v:{_clean(addr, 'computer name')}"]

    user, domain = creds.split(rdp.get("domain", ""))
    if user:
        args.append(f"/u:{_clean(user, 'user name')}")
    if domain:
        args.append(f"/d:{_clean(domain, 'domain')}")
    if creds.password:
        args.append("/p:<hidden>" if for_display else f"/p:{_clean(creds.password, 'password')}")

    # --- RD Gateway ---
    gw = rdp.get("gatewayhostname")
    method = rdp.get_int("gatewayusagemethod")
    if gw and method not in (0, 4):
        opts = [f"g:{_clean(gw, 'gateway name')}", "type:http"]
        if method == 2:
            opts.append("usage-method:detect")
        token = rdp.get("gatewayaccesstoken", "")
        if token:
            if "," in token:
                raise RdpError("The gateway access token has an unsupported format.")
            opts.append("access-token:<hidden>" if for_display else f"access-token:{_clean(token, 'gateway token')}")
        elif user:
            # "Use my RD Gateway credentials for the remote computer" (the mstsc default).
            if "," in creds.password or "," in user:
                raise RdpError("Gateway sign-in with a comma in the user name or password is not supported.")
            opts.append(f"u:{user}")
            if domain:
                opts.append(f"d:{domain}")
            if creds.password:
                opts.append("p:<hidden>" if for_display else f"p:{creds.password}")
        args.append("/gateway:" + ",".join(opts))

    # --- Display ---
    fullscreen = rdp.get_int("screen mode id") == 2
    if fullscreen:
        args.append("/f")
        if rdp.get_int("use multimon") == 1:
            args.append("/multimon")
        if rdp.get_int("displayconnectionbar") == 1:
            args.append("/floatbar:sticky:off,default:visible,show:fullscreen")
    else:
        w, h = rdp.get_int("desktopwidth"), rdp.get_int("desktopheight")
        if w > 0 and h > 0:
            args.append(f"/size:{w}x{h}")
    if rdp.get_int("smart sizing") == 1:
        args.append("/smart-sizing")
    elif rdp.get_int("dynamic resolution") == 1:
        args.append("+dynamic-resolution")
    bpp = rdp.get_int("session bpp")
    if bpp in (8, 15, 16, 24, 32):
        args.append(f"/bpp:{bpp}")

    # --- Local resources ---
    audio = rdp.get_int("audiomode")
    if audio == 0:
        args += ["/sound", "/audio-mode:0"]
    elif audio == 1:
        args.append("/audio-mode:1")
    else:
        args.append("/audio-mode:2")
    if rdp.get_int("audiocapturemode") == 1:
        args.append("/microphone")
    args.append("+clipboard" if rdp.get_int("redirectclipboard") == 1 else "-clipboard")
    if rdp.get_int("redirectprinters") == 1:
        args.append("/printer")
    if rdp.get_int("redirectsmartcards") == 1:
        args.append("/smartcard")
    if rdp.get("drivestoredirect").strip():
        args.append(f"/drive:Home,{Path.home()}")

    # --- Experience ---
    args.append(f"/network:{NETWORK.get(rdp.get_int('connection type'), 'auto')}")
    if rdp.get_int("autoreconnection enabled") == 1:
        args.append("+auto-reconnect")

    # --- Server authentication ---
    level = rdp.get_int("authentication level")
    args.append({0: "/cert:ignore", 2: "/cert:tofu"}.get(level, "/cert:deny"))

    args.append(f"/t:{rdp.computer} - Zevonix Remote Connection")
    if wm_class:
        args.append(f"/wm-class:{wm_class}")
    return args


# ---------------------------------------------------------------------------
# Error classification
# ---------------------------------------------------------------------------

@dataclass
class Outcome:
    kind: str  # "ok", "auth" (re-ask password), "token", "error"
    title: str = ""
    message: str = ""


_PATTERNS: list[tuple[str, str, str, str]] = [
    # (regex, kind, title, message)
    (r"E_PROXY_COOKIE|E_PROXY_TS_CONNECTFAILED.*cookie|E_PROXY_NAP_ACCESSDENIED",
     "token", "Gateway access denied",
     "The RD Gateway rejected this connection file's access token.\n\n"
     "The token has probably expired. Download a new connection file from the portal and open it right away."),
    (r"E_PROXY_INTERNALERROR|E_PROXY_RAP_ACCESSDENIED|E_PROXY_UNAUTHORIZED|HTTP status code 40[13]",
     "error", "Gateway access denied",
     "The RD Gateway refused the connection. Your account may not be allowed to reach this computer."),
    (r"PASSWORD_EXPIRED|PASSWORD_MUST_CHANGE|STATUS_PASSWORD_EXPIRED",
     "error", "Password expired", "Your password has expired. Change it before connecting."),
    (r"ACCOUNT_LOCKED_OUT|STATUS_ACCOUNT_LOCKED",
     "error", "Account locked", "Your account is locked out. Contact your administrator."),
    (r"ACCOUNT_DISABLED|STATUS_ACCOUNT_DISABLED",
     "error", "Account disabled", "Your account is disabled. Contact your administrator."),
    (r"LOGON_FAILURE|STATUS_LOGON_FAILURE|ERRCONNECT_AUTHENTICATION_FAILED|STATUS_WRONG_PASSWORD|SEC_E_LOGON_DENIED",
     "auth", "The logon attempt failed", "The user name or password is incorrect."),
    (r"CERTIFICATE HAS CHANGED|certificate .*changed|ERRCONNECT_TLS_CONNECT_FAILED",
     "error", "Server identity could not be verified",
     "The remote computer's certificate is different from the one seen before, or could not be verified. "
     "The connection was stopped to protect you."),
    (r"getaddrinfo.*failed|ERRCONNECT_DNS_NAME_NOT_FOUND|Name or service not known",
     "error", "Computer not found",
     "Remote Desktop can't find the computer. Check the computer name and your network connection."),
    (r"ERRINFO_DISCONNECTED_BY_OTHERCONNECTION|ERRINFO_CONNECTION_REPLACED",
     "error", "Disconnected", "Your session ended because another user connected to the remote computer."),
    (r"ERRINFO_IDLE_TIMEOUT", "error", "Disconnected", "The session was disconnected because it was idle."),
    (r"ERRINFO_LOGON_TIMEOUT", "error", "Disconnected", "The session's logon time limit was reached."),
    (r"ERRINFO_SERVER_INSUFFICIENT_PRIVILEGES|ERRCONNECT_INSUFFICIENT_PRIVILEGES",
     "error", "Access denied", "This user account isn't allowed to sign in remotely."),
    (r"ERRCONNECT_CONNECT_FAILED|ERRCONNECT_CONNECT_TRANSPORT_FAILED|Connection refused|ERRCONNECT_CONNECT_CANCELLED|transport_connect.*failed",
     "error", "Can't connect",
     "Remote Desktop can't connect to the remote computer. Make sure it is turned on and reachable, "
     "and that the gateway is available."),
]

_NORMAL_END = re.compile(r"ERRINFO_LOGOFF_BY_USER|ERRINFO_RPC_INITIATED_(DISCONNECT|LOGOFF)|DISCONNECT_BY_USER")


def classify(log: str, exit_code: int, connected: bool) -> Outcome:
    for rx, kind, title, msg in _PATTERNS:
        if re.search(rx, log, re.IGNORECASE):
            # A failure seen after the window opened that isn't auth/token is a mid-session drop.
            return Outcome(kind, title, msg)
    if _NORMAL_END.search(log) or exit_code in (0, 12) or (connected and exit_code in (1, 2, 11)):
        return Outcome("ok")
    if exit_code < 0:  # killed by us (Cancel)
        return Outcome("ok")
    return Outcome("error", "Remote Desktop Connection",
                   f"The connection ended unexpectedly (FreeRDP exit code {exit_code}).")


# ---------------------------------------------------------------------------
# Running a session
# ---------------------------------------------------------------------------

class Session:
    """Runs FreeRDP in the background. Callbacks are called from worker threads."""

    def __init__(self, client: str, args: list[str],
                 on_log: Callable[[str], None],
                 on_window: Callable[[], None],
                 on_exit: Callable[[int, str, bool], None]):
        self.client, self.args = client, args
        self.on_log, self.on_window, self.on_exit = on_log, on_window, on_exit
        self.wm_class = next((a.split(":", 1)[1] for a in args if a.startswith("/wm-class:")), "")
        self.proc: subprocess.Popen | None = None
        self.connected = False
        self._log: list[str] = []
        self._cancelled = False

    def start(self) -> None:
        r, w = os.pipe()
        try:
            self.proc = subprocess.Popen(
                [self.client, f"/args-from:fd:{r}"],  # must be the only argument
                pass_fds=(r,), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
            )
        finally:
            os.close(r)
        with os.fdopen(w, "w") as pipe:
            pipe.write("\n".join(self.args + ["/log-level:INFO"]) + "\n")
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._watch_window, daemon=True).start()

    def cancel(self) -> None:
        self._cancelled = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def _read(self) -> None:
        assert self.proc and self.proc.stdout
        for line in self.proc.stdout:
            line = line.rstrip()
            if "scancode" in line or "keycode" in line:
                continue
            self._log.append(line)
            self.on_log(line)
        code = self.proc.wait()
        self.on_exit(-1 if self._cancelled else code, "\n".join(self._log), self.connected)

    def _watch_window(self) -> None:
        """The session is 'up' once FreeRDP's X11 window (tagged with our WM_CLASS) is mapped."""
        if not self.wm_class or not shutil.which("xdotool"):
            return
        while self.proc and self.proc.poll() is None:
            out = subprocess.run(["xdotool", "search", "--onlyvisible", "--classname", self.wm_class],
                                 capture_output=True, text=True).stdout.strip()
            if out:
                self.connected = True
                self.on_window()
                return
            time.sleep(0.4)
