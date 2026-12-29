# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

import base64
import json
import time
import unittest

from zvxremote.freerdp import Credentials, build_args, classify, format_drives, parse_drives
from zvxremote.rdpfile import RdpError, RdpFile


def token(exp: float) -> str:
    def b64(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    return f"{b64({'alg': 'HS256'})}.{b64({'exp': int(exp), 'sub': 'alice'})}.sig"


def portal_file(exp: float) -> bytes:
    return ("username:s:alice\r\n"
            f"gatewayaccesstoken:s:{token(exp)}\r\n"
            "screen mode id:i:1\r\ndesktopheight:i:1050\r\ndesktopwidth:i:1680\r\n"
            "gatewayhostname:s:gateway.example.test\r\nfull address:s:pc01.example.test:3389\r\n"
            "gatewaycredentialssource:i:5\r\ngatewayusagemethod:i:1\r\nauthentication level:i:0\r\n"
            "audiomode:i:2\r\nsignscope:s:Full Address\r\nsignature:s:AQAB==\r\n").encode()


class RdpFileTests(unittest.TestCase):
    def test_parse_and_utf16(self):
        raw = portal_file(time.time() + 300)
        for data in (raw, b"\xff\xfe" + raw.decode().encode("utf-16-le"), raw.decode().encode("utf-16-le")):
            f = RdpFile.parse(data)
            self.assertEqual(f.address, "pc01.example.test:3389")
            self.assertEqual(f.computer, "pc01.example.test")
            self.assertTrue(f.is_signed)

    def test_token_expiry(self):
        f = RdpFile.parse(portal_file(1000))
        self.assertEqual(f.token_expires_at(), 1000)
        self.assertLess(f.token_seconds_left(), 0)

    def test_garbage(self):
        with self.assertRaises(RdpError):
            RdpFile.parse(b"hello world")

    def test_defaults_match_mstsc(self):
        f = RdpFile.parse(b"full address:s:h\r\n")
        self.assertEqual(f.get_int("screen mode id"), 2)
        self.assertEqual(f.get_int("redirectclipboard"), 1)

    def test_save_drops_signature(self):
        import tempfile, os
        f = RdpFile.parse(portal_file(time.time()))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.rdp")
            f.save(p)
            g = RdpFile.load(p)
        self.assertFalse(g.is_signed)
        self.assertEqual(g.address, f.address)


class ArgsTests(unittest.TestCase):
    def test_portal_file(self):
        f = RdpFile.parse(portal_file(time.time() + 300))
        args = build_args(f, Credentials("alice", "pw"), wm_class="zvx-1")
        self.assertIn("/v:pc01.example.test:3389", args)
        self.assertIn("/u:alice", args)
        self.assertIn("/p:pw", args)
        gw = [a for a in args if a.startswith("/gateway:")][0]
        self.assertTrue(gw.startswith("/gateway:g:gateway.example.test,type:http,access-token:ey"))
        self.assertIn("/size:1680x1050", args)
        self.assertIn("/cert:ignore", args)
        self.assertIn("/audio-mode:2", args)
        self.assertIn("/wm-class:zvx-1", args)
        self.assertFalse(any(a.startswith("/network:") for a in args))  # auto speed breaks some servers
        self.assertFalse(any(a.startswith(("/g:", "/gat:")) for a in args))

    def test_display_hides_secrets(self):
        f = RdpFile.parse(portal_file(time.time() + 300))
        shown = "\n".join(build_args(f, Credentials("alice", "pw"), for_display=True))
        self.assertNotIn("pw\n", shown + "\n")
        self.assertNotIn("eyJ", shown)
        self.assertNotIn(token(0).split(".")[0], shown)

    def test_domain_forms(self):
        f = RdpFile.parse(b"full address:s:h\r\n")
        a = build_args(f, Credentials("CORP\\bob", "x"))
        self.assertIn("/u:bob", a)
        self.assertIn("/d:CORP", a)
        a = build_args(f, Credentials("bob@corp.com", "x"))
        self.assertIn("/u:bob@corp.com", a)
        self.assertFalse(any(x.startswith("/d:") for x in a))

    def test_no_gateway_when_disabled(self):
        f = RdpFile.parse(b"full address:s:h\r\ngatewayhostname:s:gw\r\ngatewayusagemethod:i:0\r\n")
        self.assertFalse(any(a.startswith("/gateway") for a in build_args(f, Credentials())))

    def test_fullscreen_default(self):
        args = build_args(RdpFile.parse(b"full address:s:h\r\n"), Credentials())
        self.assertIn("/f", args)
        self.assertTrue(any(a.startswith("/floatbar") for a in args))

    def test_rejects_newlines(self):
        f = RdpFile.parse(b"full address:s:h\r\n")
        with self.assertRaises(RdpError):
            build_args(f, Credentials("u", "pa\nss"))


class DriveTests(unittest.TestCase):
    def test_parse_mstsc_and_ours(self):
        self.assertEqual(parse_drives("*;DynamicDrives;C:\\;/srv/share/;"), ["home", "hotplug", "/srv/share"])
        self.assertEqual(parse_drives(""), [])
        self.assertEqual(format_drives(["home", "hotplug", "/srv/share"]), "*;DynamicDrives;/srv/share")

    def test_args(self):
        f = RdpFile.parse(b"full address:s:h\r\ndrivestoredirect:s:*;DynamicDrives;/data/Projects;/other/Projects\r\n")
        a = build_args(f, Credentials())
        self.assertTrue(any(x.startswith("/drive:Home,") for x in a))
        self.assertIn("/drive:hotplug,*", a)
        self.assertIn("/drive:Projects,/data/Projects", a)
        self.assertIn("/drive:Projects_2,/other/Projects", a)

    def test_warn_me_lets_freerdp_ask(self):
        a = build_args(RdpFile.parse(b"full address:s:h\r\nauthentication level:i:2\r\n"), Credentials())
        self.assertFalse(any(x.startswith("/cert:") for x in a))
        a = build_args(RdpFile.parse(b"full address:s:h\r\nauthentication level:i:1\r\n"), Credentials())
        self.assertIn("/cert:deny", a)


class PromptTests(unittest.TestCase):
    """Run Session against a stand-in client that behaves like FreeRDP's console prompts."""

    FAKE = r"""#!/usr/bin/env python3
import sys, os
mode = os.environ["FAKE_MODE"]
if mode == "cert":
    print("Certificate details for pc01.example.test:3389 (RDP-Server):")
    print("\tCommon Name: PC01")
    print("\tSubject:     CN = PC01")
    print("\tIssuer:      CN = PC01")
    print("\tThumbprint:  aa:bb:cc")
    print("The above X.509 certificate could not be verified")
    sys.stdout.write("Do you trust the above certificate? (Y/T/N) "); sys.stdout.flush()
    ans = sys.stdin.readline().strip()
    print("answer=" + ans)
    sys.exit({"Y": 0, "T": 0}.get(ans, 3))
else:
    sys.stdout.write("Password: "); sys.stdout.flush()
    sys.stdin.readline()
    sys.exit(0)
"""

    def run_fake(self, mode, answer=None):
        import os, tempfile, threading
        from zvxremote.freerdp import Session
        d = tempfile.mkdtemp()
        exe = os.path.join(d, "fake")
        with open(exe, "w") as fh:
            fh.write(self.FAKE)
        os.chmod(exe, 0o755)
        os.environ["FAKE_MODE"] = mode
        done, seen = threading.Event(), {}
        s = None

        def on_cert(details):
            seen["details"] = details
            s.answer_cert(answer)

        s = Session(exe, ["/v:x"], lambda l: None, lambda: None,
                    lambda c, log, x: (seen.update(code=c, log=log), done.set()), on_cert=on_cert)
        s.start()
        self.assertTrue(done.wait(10), "session did not finish")
        return seen

    def test_cert_prompt_answered(self):
        seen = self.run_fake("cert", "T")
        self.assertIn("Common Name: PC01", seen["details"])
        self.assertIn("answer=T", seen["log"])
        self.assertEqual(seen["code"], 0)

    def test_cert_declined_is_not_an_error(self):
        seen = self.run_fake("cert", "N")
        self.assertEqual(classify(seen["log"], seen["code"], False).kind, "ok")

    def test_credential_prompt_becomes_auth(self):
        seen = self.run_fake("cred")
        self.assertEqual(classify(seen["log"], seen["code"], False).kind, "auth")


class ClassifyTests(unittest.TestCase):
    def test_expired_token(self):
        log = "[ERROR][com.freerdp.core.gateway.rdg] - Tunnel creation error E_PROXY_COOKIE_AUTHENTICATION_ACCESS_DENIED"
        self.assertEqual(classify(log, 131, False).kind, "token")

    def test_bad_password(self):
        self.assertEqual(classify("ERRCONNECT_LOGON_FAILURE [0x00020014]", 132, False).kind, "auth")

    def test_normal_logoff(self):
        self.assertEqual(classify("ERRINFO_LOGOFF_BY_USER", 12, True).kind, "ok")

    def test_setup_aborted_triggers_compat_retry(self):
        log = ("[ERROR][com.freerdp.core.rdp] - [rdp_recv_out_of_sequence_pdu]: expected PDU_TYPE_DEMAND_ACTIVE[0x00000001], "
               "got PDU_TYPE_DEACTIVATE_ALL[0x00000006]\n[ERROR] ERRCONNECT_CONNECT_TRANSPORT_FAILED [0x0002000D]")
        self.assertEqual(classify(log, 147, False).kind, "compat")

    def test_user_closed_window(self):
        self.assertEqual(classify("ERRCONNECT_CONNECT_CANCELLED [0x0002000B]", 0, True).kind, "ok")

    def test_unknown_failure(self):
        self.assertEqual(classify("", 133, False).kind, "error")


class SnapPermissionTests(unittest.TestCase):
    """snap_plug_missing asks snapctl, which exits 0 when connected and 1 when not."""

    def _run(self, exit_code, snap=True):
        import os, stat, tempfile
        from unittest import mock
        from zvxremote import store
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "snapctl")
            with open(fake, "w") as f:
                f.write(f"#!/bin/sh\n[ \"$1\" = is-connected ] || exit 2\nexit {exit_code}\n")
            os.chmod(fake, stat.S_IRWXU)
            env = {"PATH": d + os.pathsep + os.environ.get("PATH", "")}
            if snap:
                env["SNAP"] = "/snap/zevonix-remote/x1"
            with mock.patch.dict(os.environ, env, clear=False):
                if not snap:
                    os.environ.pop("SNAP", None)
                return store.snap_plug_missing("password-manager-service")

    def test_missing_in_snap(self):
        self.assertTrue(self._run(1))

    def test_connected_in_snap(self):
        self.assertFalse(self._run(0))

    def test_outside_snap_never_missing(self):
        self.assertFalse(self._run(1, snap=False))

    def test_connect_command(self):
        from zvxremote import store
        self.assertEqual(store.snap_connect_command("pcscd"), "sudo snap connect zevonix-remote:pcscd")


if __name__ == "__main__":
    unittest.main()
