# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC

"""Zevonix Remote Connection: a Windows-style RDP GUI on top of FreeRDP 3."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

from PySide6.QtCore import QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QLinearGradient, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem,
                               QMessageBox, QPushButton, QRadioButton, QSlider, QTabWidget, QToolButton, QVBoxLayout,
                               QWidget)

from . import __version__, store, updates
from .freerdp import (Credentials, Outcome, RdpError, Session, build_args, classify, find_client,
                      format_drives, parse_drives)
from .rdpfile import RdpFile

APP_TITLE = "Zevonix Remote Connection"
DOWNLOADS = store.user_home() / "Downloads"
RESOLUTIONS = [(800, 600), (1024, 768), (1280, 720), (1280, 800), (1280, 1024), (1366, 768), (1440, 900),
               (1600, 900), (1680, 1050), (1920, 1080), (1920, 1200), (2560, 1440), (2560, 1600), (3840, 2160)]


# ---------------------------------------------------------------------------
# Look and feel
# ---------------------------------------------------------------------------

# zevonix.cloud palette (from the site's CSS variables and the logo)
CYAN = "#0891b2"        # --cyan
CYAN_TEXT = "#0e7490"   # --cyan-text
CYAN_DEEP = "#155e75"   # --cyan-deep
BRIGHT = "#02b4fc"      # logo highlight
NAVY = "#1a2d3d"        # logo letters
INK = "#0f172a"         # --ink
BODY = "#475569"        # --body
MUTED = "#64748b"       # --muted
LINE = "#e2e8f0"        # --line
BAND = "#f8fafc"        # --band
ASSETS = Path(__file__).resolve().parent / "assets"
SITE = "https://zevonix.cloud"
REPO = "https://github.com/Zevonix/zevonix-remote"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)


def apply_style(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in [(QPalette.Window, BAND), (QPalette.Base, "#ffffff"), (QPalette.AlternateBase, BAND),
                        (QPalette.Button, "#ffffff"), (QPalette.Text, INK), (QPalette.WindowText, INK),
                        (QPalette.ButtonText, INK), (QPalette.Highlight, CYAN),
                        (QPalette.HighlightedText, "#ffffff"), (QPalette.Link, CYAN_TEXT),
                        (QPalette.ToolTipBase, "#ffffff"), (QPalette.ToolTipText, INK)]:
        pal.setColor(role, QColor(color))
    for role in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor("#94a3b8"))
    app.setPalette(pal)
    font = QFont()
    font.setFamilies(["Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"])
    font.setPointSizeF(9.5)
    app.setFont(font)
    app.setStyleSheet(f"""
        QPushButton {{ background: #ffffff; color: {INK}; border: 1px solid #cbd5e1; border-radius: 4px;
                       padding: 5px 16px; min-width: 64px; }}
        QPushButton:hover {{ background: #ecfeff; border-color: {CYAN}; }}
        QPushButton:pressed {{ background: #cffafe; border-color: {CYAN_DEEP}; }}
        QPushButton:default {{ background: {CYAN}; color: white; border-color: {CYAN_TEXT}; }}
        QPushButton:default:hover {{ background: {CYAN_TEXT}; }}
        QPushButton:default:pressed {{ background: {CYAN_DEEP}; }}
        QPushButton:disabled {{ background: #f1f5f9; color: #94a3b8; border-color: {LINE}; }}
        QLineEdit, QComboBox {{ border: 1px solid #cbd5e1; border-radius: 3px; padding: 3px 5px; background: white; }}
        QLineEdit:focus, QComboBox:focus {{ border-color: {CYAN}; }}
        QTabWidget::pane {{ border: 1px solid {LINE}; background: white; top: -1px; }}
        QTabBar::tab {{ background: {BAND}; color: {BODY}; border: 1px solid {LINE}; padding: 5px 11px; margin-right: -1px; }}
        QTabBar::tab:selected {{ background: white; color: {INK}; border-bottom-color: white; border-top: 2px solid {CYAN}; }}
        QTabBar::tab:hover {{ color: {CYAN_TEXT}; }}
        QGroupBox {{ border: 1px solid {LINE}; border-radius: 4px; margin-top: 10px; padding-top: 8px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 3px; color: {CYAN_DEEP}; font-weight: 600; }}
        QSlider::sub-page:horizontal {{ background: {CYAN}; border-radius: 2px; }}
        QLabel#hint {{ color: {BODY}; }}
        QLabel#error {{ color: #b42318; }}
        QLabel#warn {{ color: #b54708; }}
        QLabel#footer {{ color: {MUTED}; font-size: 8pt; }}
        QLabel#update {{ background: #ecfeff; border: 1px solid #a5f3fc; border-radius: 4px; padding: 5px 8px;
                         color: {CYAN_DEEP}; }}
        QToolButton#optionsToggle {{ border: none; background: transparent; color: {INK}; padding: 3px 2px; }}
        QToolButton#optionsToggle:hover {{ color: {CYAN_TEXT}; }}
        QToolButton#optionsToggle:pressed {{ color: {CYAN_DEEP}; }}
    """)


def app_icon() -> QIcon:
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addFile(str(ASSETS / f"icon-{size}.png"))
    return icon


class Banner(QWidget):
    """Header strip: Zevonix Cloud logo | Remote Connection, with the logo's blue accent line."""

    TITLE = "Remote Connection"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(70)
        logo = QPixmap(str(ASSETS / "logo.png"))
        logo.setDevicePixelRatio(2.0)  # logo.png is stored at 2x for sharp HiDPI rendering
        self._logo = logo
        self._title_font = QFont(self.font())
        self._title_font.setPointSizeF(15)
        self._title_font.setWeight(QFont.DemiBold)
        lw = int(logo.width() / 2)
        tw = QFontMetrics(self._title_font).horizontalAdvance(self.TITLE)
        self.setMinimumWidth(16 + lw + 30 + tw + 20)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#ffffff"))
        h = self.height()
        lw, lh = int(self._logo.width() / 2), int(self._logo.height() / 2)
        x, y = 16, (h - 3 - lh) // 2
        p.drawPixmap(x, y, self._logo)
        x += lw + 14
        p.setPen(QPen(QColor("#cbd5e1"), 1.5))
        p.drawLine(x, y + 4, x, y + lh - 4)
        x += 15
        p.setFont(self._title_font)
        p.setPen(QColor(NAVY))
        p.drawText(QRectF(x, 0, self.width() - x, h - 3), Qt.AlignVCenter | Qt.AlignLeft, self.TITLE)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, QColor(BRIGHT))
        g.setColorAt(1, QColor(CYAN_DEEP))
        p.fillRect(0, h - 3, self.width(), 3, g)


def fit_buttons(box: QMessageBox) -> QMessageBox:
    """QMessageBox squeezes its buttons to stay narrow, which cuts off longer labels.
    Give every button at least its full text width so the box grows instead."""
    for b in box.findChildren(QPushButton):
        text_w = b.fontMetrics().horizontalAdvance(b.text().replace("&", ""))
        icon_w = b.iconSize().width() + 6 if not b.icon().isNull() else 0
        b.setMinimumWidth(max(b.sizeHint().width(), text_w + icon_w + 40))
    return box


def update_label() -> QLabel:
    """A one-line "new version available" notice, hidden until there is one."""
    lbl = QLabel()
    lbl.setObjectName("update")
    lbl.setOpenExternalLinks(True)
    lbl.setAlignment(Qt.AlignCenter)
    lbl.setWordWrap(True)
    lbl.hide()
    return lbl


def show_update(lbl: QLabel, version: str, url: str) -> None:
    if version:
        lbl.setText(f'Version {version} is available. <a href="{url}" '
                    f'style="color:{CYAN_TEXT}; text-decoration:none;">Download it</a>')
        lbl.show()


def footer() -> QLabel:
    lbl = QLabel(f'Powered by <a href="{SITE}" style="color:{CYAN_TEXT}; text-decoration:none;">zevonix.cloud</a>')
    lbl.setObjectName("footer")
    lbl.setOpenExternalLinks(True)
    lbl.setAlignment(Qt.AlignCenter)
    return lbl


def permission_hint(plug: str, what: str) -> QLabel | None:
    """A note shown under a feature that the snap's permissions don't allow yet, with the
    command that turns it on. None outside a snap or when the permission is connected."""
    if not store.snap_plug_missing(plug):
        return None
    # Fixed line breaks instead of word wrap: wrapped labels get clipped in some layouts.
    lbl = QLabel(f"{what} needs a permission this app doesn't have yet.<br>"
                 f"To turn it on, run this in a terminal, then restart the app:<br>"
                 f"<code>{store.snap_connect_command(plug)}</code>")
    lbl.setObjectName("warn")
    lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return lbl


def describe_token(rdp: RdpFile) -> tuple[str, str]:
    """Return (text, style) for the gateway token status line, or ('', '') if there's no token."""
    left = rdp.token_seconds_left()
    if left is None:
        return "", ""
    at = time.strftime("%H:%M", time.localtime(rdp.token_expires_at()))
    if left <= 0:
        return f"This connection file expired at {at}. Download a new one from the portal.", "error"
    if left < 90:
        return f"Gateway access expires in {int(left)} seconds (at {at}). Connect now.", "warn"
    return f"Gateway access is valid until {at} ({int(left // 60)} min left).", "hint"


# ---------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------

class CredentialDialog(QDialog):
    """Like the Windows Security "Enter your credentials" prompt."""

    def __init__(self, computer: str, username: str, error: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(app_icon())
        self.setStyleSheet("QDialog { background: white; }")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 18)
        lay.setSpacing(10)
        title = QLabel("Enter your credentials")
        tf = title.font()
        tf.setPointSizeF(15)
        title.setFont(tf)
        title.setStyleSheet("color: #1f1f1f;")
        lay.addWidget(title)
        lay.addWidget(QLabel(f"These credentials will be used to connect to {computer}."))
        if error:
            e = QLabel(error)
            e.setObjectName("error")
            e.setWordWrap(True)
            lay.addWidget(e)
        self.user = QLineEdit(username)
        self.user.setPlaceholderText("User name")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Password")
        self.password.setEchoMode(QLineEdit.Password)
        for w in (self.user, self.password):
            w.setMinimumHeight(30)
            lay.addWidget(w)
        self.remember = QCheckBox("Remember me")
        lay.addWidget(self.remember)
        hint = permission_hint("password-manager-service", "Remember me")
        if hint:
            self.remember.setEnabled(False)
            lay.addWidget(hint)
        lay.addSpacing(6)
        notice = update_label()
        show_update(notice, *updates.cached())
        lay.addWidget(notice)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        (self.password if username else self.user).setFocus()

    def _accept(self):
        if not self.user.text().strip():
            self.user.setFocus()
            return
        self.accept()

    def credentials(self) -> Credentials:
        return Credentials(self.user.text().strip(), self.password.text())


class GatewayDialog(QDialog):
    """"RD Gateway Server Settings" (Advanced tab > Settings...)."""

    def __init__(self, rdp: RdpFile, parent=None):
        super().__init__(parent)
        self.rdp = rdp
        self.setWindowTitle("RD Gateway Server Settings")
        lay = QVBoxLayout(self)
        lay.addWidget(Banner())
        box = QGroupBox("Connection settings")
        g = QVBoxLayout(box)
        self.auto = QRadioButton("Automatically detect RD Gateway server settings")
        self.use = QRadioButton("Use these RD Gateway server settings:")
        self.none = QRadioButton("Do not use an RD Gateway server")
        form = QFormLayout()
        form.setContentsMargins(24, 0, 0, 0)
        self.server = QLineEdit(rdp.get("gatewayhostname"))
        form.addRow("Server name:", self.server)
        has_token = bool(rdp.get("gatewayaccesstoken", ""))
        form.addRow("Logon method:", QLabel("Access token from the connection file" if has_token
                                            else "Use the same credentials as the remote computer"))
        tok, style = describe_token(rdp)
        if tok:
            t = QLabel(tok)
            t.setObjectName(style)
            t.setWordWrap(True)
            form.addRow("", t)
        self.bypass = QCheckBox("Bypass RD Gateway server for local addresses")
        g.addWidget(self.auto)
        g.addWidget(self.use)
        g.addLayout(form)
        g.addWidget(self.bypass)
        g.addWidget(self.none)
        lay.addWidget(box)
        m = rdp.get_int("gatewayusagemethod")
        {1: self.use, 2: self.use, 4: self.auto}.get(m, self.none).setChecked(True)
        if not rdp.get("gatewayhostname") and m not in (0, 4):
            self.none.setChecked(True)
        self.bypass.setChecked(m == 2)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _save(self):
        if self.use.isChecked():
            self.rdp.set("gatewayhostname", self.server.text().strip(), "s")
            self.rdp.set("gatewayusagemethod", 2 if self.bypass.isChecked() else 1)
        elif self.auto.isChecked():
            self.rdp.set("gatewayusagemethod", 4)
        else:
            self.rdp.set("gatewayusagemethod", 0)
        self.accept()


class DevicesDialog(QDialog):
    """mstsc's "Local devices and resources" (Local Resources > More...)."""

    def __init__(self, smartcards: bool, drives: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        lay = QVBoxLayout(self)
        lay.addWidget(Banner())
        box = QGroupBox("Local devices and resources")
        b = QVBoxLayout(box)
        intro = QLabel("Choose the devices and resources on this computer that you want to use in "
                       "your remote session.")
        intro.setWordWrap(True)
        b.addWidget(intro)
        self.smartcards = QCheckBox("Smart cards")
        self.smartcards.setChecked(smartcards)
        b.addWidget(self.smartcards)
        self._hint(b, "pcscd", "Sharing smart cards")
        b.addWidget(QLabel("<b>Drives and folders</b>"))
        self.home = QCheckBox(f"My home folder ({store.user_home()})")
        self.home.setChecked("home" in drives)
        self.hotplug = QCheckBox("Drives that I plug in later (USB drives, SD cards)")
        self.hotplug.setChecked("hotplug" in drives)
        b.addWidget(self.home)
        b.addWidget(self.hotplug)
        self._hint(b, "removable-media", "Sharing drives you plug in")
        self.folders = QListWidget()
        self.folders.setMinimumHeight(90)
        for tk in drives:
            if tk not in ("home", "hotplug"):
                self._add_item(tk, True)
        b.addWidget(QLabel("Other folders:"))
        b.addWidget(self.folders)
        row = QHBoxLayout()
        add, rm = QPushButton("&Add folder..."), QPushButton("&Remove")
        add.clicked.connect(self._add)
        rm.clicked.connect(lambda: [self.folders.takeItem(self.folders.row(i)) for i in self.folders.selectedItems()])
        for btn in (add, rm):
            btn.setAutoDefault(False)
            row.addWidget(btn)
        row.addStretch()
        b.addLayout(row)
        hint = QLabel("Shared folders appear on the remote computer under This PC.")
        hint.setObjectName("hint")
        b.addWidget(hint)
        lay.addWidget(box)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.setMinimumWidth(max(480, Banner().minimumWidth()))

    @staticmethod
    def _hint(layout, plug: str, what: str) -> None:
        hint = permission_hint(plug, what)
        if hint:
            layout.addWidget(hint)

    def _add_item(self, path: str, checked: bool):
        it = QListWidgetItem(path)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.folders.addItem(it)

    def _add(self):
        path = QFileDialog.getExistingDirectory(self, "Choose a folder to share", str(store.user_home()))
        existing = {self.folders.item(i).text() for i in range(self.folders.count())}
        if path and path not in existing:
            self._add_item(path, True)

    def result_values(self) -> tuple[bool, list[str]]:
        tokens = (["home"] if self.home.isChecked() else []) + (["hotplug"] if self.hotplug.isChecked() else [])
        tokens += [self.folders.item(i).text() for i in range(self.folders.count())
                   if self.folders.item(i).checkState() == Qt.Checked]
        return self.smartcards.isChecked(), tokens


def parse_cert(details: str) -> dict:
    """Pull the useful fields out of FreeRDP's certificate printout."""
    info = {}
    for line in details.splitlines():
        line = line.split("] - ", 1)[-1].strip()
        for key in ("Common Name", "Subject", "Issuer", "Valid from", "Valid to", "Thumbprint"):
            if line.lower().startswith(key.lower() + ":") and key not in info:
                value = line.split(":", 1)[1].strip()
                if value and value != "(null)":
                    info[key] = value
    info["changed"] = bool(re.search(r"changed|mismatch|REMOTE HOST IDENTIFICATION", details, re.I))
    return info


class CertDialog(QDialog):
    """Like mstsc's "The identity of the remote computer cannot be verified" prompt."""

    def __init__(self, computer: str, details: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.choice = "N"
        info = parse_cert(details)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 14)
        lay.setSpacing(10)
        top = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(self.style().standardIcon(self.style().StandardPixmap.SP_MessageBoxWarning).pixmap(40, 40))
        icon.setAlignment(Qt.AlignTop)
        top.addWidget(icon)
        head = QVBoxLayout()
        if info["changed"]:
            title = QLabel("<b>The remote computer's certificate has changed.</b>")
            text = ("The certificate is different from the one this computer used before. This can happen "
                    "after the server is reinstalled or renewed, but it can also mean someone is "
                    "intercepting the connection. Only connect if you were expecting this.")
        else:
            title = QLabel("<b>The identity of the remote computer cannot be verified.<br>"
                           "Do you want to connect anyway?</b>")
            text = ("The remote computer could not be authenticated due to problems with its security "
                    "certificate. It may be unsafe to proceed.")
        title.setWordWrap(True)
        body = QLabel(text)
        body.setWordWrap(True)
        head.addWidget(title)
        head.addWidget(body)
        top.addLayout(head, 1)
        lay.addLayout(top)

        name = info.get("Common Name") or info.get("Subject") or computer
        facts = QLabel(f"Certificate name<br><b>{name}</b><br><br>"
                       f"Name of the computer you're connecting to<br><b>{computer}</b>")
        facts.setTextFormat(Qt.RichText)
        facts.setContentsMargins(52, 0, 0, 0)
        lay.addWidget(facts)

        self.more = QLabel("<br>".join(f"<b>{k}:</b> {v}" for k, v in info.items()
                                       if k not in ("changed",)) or details)
        self.more.setTextFormat(Qt.RichText)
        self.more.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.more.setWordWrap(True)
        self.more.setObjectName("hint")
        self.more.setContentsMargins(52, 0, 0, 0)
        self.more.hide()
        lay.addWidget(self.more)

        self.remember = QCheckBox("Don't ask me again for connections to this computer")
        self.remember.setContentsMargins(52, 0, 0, 0)
        lay.addWidget(self.remember)

        row = QHBoxLayout()
        view = QPushButton("&View certificate...")
        view.setAutoDefault(False)
        view.clicked.connect(lambda: (self.more.setVisible(not self.more.isVisible()), self.adjustSize()))
        row.addWidget(view)
        row.addStretch()
        yes, no = QPushButton("&Yes"), QPushButton("&No")
        yes.clicked.connect(self._yes)
        no.clicked.connect(self.reject)
        (no if info["changed"] else yes).setDefault(True)
        for b in (yes, no):
            b.setAutoDefault(False)
            row.addWidget(b)
        lay.addLayout(row)
        self.setMinimumWidth(500)

    def _yes(self):
        self.choice = "Y" if self.remember.isChecked() else "T"
        self.accept()


class ConnectingDialog(QDialog):
    cancelled = Signal()

    def __init__(self, computer: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(app_icon())
        self.setFixedWidth(max(470, Banner().minimumWidth()))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 12)
        lay.addWidget(Banner())
        body = QVBoxLayout()
        body.setContentsMargins(20, 10, 20, 0)
        body.addWidget(QLabel(f"Connecting to:\n{computer}"))
        self.status = QLabel("Initiating remote connection...")
        self.status.setObjectName("hint")
        body.addWidget(self.status)
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.cancelled.emit)
        row.addWidget(cancel)
        body.addLayout(row)
        lay.addLayout(body)
        lay.addWidget(footer())

    def closeEvent(self, e):
        self.cancelled.emit()
        e.ignore()

    def on_log(self, line: str):
        low = line.lower()
        if "rdg" in low or "gateway" in low:
            self.status.setText("Connecting to the RD Gateway...")
        elif "tls" in low or "nla" in low or "credssp" in low or "nego" in low:
            self.status.setText("Securing remote connection...")
        elif "license" in low or "channel" in low or "gdi" in low:
            self.status.setText("Configuring remote session...")


class MainDialog(QDialog):
    """The mstsc main window: compact by default, tabs under "Show Options"."""

    connect_requested = Signal(object)  # RdpFile
    open_requested = Signal(str)

    def __init__(self, rdp: RdpFile | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(APP_TITLE)
        self.setWindowIcon(app_icon())
        self.rdp = rdp.copy() if rdp else RdpFile()
        self._build()
        # Only Connect is ever the default (Enter) button; others must not take its style when clicked.
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(b is self.connect_btn)
        self._load()
        self._set_expanded(False)

    # ---------- layout ----------
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 10)
        lay.setSpacing(8)
        lay.addWidget(Banner())

        # compact view
        self.compact = QWidget()
        cf = QFormLayout(self.compact)
        cf.setContentsMargins(18, 4, 18, 0)
        self.computer = QComboBox()
        self.computer.setEditable(True)
        self.computer.setMinimumWidth(250)
        for r in store.load_recent():
            self.computer.addItem(r["computer"])
        self.computer.lineEdit().setPlaceholderText("Example: computer.fabrikam.com")
        self.computer.currentTextChanged.connect(self._computer_changed)
        cf.addRow("Co&mputer:", self.computer)
        self.user_label = QLabel()
        cf.addRow("User name:", self.user_label)
        self.compact_hint = QLabel()
        self.compact_hint.setObjectName("hint")
        self.compact_hint.setWordWrap(True)
        cf.addRow("", self.compact_hint)

        self.token_line = QLabel()
        self.token_line.setWordWrap(True)
        self.token_line.setContentsMargins(18, 0, 18, 0)

        # tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._general_tab(), "General")
        self.tabs.addTab(self._display_tab(), "Display")
        self.tabs.addTab(self._resources_tab(), "Local Resources")
        self.tabs.addTab(self._experience_tab(), "Experience")
        self.tabs.addTab(self._advanced_tab(), "Advanced")
        tabwrap = QWidget()
        tw = QVBoxLayout(tabwrap)
        tw.setContentsMargins(10, 0, 10, 0)
        tw.addWidget(self.tabs)
        self.tabwrap = tabwrap

        lay.addWidget(self.compact)
        lay.addWidget(self.tabwrap)
        lay.addWidget(self.token_line)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(12, 0, 12, 0)
        # A tool button, not a push button: in a dialog a clicked push button becomes the
        # "default" button and picks up the filled Connect style.
        self.toggle = QToolButton()
        self.toggle.setObjectName("optionsToggle")
        self.toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle.setAutoRaise(True)
        self.toggle.setCursor(Qt.PointingHandCursor)
        self.toggle.clicked.connect(lambda: self._set_expanded(not self.tabwrap.isVisible()))
        buttons.addWidget(self.toggle)
        buttons.addStretch()
        self.connect_btn = QPushButton("Co&nnect")
        self.connect_btn.setDefault(True)
        self.connect_btn.clicked.connect(self._connect)
        help_btn = QPushButton("&About")
        help_btn.setAutoDefault(False)
        help_btn.clicked.connect(self._help)
        buttons.addWidget(self.connect_btn)
        buttons.addWidget(help_btn)
        lay.addLayout(buttons)
        self.update_notice = update_label()
        self.update_notice.setContentsMargins(12, 0, 12, 0)
        lay.addWidget(self.update_notice)
        show_update(self.update_notice, *updates.cached())
        lay.addWidget(footer())

    def _general_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        logon = QGroupBox("Logon settings")
        g = QGridLayout(logon)
        g.addWidget(QLabel("Enter the name of the remote computer."), 0, 0, 1, 2)
        self.computer2 = QLineEdit()
        self.computer2.textEdited.connect(lambda t: self.computer.setEditText(t))
        g.addWidget(QLabel("Computer:"), 1, 0)
        g.addWidget(self.computer2, 1, 1)
        self.username = QLineEdit()
        self.username.textChanged.connect(self._update_user_label)
        g.addWidget(QLabel("User name:"), 2, 0)
        g.addWidget(self.username, 2, 1)
        self.saved_hint = QLabel()
        self.saved_hint.setObjectName("hint")
        self.saved_hint.setWordWrap(True)
        self.saved_hint.setTextFormat(Qt.RichText)
        self.saved_hint.linkActivated.connect(self._forget_password)
        g.addWidget(self.saved_hint, 3, 0, 1, 2)
        v.addWidget(logon)

        conn = QGroupBox("Connection settings")
        h = QHBoxLayout(conn)
        h.addWidget(QLabel("Save the current connection settings to an\nRDP file or open a saved connection."), 1)
        for text, slot in (("Sa&ve", self._save), ("Save &As...", self._save_as), ("Op&en...", self._open)):
            b = QPushButton(text)
            b.clicked.connect(slot)
            h.addWidget(b)
        v.addWidget(conn)
        v.addStretch()
        return w

    def _display_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        box = QGroupBox("Display configuration")
        g = QGridLayout(box)
        g.addWidget(QLabel("Choose the size of your remote desktop. Drag the slider\nall the way to the right to use the full screen."), 0, 0, 1, 3)
        screen = QApplication.primaryScreen().size() if QApplication.primaryScreen() else QSize(3840, 2160)
        self.resolutions = [r for r in RESOLUTIONS if r[0] <= screen.width() and r[1] <= screen.height()] or RESOLUTIONS[:1]
        g.addWidget(QLabel("Small"), 1, 0)
        self.res_slider = QSlider(Qt.Horizontal)
        self.res_slider.setRange(0, len(self.resolutions))  # last position = Full Screen
        self.res_slider.setTickPosition(QSlider.TicksBelow)
        self.res_slider.setPageStep(1)
        self.res_slider.valueChanged.connect(self._res_changed)
        g.addWidget(self.res_slider, 1, 1)
        g.addWidget(QLabel("Large"), 1, 2)
        self.res_label = QLabel()
        self.res_label.setAlignment(Qt.AlignCenter)
        g.addWidget(self.res_label, 2, 1)
        self.multimon = QCheckBox("Use all my monitors for the remote session")
        g.addWidget(self.multimon, 3, 0, 1, 3)
        v.addWidget(box)

        colors = QGroupBox("Colors")
        c = QHBoxLayout(colors)
        c.addWidget(QLabel("Choose the color depth of the remote session."))
        self.bpp = QComboBox()
        for label, val in (("High Color (15 bit)", 15), ("High Color (16 bit)", 16),
                           ("True Color (24 bit)", 24), ("Highest Quality (32 bit)", 32)):
            self.bpp.addItem(label, val)
        c.addWidget(self.bpp)
        v.addWidget(colors)
        self.connbar = QCheckBox("Display the connection bar when I use the full screen")
        v.addWidget(self.connbar)
        v.addStretch()
        return w

    def _resources_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        audio = QGroupBox("Remote audio")
        a = QFormLayout(audio)
        self.audio = QComboBox()
        self.audio.addItem("Play on this computer", 0)
        self.audio.addItem("Play on remote computer", 1)
        self.audio.addItem("Do not play", 2)
        a.addRow("Remote audio playback:", self.audio)
        self.mic = QCheckBox("Record from this computer")
        a.addRow("Remote audio recording:", self.mic)
        hint = permission_hint("audio-record", "Recording from this computer")
        if hint:
            a.addRow(hint)
        v.addWidget(audio)
        dev = QGroupBox("Local devices and resources")
        d = QVBoxLayout(dev)
        d.addWidget(QLabel("Choose the devices and resources that you want to use in\nyour remote session."))
        self.printers = QCheckBox("Printers")
        self.clipboard = QCheckBox("Clipboard")
        d.addWidget(self.printers)
        hint = permission_hint("cups-control", "Sharing printers")
        if hint:
            d.addWidget(hint)
        d.addWidget(self.clipboard)
        more_row = QHBoxLayout()
        self.devices_summary = QLabel()
        self.devices_summary.setObjectName("hint")
        self.devices_summary.setWordWrap(True)
        more_row.addWidget(self.devices_summary, 1)
        more = QPushButton("&More...")
        more.clicked.connect(self._more_devices)
        more_row.addWidget(more)
        d.addLayout(more_row)
        v.addWidget(dev)
        self.smartcards_on = False
        self.drive_tokens: list[str] = []
        v.addStretch()
        return w

    def _experience_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        box = QGroupBox("Performance")
        f = QFormLayout(box)
        self.speed = QComboBox()
        for label, val in (("Detect connection quality automatically", 7), ("LAN (10 Mbps or higher)", 6),
                           ("WAN (10 Mbps or higher with high latency)", 5), ("Broadband (high) (2 Mbps - 10 Mbps)", 4),
                           ("Broadband (low) (256 Kbps - 2 Mbps)", 2), ("Satellite (2 Mbps - 16 Mbps with high latency)", 3),
                           ("Modem (56 Kbps)", 1)):
            self.speed.addItem(label, val)
        f.addRow(QLabel("Choose your connection speed to optimize performance:"))
        f.addRow(self.speed)
        v.addWidget(box)
        self.dynres = QCheckBox("Resize the remote desktop when I resize the window")
        self.smart = QCheckBox("Scale the remote desktop to fit the window (smart sizing)")
        self.reconnect = QCheckBox("Reconnect if the connection is dropped")
        for cb in (self.dynres, self.smart, self.reconnect):
            v.addWidget(cb)
        self.smart.toggled.connect(lambda on: self.dynres.setEnabled(not on))
        v.addStretch()
        return w

    def _advanced_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        auth = QGroupBox("Server authentication")
        a = QVBoxLayout(auth)
        a.addWidget(QLabel("Server authentication verifies that you are connecting to the\n"
                           "intended remote computer."))
        row = QHBoxLayout()
        row.addWidget(QLabel("If server authentication fails:"))
        self.authlevel = QComboBox()
        self.authlevel.addItem("Connect and don't warn me", 0)
        self.authlevel.addItem("Warn me", 2)
        self.authlevel.addItem("Do not connect", 1)
        row.addWidget(self.authlevel)
        a.addLayout(row)
        v.addWidget(auth)
        gw = QGroupBox("Connect from anywhere")
        g = QHBoxLayout(gw)
        self.gw_label = QLabel()
        self.gw_label.setWordWrap(True)
        g.addWidget(self.gw_label, 1)
        b = QPushButton("&Settings...")
        b.clicked.connect(self._gateway)
        g.addWidget(b)
        v.addWidget(gw)
        v.addStretch()
        return w

    # ---------- model <-> widgets ----------
    def _load(self):
        r = self.rdp
        self.computer.setEditText(r.address)
        self.computer2.setText(r.address)
        user = r.get("username") or (store.recent_user(r.address) if r.address else "")
        self.username.setText(user)
        if r.get_int("screen mode id") == 2:
            self.res_slider.setValue(len(self.resolutions))
        else:
            size = (r.get_int("desktopwidth"), r.get_int("desktopheight"))
            if size[0] > 0 and size not in self.resolutions:
                self.resolutions.append(size)
                self.resolutions.sort()
                self.res_slider.setRange(0, len(self.resolutions))
            idx = self.resolutions.index(size) if size in self.resolutions else max(0, len(self.resolutions) - 2)
            self.res_slider.setValue(idx)
        self._res_changed(self.res_slider.value())
        self.multimon.setChecked(r.get_int("use multimon") == 1)
        self.bpp.setCurrentIndex(max(0, self.bpp.findData(r.get_int("session bpp"))))
        self.connbar.setChecked(r.get_int("displayconnectionbar") == 1)
        self.audio.setCurrentIndex(max(0, self.audio.findData(r.get_int("audiomode"))))
        self.mic.setChecked(r.get_int("audiocapturemode") == 1)
        self.printers.setChecked(r.get_int("redirectprinters") == 1)
        self.clipboard.setChecked(r.get_int("redirectclipboard") == 1)
        self.smartcards_on = r.get_int("redirectsmartcards") == 1
        self.drive_tokens = parse_drives(r.get("drivestoredirect"))
        self._update_devices_summary()
        self.speed.setCurrentIndex(max(0, self.speed.findData(r.get_int("connection type"))))
        self.dynres.setChecked(r.get_int("dynamic resolution") == 1)
        self.smart.setChecked(r.get_int("smart sizing") == 1)
        self.reconnect.setChecked(r.get_int("autoreconnection enabled") == 1)
        lvl = r.get_int("authentication level")
        self.authlevel.setCurrentIndex(max(0, self.authlevel.findData(1 if lvl == 3 else lvl)))
        self._refresh_status()

    def _store(self) -> RdpFile:
        r = self.rdp
        r.set("full address", self.computer.currentText().strip(), "s")
        r.set("username", self.username.text().strip(), "s")
        full = self.res_slider.value() >= len(self.resolutions)
        r.set("screen mode id", 2 if full else 1)
        if not full:
            w, h = self.resolutions[self.res_slider.value()]
            r.set("desktopwidth", w)
            r.set("desktopheight", h)
        r.set("use multimon", int(self.multimon.isChecked()))
        r.set("session bpp", self.bpp.currentData())
        r.set("displayconnectionbar", int(self.connbar.isChecked()))
        r.set("audiomode", self.audio.currentData())
        r.set("audiocapturemode", int(self.mic.isChecked()))
        r.set("redirectprinters", int(self.printers.isChecked()))
        r.set("redirectclipboard", int(self.clipboard.isChecked()))
        r.set("redirectsmartcards", int(self.smartcards_on))
        r.set("drivestoredirect", format_drives(self.drive_tokens), "s")
        r.set("connection type", self.speed.currentData())
        r.set("dynamic resolution", int(self.dynres.isChecked()))
        r.set("smart sizing", int(self.smart.isChecked()))
        r.set("autoreconnection enabled", int(self.reconnect.isChecked()))
        r.set("authentication level", self.authlevel.currentData())
        return r

    # ---------- behaviour ----------
    def _set_expanded(self, on: bool):
        self.tabwrap.setVisible(on)
        self.compact.setVisible(not on)
        self.toggle.setText("Hide &Options" if on else "Show &Options")
        self.toggle.setArrowType(Qt.UpArrow if on else Qt.DownArrow)
        if on:
            self.computer2.setText(self.computer.currentText())
        self.adjustSize()
        self.setFixedSize(self.sizeHint())

    def _computer_changed(self, text: str):
        if self.computer2.text() != text:
            self.computer2.setText(text)
        if not self.username.text() and text:
            self.username.setText(store.recent_user(text))
        self._refresh_status()

    def _update_user_label(self, *_):
        self._refresh_status()

    def _refresh_status(self):
        user = self.username.text().strip()
        computer = self.computer.currentText().strip()
        self.user_label.setText(user or "None specified")
        saved = bool(user and computer and store.get_password(computer, user))
        if saved:
            self.compact_hint.setText("Saved credentials will be used to connect to this computer.")
            self.saved_hint.setText('Saved credentials will be used to connect to this computer. '
                                    '<a href="forget">Delete</a> them.')
        else:
            self.compact_hint.setText("You will be asked for credentials when you connect.")
            self.saved_hint.setText("You will be asked for credentials when you connect.")
        text, style = describe_token(self.rdp)
        self.token_line.setText(text)
        self.token_line.setObjectName(style or "hint")
        self.token_line.style().unpolish(self.token_line)
        self.token_line.style().polish(self.token_line)
        self.token_line.setVisible(bool(text))
        gw = self.rdp.get("gatewayhostname")
        m = self.rdp.get_int("gatewayusagemethod")
        self.gw_label.setText(f"Using RD Gateway server {gw}." if gw and m not in (0, 4)
                              else "Configure settings for connecting through an RD Gateway server.")

    def _forget_password(self, _):
        store.delete_password(self.computer.currentText().strip(), self.username.text().strip())
        self._refresh_status()

    def _res_changed(self, i: int):
        if i >= len(self.resolutions):
            self.res_label.setText("Full Screen")
        else:
            w, h = self.resolutions[i]
            self.res_label.setText(f"{w} by {h} pixels")
        self.multimon.setEnabled(i >= len(self.resolutions))

    def _more_devices(self):
        dlg = DevicesDialog(self.smartcards_on, self.drive_tokens, self)
        if dlg.exec():
            self.smartcards_on, self.drive_tokens = dlg.result_values()
            self._update_devices_summary()

    def _update_devices_summary(self):
        parts = []
        if self.smartcards_on:
            parts.append("smart cards")
        names = {"home": "home folder", "hotplug": "drives plugged in later"}
        parts += [names.get(tk, Path(tk).name or tk) for tk in self.drive_tokens]
        self.devices_summary.setText("Also shared: " + ", ".join(parts) if parts
                                     else "Smart cards, drives and folders: none shared.")

    def _gateway(self):
        if GatewayDialog(self.rdp, self).exec():
            self._refresh_status()

    def _connect(self):
        if not self.computer.currentText().strip():
            QMessageBox.warning(self, APP_TITLE, "Please enter a computer name.")
            return
        self.connect_requested.emit(self._store().copy())

    def _save(self):
        if self.rdp.path and not self.rdp.is_signed:
            self._store().save(self.rdp.path)
        else:
            self._save_as()

    def _save_as(self):
        start = str(store.user_home() / "Documents" / f"{self.computer.currentText().strip() or 'Default'}.rdp")
        path, _ = QFileDialog.getSaveFileName(self, "Save As", start, "Remote Desktop Files (*.rdp)")
        if path:
            self._store().save(path)
            self.rdp.path = Path(path)

    def _open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open", str(DOWNLOADS), "Remote Desktop Files (*.rdp)")
        if path:
            self.open_requested.emit(path)

    def load_file(self, rdp: RdpFile):
        self.rdp = rdp.copy()
        self._load()

    def _help(self):
        AboutDialog(self).exec()


class AboutDialog(QDialog):
    """Version, licenses, legal links and a privacy statement."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_TITLE}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 12)
        lay.addWidget(Banner())
        body = QVBoxLayout()
        body.setContentsMargins(20, 6, 20, 0)
        body.setSpacing(10)

        text_width = max(500, Banner().minimumWidth()) - 40

        def para(html: str, name: str = "") -> QLabel:
            lbl = QLabel(html)
            lbl.setWordWrap(True)
            lbl.setFixedWidth(text_width)
            lbl.setTextFormat(Qt.RichText)
            lbl.setOpenExternalLinks(True)
            if name:
                lbl.setObjectName(name)
                lbl.ensurePolished()  # apply the object-name style (font size) before measuring
            # Wrapped rich text in a fixed-width dialog is otherwise sized too short and clipped.
            lbl.setFixedHeight(lbl.heightForWidth(text_width))
            body.addWidget(lbl)
            return lbl

        link = lambda url, text: f'<a href="{url}" style="color:{CYAN_TEXT}; text-decoration:none;">{text}</a>'
        para(f"<b>{APP_TITLE}</b> &nbsp;version {__version__}<br>Copyright © 2026 Zevonix LLC")
        para("Opens .rdp connection files the way Windows Remote Desktop Connection does, "
             "using FreeRDP 3 for the remote session. Portal connection files contain a gateway "
             "access token that is valid for only a few minutes, so open them right after downloading.")
        para("<b>Privacy.</b> This app sends no data to Zevonix or anyone else. It connects only to the "
             "gateway and computer named in your .rdp file, and saved passwords stay in your system "
             "keyring. If update checks are on, it asks GitHub for the latest version number once a "
             "day; nothing about you or your connections is sent.")
        self.check_updates = None
        if not store.sandboxed():
            self.check_updates = QCheckBox("Check GitHub for a new version once a day")
            self.check_updates.setChecked(updates.enabled())
            self.check_updates.toggled.connect(updates.set_enabled)
            body.addWidget(self.check_updates)
            notice = update_label()
            show_update(notice, *updates.cached())
            body.addWidget(notice)
        para(f"<b>License.</b> The source code is licensed under the "
             f"{link('https://www.apache.org/licenses/LICENSE-2.0', 'Apache License 2.0')}. "
             f"The Zevonix name, logo and icons are trademarks of Zevonix LLC and are not covered by that license. "
             f"{link(REPO + '/blob/main/TRADEMARKS.md', 'Trademarks')} · "
             f"{link(REPO + '/blob/main/THIRD_PARTY_LICENSES.md', 'Third-party licenses')} · "
             f"{link(REPO, 'Source code')}")
        para("<b>Third-party software:</b> FreeRDP (Apache 2.0), Qt for Python / PySide6 (LGPL v3), "
             "keyring (MIT).", "hint")
        para(" · ".join(link(f"{SITE}/legal/{slug}/", text) for slug, text in
                        (("terms", "Terms of Service"), ("privacy", "Privacy Policy"),
                         ("aup", "Acceptable Use"), ("security", "Security"))))
        para("Not affiliated with Microsoft. Windows and Remote Desktop are trademarks of the "
             "Microsoft group of companies.", "footer")
        row = QHBoxLayout()
        row.addStretch()
        ok = QPushButton("OK")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row.addWidget(ok)
        body.addLayout(row)
        lay.addLayout(body)
        self.setFixedWidth(max(500, Banner().minimumWidth()))


class _UpdateBridge(QObject):
    found = Signal(str, str)


class _Bridge(QObject):
    log = Signal(str)
    window = Signal()
    exited = Signal(int, str, bool)
    cert = Signal(str)


class Controller(QObject):
    def __init__(self, app: QApplication, rdp: RdpFile | None, edit: bool):
        super().__init__()
        self.app = app
        self.from_file = rdp is not None and not edit
        self.main = MainDialog(rdp)
        self.main.connect_requested.connect(self.connect_to)
        self.main.open_requested.connect(self.open_path)
        self.main.finished.connect(self._main_closed)
        self._updates = _UpdateBridge()
        self._updates.found.connect(lambda v, u: show_update(self.main.update_notice, v, u))
        updates.check_async(self._updates.found.emit)
        self.session: Session | None = None
        self.connecting: ConnectingDialog | None = None
        self.creds: Credentials | None = None
        self.remember = False
        self.rdp: RdpFile | None = None
        self.watch_timer = QTimer(self)
        self.watch_timer.timeout.connect(self._check_downloads)
        self.watch_since = 0.0
        self.waiting_box: QMessageBox | None = None
        self._last_log = None
        self._compat = False
        if self.from_file:
            QTimer.singleShot(0, lambda: self.connect_to(rdp))
        else:
            self.main.show()

    def _main_closed(self, _):
        if not self.session:
            self.app.quit()

    def open_path(self, path: str):
        try:
            rdp = RdpFile.load(path)
        except (OSError, RdpError) as e:
            QMessageBox.critical(self.main, APP_TITLE, f"Couldn't open {path}:\n\n{e}")
            return
        self.main.load_file(rdp)

    # ---------- connect flow ----------
    def connect_to(self, rdp: RdpFile, error: str = ""):
        self.rdp = rdp
        left = rdp.token_seconds_left()
        if left is not None and left <= 0:
            self._token_expired(rdp)
            return
        computer = rdp.address
        file_user = rdp.get("username")
        last_user = store.recent_user(computer)  # the name last used successfully (may be DOMAIN\\user)
        user = file_user or last_user
        saved_user, saved = "", ""
        if not error:
            for candidate in dict.fromkeys(u for u in (last_user, file_user) if u):
                saved = store.get_password(computer, candidate)
                if saved:
                    saved_user = candidate
                    break
        if (self.creds and self.creds.password and not error
                and (not user or self.creds.username in (file_user, last_user))):
            creds = self.creds  # reuse within this run (e.g. after downloading a fresh file)
        elif saved:
            creds = Credentials(saved_user, saved)
        else:
            dlg = CredentialDialog(computer, user, error, self.main if self.main.isVisible() else None)
            dlg.setWindowIcon(app_icon())
            if not dlg.exec():
                self._back_to_main()
                return
            creds = dlg.credentials()
            self.remember = dlg.remember.isChecked()
        self.creds = creds
        self._compat = False
        self._start(rdp, creds)

    def _start(self, rdp: RdpFile, creds: Credentials):
        try:
            client = find_client()
            # WM_CLASS matches StartupWMClass in the desktop entry, so the session window shows as
            # "Zevonix Remote Connection" with our icon in the dock and Alt+Tab instead of "xfreerdp".
            args = build_args(rdp, creds, wm_class="zevonix-remote")
            if self._compat:
                args.append("-gfx")  # compatibility mode: no graphics pipeline
        except RdpError as e:
            QMessageBox.critical(self.main if self.main.isVisible() else None, APP_TITLE, str(e))
            self._back_to_main()
            return
        self.main.hide()
        self.connecting = ConnectingDialog(rdp.address)
        bridge = _Bridge()
        self._bridge = bridge
        bridge.log.connect(self.connecting.on_log)
        bridge.window.connect(self._on_window)
        bridge.exited.connect(self._on_exit)
        self.connecting.cancelled.connect(self._cancel)
        bridge.cert.connect(self._on_cert)
        self.session = Session(client, args, bridge.log.emit, bridge.window.emit, bridge.exited.emit,
                               on_cert=bridge.cert.emit)
        self._last_log = self.session.log_path
        try:
            self.session.start()
        except OSError as e:
            self.session = None
            QMessageBox.critical(None, APP_TITLE, f"Couldn't start FreeRDP:\n\n{e}")
            self._back_to_main()
            return
        self.connecting.show()
        # Fallback when the window can't be detected (no xdotool): assume up after 20 s.
        QTimer.singleShot(20000, lambda s=self.session: s is self.session and s and s.proc and
                          s.proc.poll() is None and self._on_window())

    def _on_cert(self, details: str):
        session = self.session
        if not session or not self.rdp:
            return
        dlg = CertDialog(self.rdp.computer, details, self.connecting)
        dlg.setWindowIcon(app_icon())
        session.answer_cert(dlg.choice if dlg.exec() else "N")

    def _cancel(self):
        if self.session:
            self.session.cancel()

    def _on_window(self):
        if self.connecting:
            self.connecting.hide()
        if self.session:
            self.session.connected = True
        if self.creds and self.remember and self.rdp:
            store.set_password(self.rdp.address, self.creds.username, self.creds.password)
            self.remember = False
        if self.rdp and self.creds:
            store.add_recent(self.rdp.address, self.creds.username)

    def _on_exit(self, code: int, log: str, connected: bool):
        if self.connecting:
            self.connecting.hide()
            self.connecting.deleteLater()
            self.connecting = None
        self.session = None
        outcome: Outcome = classify(log, code, connected)
        rdp = self.rdp
        if outcome.kind == "ok":
            self._back_to_main(finished=True)
        elif outcome.kind == "auth":
            failed_user = self.creds.username if self.creds else ""
            self.creds = None
            if rdp:
                for u in {rdp.get("username"), store.recent_user(rdp.address), failed_user} - {""}:
                    store.delete_password(rdp.address, u)
                self.connect_to(rdp, error="The logon attempt failed. The user name or password is incorrect.")
        elif outcome.kind == "compat" and rdp and self.creds and not self._compat:
            self._compat = True  # retry once without the graphics pipeline
            self._start(rdp, self.creds)
        elif outcome.kind == "token" and rdp:
            self._token_expired(rdp, outcome.message)
        else:
            self._error(outcome, log)

    def _error(self, outcome: Outcome, log: str):
        box = QMessageBox(QMessageBox.Critical, APP_TITLE, outcome.message, QMessageBox.Ok)
        box.setWindowIcon(app_icon())
        box.setText(f"<b>{outcome.title}</b>")
        box.setInformativeText(outcome.message)
        log_file = self._last_log
        box.setDetailedText("\n".join(log.splitlines()[-60:]) + (f"\n\nFull log: {log_file}" if log_file else ""))
        fit_buttons(box).exec()
        self._back_to_main()

    def _back_to_main(self, finished: bool = False):
        if self.from_file:
            self.app.quit()
            return
        self.main.show()
        self.main.raise_()

    # ---------- expired token: wait for a fresh download ----------
    def _token_expired(self, rdp: RdpFile, message: str = ""):
        at = rdp.token_expires_at()
        text = message or ("This connection file's gateway access expired at "
                           f"{time.strftime('%H:%M', time.localtime(at))}.")
        box = QMessageBox(QMessageBox.Warning, APP_TITLE, "", parent=None)
        box.setWindowIcon(app_icon())
        box.setText("<b>Connection file expired</b>")
        box.setInformativeText(text + "\n\nDownload a new connection file from the portal. "
                               "Choose \"Wait for download\" and it will connect as soon as the file arrives.")
        wait = box.addButton("Wait for download", QMessageBox.AcceptRole)
        open_btn = box.addButton("Open file...", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.setDefaultButton(wait)
        fit_buttons(box).exec()
        if box.clickedButton() is wait:
            self._wait_for_download()
        elif box.clickedButton() is open_btn:
            path, _ = QFileDialog.getOpenFileName(None, "Open", str(DOWNLOADS), "Remote Desktop Files (*.rdp)")
            if path:
                try:
                    self.connect_to(RdpFile.load(path))
                    return
                except (OSError, RdpError) as e:
                    QMessageBox.critical(None, APP_TITLE, str(e))
            self._back_to_main()
        else:
            self._back_to_main()

    def _wait_for_download(self):
        self.watch_since = time.time() - 2
        self.watch_timer.start(700)
        box = QMessageBox(QMessageBox.Information, APP_TITLE, "", QMessageBox.Cancel)
        box.setWindowIcon(app_icon())
        box.setText("<b>Waiting for a new file…</b>")
        box.setInformativeText("Download a new connection file from the portal into your Downloads "
                               "folder. The connection starts as soon as it arrives.")
        box.setModal(False)
        box.rejected.connect(self._stop_waiting)
        box.buttonClicked.connect(lambda _: self._stop_waiting(cancelled=True))
        self.waiting_box = box
        fit_buttons(box).show()

    def _stop_waiting(self, cancelled: bool = True):
        self.watch_timer.stop()
        box, self.waiting_box = self.waiting_box, None
        if box:
            box.hide()
            box.deleteLater()
            if cancelled:
                self._back_to_main()

    def _check_downloads(self):
        try:
            files = [p for p in DOWNLOADS.glob("*.rdp") if p.stat().st_mtime >= self.watch_since]
        except OSError:
            return
        if not files:
            return
        newest = max(files, key=lambda p: p.stat().st_mtime)
        try:
            rdp = RdpFile.load(newest)
        except (OSError, RdpError):
            return  # probably still being written; try again next tick
        self.watch_timer.stop()
        box, self.waiting_box = self.waiting_box, None
        if box:
            box.blockSignals(True)
            box.hide()
            box.deleteLater()
        if not self.from_file:
            self.main.load_file(rdp)
        self.connect_to(rdp)
