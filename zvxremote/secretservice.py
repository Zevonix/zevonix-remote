# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""A small Secret Service client (GNOME Keyring, KWallet) over D-Bus, used when the `keyring`
package is not available, as in the Flatpak. It needs only `jeepney` (pure Python).

Items use the same attributes as keyring's SecretService backend, so either can read what the
other saved. The secret travels over the local session bus with the "plain" algorithm, as it
does for libsecret clients on the same bus.
"""

from __future__ import annotations

from jeepney import DBusAddress, MatchRule, new_method_call
from jeepney.io.blocking import open_dbus_connection

BUS = "org.freedesktop.secrets"
SERVICE = DBusAddress("/org/freedesktop/secrets", bus_name=BUS, interface="org.freedesktop.Secret.Service")
DEFAULT = "/org/freedesktop/secrets/aliases/default"
APP_ID = "Python keyring library"
TIMEOUT = 5
PROMPT_TIMEOUT = 120  # the user may need to type their keyring password


class _Client:
    def __init__(self):
        self.conn = open_dbus_connection(bus="SESSION")
        _, self.session = self._call(SERVICE, "OpenSession", "sv", ("plain", ("s", "")))

    def close(self):
        self.conn.close()

    def _call(self, addr, method, sig=None, body=()):
        reply = self.conn.send_and_get_reply(new_method_call(addr, method, sig, body), timeout=TIMEOUT)
        if reply.header.message_type.name == "error":
            raise OSError(f"{method}: {reply.body[0] if reply.body else 'D-Bus error'}")
        return reply.body

    def _prompt(self, path: str) -> None:
        if path == "/":
            return
        prompt = DBusAddress(path, bus_name=BUS, interface="org.freedesktop.Secret.Prompt")
        rule = MatchRule(type="signal", interface=prompt.interface, member="Completed", path=path)
        self._call(DBusAddress("/org/freedesktop/DBus", bus_name="org.freedesktop.DBus",
                               interface="org.freedesktop.DBus"), "AddMatch", "s", (rule.serialise(),))
        with self.conn.filter(rule) as queue:
            self._call(prompt, "Prompt", "s", ("",))
            dismissed, _ = self.conn.recv_until_filtered(queue, timeout=PROMPT_TIMEOUT).body
        if dismissed:
            raise OSError("The keyring stayed locked.")

    def _unlock(self, paths: list[str]) -> None:
        if paths:
            _, prompt = self._call(SERVICE, "Unlock", "ao", (paths,))
            self._prompt(prompt)

    def search(self, attrs: dict) -> list[str]:
        unlocked, locked = self._call(SERVICE, "SearchItems", "a{ss}", (attrs,))
        self._unlock(locked)
        return list(unlocked) + list(locked)

    def get(self, attrs: dict) -> str | None:
        items = self.search(attrs)
        if not items:
            return None
        (secrets,) = self._call(SERVICE, "GetSecrets", "aoo", (items[:1], self.session))
        _, _, value, _ = secrets[items[0]]
        return bytes(value).decode("utf-8")

    def create(self, label: str, attrs: dict, secret: str) -> None:
        self._unlock([DEFAULT])
        coll = DBusAddress(DEFAULT, bus_name=BUS, interface="org.freedesktop.Secret.Collection")
        props = {"org.freedesktop.Secret.Item.Label": ("s", label),
                 "org.freedesktop.Secret.Item.Attributes": ("a{ss}", attrs)}
        value = (self.session, b"", secret.encode("utf-8"), "text/plain; charset=utf8")
        _, prompt = self._call(coll, "CreateItem", "a{sv}(oayays)b", (props, value, True))
        self._prompt(prompt)

    def delete(self, attrs: dict) -> None:
        for path in self.search(attrs):
            item = DBusAddress(path, bus_name=BUS, interface="org.freedesktop.Secret.Item")
            (prompt,) = self._call(item, "Delete")
            self._prompt(prompt)


def _attrs(service: str, username: str) -> dict:
    return {"username": username, "service": service}


def _with_client(fn):
    client = _Client()
    try:
        return fn(client)
    finally:
        client.close()


def get_password(service: str, username: str) -> str | None:
    return _with_client(lambda c: c.get(_attrs(service, username)))


def set_password(service: str, username: str, password: str) -> None:
    attrs = {**_attrs(service, username), "application": APP_ID}
    _with_client(lambda c: c.create(f"Password for '{username}' on '{service}'", attrs, password))


def delete_password(service: str, username: str) -> None:
    _with_client(lambda c: c.delete(_attrs(service, username)))
