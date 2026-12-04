# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Read and write Microsoft .rdp connection files.

A file from the portal is signed (``signature`` / ``signscope``) and carries a
short-lived RD Gateway access token. We never rewrite such a file in place:
changes made in the GUI are applied as FreeRDP arguments, and "Save As" writes a
separate copy.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

SECRET_KEYS = {"gatewayaccesstoken", "signature", "signscope", "password 51", "gatewaypassword"}

# mstsc defaults for keys that are absent from a file.
DEFAULTS = {
    "screen mode id": ("i", "2"),
    "desktopwidth": ("i", "0"),
    "desktopheight": ("i", "0"),
    "session bpp": ("i", "32"),
    "use multimon": ("i", "0"),
    "displayconnectionbar": ("i", "1"),
    "audiomode": ("i", "0"),
    "audiocapturemode": ("i", "0"),
    "redirectclipboard": ("i", "1"),
    "redirectprinters": ("i", "0"),
    "redirectsmartcards": ("i", "0"),
    "drivestoredirect": ("s", ""),
    "connection type": ("i", "7"),
    "autoreconnection enabled": ("i", "1"),
    "authentication level": ("i", "2"),
    "gatewayusagemethod": ("i", "0"),
    "gatewayhostname": ("s", ""),
    "dynamic resolution": ("i", "1"),
    "smart sizing": ("i", "0"),
}


class RdpError(Exception):
    pass


def decode(data: bytes) -> str:
    """Decode UTF-8 / UTF-16 (with or without BOM)."""
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le", "replace")
    if data.startswith(b"\xfe\xff"):
        return data[2:].decode("utf-16-be", "replace")
    if len(data) > 1 and data[1:2] == b"\x00":  # UTF-16 LE without BOM
        return data.decode("utf-16-le", "replace")
    return data.decode("utf-8", "replace")


@dataclass
class RdpFile:
    entries: dict[str, tuple[str, str]] = field(default_factory=dict)  # key -> (type, value)
    path: Path | None = None

    # ---------- parsing ----------
    @classmethod
    def parse(cls, data: bytes, path: Path | None = None) -> "RdpFile":
        f = cls(path=path)
        for line in decode(data).splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(":", 2)
            if len(parts) != 3:
                continue
            key, typ, value = parts[0].strip().lower(), parts[1].strip().lower(), parts[2]
            if not key or typ not in ("s", "i", "b"):
                continue
            f.entries[key] = (typ, value)
        if not f.entries:
            raise RdpError("This doesn't look like a Remote Desktop (.rdp) file.")
        return f

    @classmethod
    def load(cls, path: str | Path) -> "RdpFile":
        p = Path(path).expanduser()
        return cls.parse(p.read_bytes(), p.resolve())

    # ---------- access ----------
    def get(self, key: str, default: str | None = None) -> str:
        key = key.lower()
        if key in self.entries:
            return self.entries[key][1]
        if default is not None:
            return default
        return DEFAULTS.get(key, ("s", ""))[1]

    def get_int(self, key: str, default: int | None = None) -> int:
        raw = self.get(key, None if default is None else str(default)).strip()
        try:
            return int(raw)
        except ValueError:
            if default is not None:
                return default
            return int(DEFAULTS.get(key.lower(), ("i", "0"))[1] or 0)

    def set(self, key: str, value: str | int, typ: str | None = None) -> None:
        key = key.lower()
        if typ is None:
            typ = "i" if isinstance(value, int) else self.entries.get(key, DEFAULTS.get(key, ("s", "")))[0]
        self.entries[key] = (typ, str(value))

    def has(self, key: str) -> bool:
        return key.lower() in self.entries

    def copy(self) -> "RdpFile":
        return RdpFile(dict(self.entries), self.path)

    @property
    def address(self) -> str:
        return self.get("full address") or self.get("alternate full address")

    @property
    def computer(self) -> str:
        """Host name without the port, for display."""
        a = self.address
        if a.startswith("["):
            return a[1:].split("]")[0]
        return a.rsplit(":", 1)[0] if a.count(":") == 1 else a

    @property
    def is_signed(self) -> bool:
        return bool(self.get("signature", ""))

    # ---------- gateway token ----------
    def token_claims(self) -> dict:
        tok = self.get("gatewayaccesstoken", "")
        parts = tok.split(".")
        if len(parts) != 3:
            return {}
        try:
            payload = parts[1] + "=" * (-len(parts[1]) % 4)
            return json.loads(base64.urlsafe_b64decode(payload))
        except (ValueError, json.JSONDecodeError):
            return {}

    def token_expires_at(self) -> float | None:
        exp = self.token_claims().get("exp")
        return float(exp) if isinstance(exp, (int, float)) else None

    def token_seconds_left(self, now: float | None = None) -> float | None:
        exp = self.token_expires_at()
        if exp is None:
            return None
        return exp - (time.time() if now is None else now)

    # ---------- writing ----------
    def to_text(self) -> str:
        return "".join(f"{k}:{t}:{v}\r\n" for k, (t, v) in self.entries.items())

    def save(self, path: str | Path, drop_signature: bool = True) -> None:
        """Write as UTF-16 LE with BOM, like mstsc. Editing invalidates a signature, so drop it."""
        out = self.copy()
        if drop_signature:
            out.entries.pop("signature", None)
            out.entries.pop("signscope", None)
        Path(path).write_bytes(b"\xff\xfe" + out.to_text().encode("utf-16-le"))

    def redacted(self) -> str:
        lines = []
        for k, (t, v) in self.entries.items():
            if k in SECRET_KEYS:
                v = f"<hidden, {len(v)} chars>"
            lines.append(f"{k}:{t}:{v}")
        return "\n".join(lines)
