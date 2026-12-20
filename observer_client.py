"""BHAVEN TALLY OBSERVER - runs on each observer PC.

A small pill-shaped overlay that shows PROGRAM / PREVIEW / NOT LIVE.
Gold border = connected to the controller. Grey border = not connected.
It never takes keyboard focus, so it won't interrupt the game.
"""
import asyncio
import logging
import os
import sys
import tempfile

from PySide6.QtCore import Qt, QThread, Signal, QPoint, QRectF, QLockFile, QObject
from PySide6.QtGui import QPainter, QColor, QFont, QFontMetrics, QPen, QIcon, QPixmap, QAction, QGuiApplication
from PySide6.QtWidgets import (QApplication, QWidget, QMenu, QSystemTrayIcon, QDialog, QFormLayout, QComboBox,
                               QLineEdit, QSpinBox, QCheckBox, QPushButton, QLabel, QVBoxLayout, QMessageBox)

from config_manager import ObserverConfigManager, OBS_IDS, setup_logging, validate_observer
from network_manager import ObserverLink

log = logging.getLogger("observer")

# state: (background, text colour, words)
LOOK = {
    "PROGRAM":         ("#F0213F", "#FFFFFF", "PROGRAM"),
    "PREVIEW":         ("#0FB8CB", "#FFFFFF", "PREVIEW"),     # aqua. Want the classic green? change to #1FA84A
    "NOT_LIVE":        ("#FFFFFF", "#D6508F", "NOT LIVE"),
    "ATEM_OFFLINE":    ("#FF6FAE", "#FFFFFF", "ATEM OFFLINE"),
    "CONNECTION_LOST": ("#FFE3EE", "#E0193F", "CONNECTION LOST"),
}
GOLD, GREY = "#F5B700", "#B5BCC9"


def make_noactivate(widget):
    """Windows: never become the active window, so games keep keyboard focus."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = int(widget.winId())
        style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x00000080)   # NOACTIVATE | TOOLWINDOW
    except Exception:
        log.exception("Couldn't set no-activate style")


def set_autostart(enabled):
    if sys.platform != "win32":
        return
    import winreg
    name = "BhavenTallyObserver"
    if getattr(sys, "frozen", False):
        cmd = f'"{sys.executable}"'
    else:
        cmd = f'"{sys.executable.replace("python.exe", "pythonw.exe")}" "{os.path.abspath(__file__)}"'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                        winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass


class Overlay(QWidget):
    moved = Signal(int, int)
    menu_requested = Signal(QPoint)

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool |
                         Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.OpenHandCursor)
        self.font_ = QFont("Segoe UI", 11, QFont.Bold)
        fm = QFontMetrics(self.font_)
        width = max(fm.horizontalAdvance(v[2]) for v in LOOK.values()) + 48     # fixed size, no jumping
        self.setFixedSize(width, 38)
        self.state, self.connected, self._grab = "CONNECTION_LOST", False, None

    def set_status(self, state, connected):
        self.state, self.connected = state if connected else "CONNECTION_LOST", connected
        self.update()

    def paintEvent(self, _e):
        bg, fg, words = LOOK[self.state]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(1.5, 1.5, self.width() - 3, self.height() - 3)
        p.setPen(QPen(QColor(GOLD if self.connected else GREY), 3))
        p.setBrush(QColor(bg))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        p.setPen(QColor(fg))
        p.setFont(self.font_)
        p.drawText(rect, Qt.AlignCenter, words)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._grab = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._grab is not None:
            self.move(e.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, e):
        if self._grab is not None:
            self._grab = None
            self.setCursor(Qt.OpenHandCursor)
            self.moved.emit(self.x(), self.y())

    def contextMenuEvent(self, e):
        self.menu_requested.emit(e.globalPos())

    def place(self, x, y):
        """Restore the saved spot, but only if it is still on a connected screen."""
        if x is not None and y is not None:
            for s in QGuiApplication.screens():
                if s.availableGeometry().contains(QPoint(x + 10, y + 10)):
                    self.move(x, y)
                    return
        g = QGuiApplication.primaryScreen().availableGeometry()
        self.move(g.right() - self.width() - 24, g.top() + 24)


class LinkThread(QThread):
    tally = Signal(str, object)
    conn = Signal(bool, str)
    identity = Signal(str)

    def __init__(self, observer_id, host, port):
        super().__init__()
        self.args, self.loop, self.link = (observer_id, host, port), None, None

    def run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.link = ObserverLink(*self.args, on_tally=lambda s, i: self.tally.emit(s, i),
                                 on_conn=lambda ok, d: self.conn.emit(ok, d),
                                 on_identity=lambda oid: self.identity.emit(oid))
        try:
            self.loop.run_until_complete(self.link.run())
        finally:
            self.loop.close()

    def stop(self):
        if self.loop and self.link and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.link.stop)
        self.wait(5000)


STYLE = """
QDialog{background:#FFFFFF} QLabel{color:#5A6A8C;font-size:14px}
QLabel#title{color:#F0213F;font:700 22px 'Bahnschrift','Segoe UI'}
QLabel#err{color:#F0213F;font-weight:600}
QLineEdit,QComboBox,QSpinBox{border:2px solid #CFF6FA;border-radius:10px;padding:7px 10px;font-size:15px;color:#5A6A8C;background:#FFFFFF}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus{border-color:#12C4D6}
QCheckBox{color:#5A6A8C;font-size:14px}
QPushButton{background:#F0213F;color:#FFFFFF;border:0;border-radius:18px;padding:9px 22px;font:700 15px 'Segoe UI'}
QPushButton#cancel{background:#EBFBFD;color:#0A8EA3}
"""


class SettingsDialog(QDialog):
    def __init__(self, cfg, first_run=False):
        super().__init__()
        self.setWindowTitle("Observer setup")
        self.setStyleSheet(STYLE)
        self.result_cfg = None
        self.cfg = dict(cfg)
        title = QLabel("Who are you, and where's the controller?")
        title.setObjectName("title")
        hint = QLabel("Pick this PC's observer ID. Leave the controller address empty to discover it automatically on the same LAN.\n"
                      "You can still enter a fixed IP if automatic discovery is blocked by your network.")
        self.id_box = QComboBox(); self.id_box.addItems(OBS_IDS); self.id_box.setCurrentText(cfg["observer_id"])
        self.ip = QLineEdit(cfg["server_ip"]); self.ip.setPlaceholderText("Empty = automatic discovery")
        self.port = QSpinBox(); self.port.setRange(1024, 65535); self.port.setValue(cfg["server_port"] or 8765)
        self.auto = QCheckBox("Start automatically when Windows starts"); self.auto.setChecked(cfg["autostart"])
        self.err = QLabel(""); self.err.setObjectName("err"); self.err.setWordWrap(True)
        form = QFormLayout()
        form.addRow("Observer ID", self.id_box)
        form.addRow("Controller PC address", self.ip)
        form.addRow("Port", self.port)
        ok = QPushButton("Save and connect"); ok.setDefault(True); ok.clicked.connect(self._save)
        no = QPushButton("Quit" if first_run else "Cancel"); no.setObjectName("cancel"); no.clicked.connect(self.reject)
        lay = QVBoxLayout(self)
        for w in (title, hint):
            lay.addWidget(w)
        lay.addLayout(form); lay.addWidget(self.auto); lay.addWidget(self.err); lay.addWidget(ok); lay.addWidget(no)
        self.setMinimumWidth(420)

    def _save(self):
        new = dict(self.cfg, observer_id=self.id_box.currentText(), server_ip=self.ip.text(),
                   server_port=self.port.value(), autostart=self.auto.isChecked())
        clean, errors = validate_observer(new, require_server=False)
        if errors:
            self.err.setText("\n".join(errors))
            return
        self.result_cfg = clean
        self.accept()


def tray_icon():
    pm = QPixmap(64, 64); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#FF6FAE")); p.setPen(QPen(QColor("#FFFFFF"), 5)); p.drawEllipse(6, 6, 52, 52)
    p.setBrush(QColor("#12C4D6")); p.setPen(Qt.NoPen); p.drawEllipse(22, 22, 20, 20)
    p.end()
    return QIcon(pm)


class ObserverApp(QObject):
    def __init__(self, app, mgr):
        super().__init__()
        self.app, self.mgr, self.thread = app, mgr, None
        self.state, self.connected, self.detail = "CONNECTION_LOST", False, "Not connected yet"
        self.overlay = Overlay()
        self.overlay.moved.connect(self._save_pos)
        self.overlay.menu_requested.connect(self._menu)
        self.tray = QSystemTrayIcon(tray_icon(), self)
        self.hide_act = QAction("Hide overlay", self); self.hide_act.triggered.connect(self.toggle)
        tray_menu = QMenu()
        tray_menu.addAction(self.hide_act)
        tray_menu.addAction("Observer setup...", self.open_settings)
        tray_menu.addSeparator()
        tray_menu.addAction("Quit", self.quit)
        self.tray.setContextMenu(tray_menu)
        self.tray.show()

    def start(self):
        c = self.mgr.cfg
        self.overlay.place(c["overlay_x"], c["overlay_y"])
        self.overlay.show()
        make_noactivate(self.overlay)
        self._connect()

    def _connect(self):
        if self.thread:
            self.thread.stop()
        c = self.mgr.cfg
        self.state, self.connected = "CONNECTION_LOST", False
        self._refresh()
        self.thread = LinkThread(c["observer_id"], c["server_ip"], c["server_port"])
        self.thread.tally.connect(self._on_tally)
        self.thread.conn.connect(self._on_conn)
        self.thread.identity.connect(self._on_identity)
        self.thread.start()
        log.info("%s connecting using %s discovery", c["observer_id"], "manual controller IP" if c["server_ip"] else "automatic LAN")

    def _on_tally(self, state, _inp):
        self.state = state
        self._refresh()

    def _on_identity(self, observer_id):
        self.mgr.cfg["observer_id"] = observer_id
        self.mgr.save()
        log.info("Controller reassigned this PC to %s", observer_id)

    def _on_conn(self, ok, detail):
        self.connected, self.detail = ok, detail or ("Connected to the controller" if ok else "Not connected")
        self._refresh()

    def _refresh(self):
        self.overlay.set_status(self.state, self.connected)
        self.tray.setToolTip(f"{self.mgr.cfg['observer_id']}: {LOOK[self.overlay.state][2].title()}. {self.detail}")

    def _save_pos(self, x, y):
        self.mgr.cfg["overlay_x"], self.mgr.cfg["overlay_y"] = x, y
        self.mgr.save()

    def toggle(self):
        if self.overlay.isVisible():
            self.overlay.hide(); self.hide_act.setText("Show overlay")
        else:
            self.overlay.show(); make_noactivate(self.overlay); self.hide_act.setText("Hide overlay")

    def _menu(self, pos):
        m = QMenu()
        m.addAction("Hide overlay (bring it back from the tray icon)", self.toggle)
        m.addAction("Observer setup...", self.open_settings)
        m.addSeparator(); m.addAction("Quit", self.quit)
        m.exec(pos)

    def open_settings(self, first_run=False):
        dlg = SettingsDialog(self.mgr.cfg, first_run=bool(first_run))
        if dlg.exec() != QDialog.Accepted:
            return False
        was_auto = self.mgr.cfg["autostart"]
        dlg.result_cfg.update(overlay_x=self.mgr.cfg["overlay_x"], overlay_y=self.mgr.cfg["overlay_y"])
        self.mgr.save(dlg.result_cfg)
        try:
            if dlg.result_cfg["autostart"] != was_auto or dlg.result_cfg["autostart"]:
                set_autostart(dlg.result_cfg["autostart"])
        except OSError as e:
            QMessageBox.warning(None, "Autostart", f"Couldn't change the Windows startup entry: {e}")
        if self.overlay.isVisible() or not first_run:
            self._connect()
        return True

    def quit(self):
        if self.thread:
            self.thread.stop()
        self.tray.hide()
        self.app.quit()


def main():
    setup_logging("observer")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(os.path.join(tempfile.gettempdir(), "bhaven_tally_observer.lock"))
    if not lock.tryLock(200):
        QMessageBox.information(None, "Already running", "The observer overlay is already running on this PC.")
        return 0
    mgr = ObserverConfigManager()
    ctl = ObserverApp(app, mgr)
    if not mgr.configured and not ctl.open_settings(first_run=True):
        return 0
    ctl.start()
    code = app.exec()
    lock.unlock()
    return code


if __name__ == "__main__":
    sys.exit(main())
