"""BHAVEN TALLY OBSERVER - runs on each observer PC.

A small pill-shaped overlay that shows PROGRAM / PREVIEW / NOT LIVE.
Gold border = connected to the controller. Grey border = not connected.

The overlay:
- Never takes keyboard focus.
- Stays above normal windows.
- Uses approximately 50% background opacity.
- Stays inside the available monitor area.
- Requests exclusion from supported Windows screen-capture methods.
"""

import asyncio
import ctypes
import logging
import os
import sys
import tempfile

from ctypes import wintypes

from PySide6.QtCore import (
    Qt, QThread, Signal, QPoint, QRectF, QLockFile, QObject
)

from PySide6.QtGui import (
    QPainter, QColor, QFont, QFontMetrics, QPen,
    QIcon, QPixmap, QAction, QGuiApplication
)

from PySide6.QtWidgets import (
    QApplication, QWidget, QMenu, QSystemTrayIcon,
    QDialog, QFormLayout, QComboBox, QLineEdit,
    QSpinBox, QCheckBox, QPushButton, QLabel,
    QVBoxLayout, QMessageBox
)

from config_manager import (
    ObserverConfigManager, OBS_IDS, setup_logging,
    validate_observer
)

from network_manager import ObserverLink


log = logging.getLogger("observer")


# ---------------------------------------------------------
# TALLY STATUS COLOURS
# ---------------------------------------------------------

LOOK = {
    "PROGRAM": ("#F0213F", "#FFFFFF", "PROGRAM"),
    "PREVIEW": ("#0FB8CB", "#FFFFFF", "PREVIEW"),
    "NOT_LIVE": ("#FFFFFF", "#D6508F", "NOT LIVE"),
    "ATEM_OFFLINE": ("#FF6FAE", "#FFFFFF", "ATEM OFFLINE"),
    "CONNECTION_LOST": ("#FFE3EE", "#E0193F", "CONNECTION LOST"),
}

GOLD = "#F5B700"
GREY = "#B5BCC9"


# ---------------------------------------------------------
# WINDOWS OVERLAY CONFIGURATION
# ---------------------------------------------------------

def make_noactivate(widget):
    """
    Configure the Windows floating overlay.

    - Prevent keyboard focus stealing.
    - Keep the overlay above normal windows.
    - Exclude it from supported Windows capture methods.
    """

    if sys.platform != "win32":
        return

    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)

        hwnd = wintypes.HWND(int(widget.winId()))

        # Extended window styles
        GWL_EXSTYLE = -20

        WS_EX_TOPMOST = 0x00000008
        WS_EX_NOACTIVATE = 0x08000000
        WS_EX_TOOLWINDOW = 0x00000080

        # Use pointer-sized functions where available.
        if hasattr(user32, "GetWindowLongPtrW"):
            get_window_long = user32.GetWindowLongPtrW
            set_window_long = user32.SetWindowLongPtrW
        else:
            get_window_long = user32.GetWindowLongW
            set_window_long = user32.SetWindowLongW

        get_window_long.argtypes = [
            wintypes.HWND,
            ctypes.c_int
        ]
        get_window_long.restype = ctypes.c_ssize_t

        set_window_long.argtypes = [
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_ssize_t
        ]
        set_window_long.restype = ctypes.c_ssize_t

        style = get_window_long(hwnd, GWL_EXSTYLE)

        new_style = (
            style
            | WS_EX_TOPMOST
            | WS_EX_NOACTIVATE
            | WS_EX_TOOLWINDOW
        )

        set_window_long(hwnd, GWL_EXSTYLE, new_style)

        # Keep the window above normal desktop windows.
        HWND_TOPMOST = wintypes.HWND(-1)

        user32.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT
        ]

        user32.SetWindowPos.restype = wintypes.BOOL

        SWP_NOSIZE = 0x0001
        SWP_NOMOVE = 0x0002
        SWP_NOACTIVATE = 0x0010
        SWP_SHOWWINDOW = 0x0040
        SWP_FRAMECHANGED = 0x0020

        user32.SetWindowPos(
            hwnd,
            HWND_TOPMOST,
            0, 0, 0, 0,
            SWP_NOMOVE
            | SWP_NOSIZE
            | SWP_NOACTIVATE
            | SWP_SHOWWINDOW
            | SWP_FRAMECHANGED
        )

        # Exclude the overlay from supported Windows captures.
        WDA_EXCLUDEFROMCAPTURE = 0x00000011

        user32.SetWindowDisplayAffinity.argtypes = [
            wintypes.HWND,
            wintypes.DWORD
        ]

        user32.SetWindowDisplayAffinity.restype = wintypes.BOOL

        result = user32.SetWindowDisplayAffinity(
            hwnd,
            WDA_EXCLUDEFROMCAPTURE
        )

        if result:
            log.info(
                "Windows overlay capture exclusion enabled"
            )
        else:
            error = ctypes.get_last_error()

            log.warning(
                "Windows capture exclusion failed. Error: %s",
                error
            )

    except Exception:
        log.exception(
            "Could not configure Windows overlay"
        )


# ---------------------------------------------------------
# WINDOWS STARTUP
# ---------------------------------------------------------

def set_autostart(enabled):

    if sys.platform != "win32":
        return

    import winreg

    name = "BhavenTallyObserver"

    if getattr(sys, "frozen", False):
        cmd = f'"{sys.executable}"'
    else:
        cmd = (
            f'"{sys.executable.replace("python.exe", "pythonw.exe")}" '
            f'"{os.path.abspath(__file__)}"'
        )

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_SET_VALUE
    ) as key:

        if enabled:
            winreg.SetValueEx(
                key, name, 0, winreg.REG_SZ, cmd
            )

        else:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------
# FLOATING OVERLAY
# ---------------------------------------------------------

class Overlay(QWidget):

    moved = Signal(int, int)
    menu_requested = Signal(QPoint)

    def __init__(self):

        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
            | Qt.NoDropShadowWindowHint
        )

        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)

        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.OpenHandCursor)

        # Larger pill and font.
        self.font_ = QFont(
            "Segoe UI",
            14,
            QFont.Bold
        )

        fm = QFontMetrics(self.font_)

        width = max(
            fm.horizontalAdvance(v[2])
            for v in LOOK.values()
        ) + 60

        self.setFixedSize(width, 50)

        self.state = "CONNECTION_LOST"
        self.connected = False
        self._grab = None

    def set_status(self, state, connected):

        self.state = (
            state if connected else "CONNECTION_LOST"
        )

        self.connected = connected

        self.update()

    def paintEvent(self, _e):

        bg, fg, words = LOOK[self.state]

        p = QPainter(self)

        p.setRenderHint(QPainter.Antialiasing)

        rect = QRectF(
            1.5,
            1.5,
            self.width() - 3,
            self.height() - 3
        )

        # Fully opaque border.
        p.setPen(
            QPen(
                QColor(GOLD if self.connected else GREY),
                3
            )
        )

        # Approximately 50% transparent background.
        background = QColor(bg)
        background.setAlpha(128)

        p.setBrush(background)

        p.drawRoundedRect(
            rect,
            rect.height() / 2,
            rect.height() / 2
        )

        # Fully opaque text.
        p.setPen(QColor(fg))
        p.setFont(self.font_)

        p.drawText(
            rect,
            Qt.AlignCenter,
            words
        )

        p.end()

    # -----------------------------------------------------
    # DRAGGING WITH DISPLAY BOUNDARY RESTRICTIONS
    # -----------------------------------------------------

    def mousePressEvent(self, e):

        if e.button() == Qt.LeftButton:

            self._grab = (
                e.globalPosition().toPoint()
                - self.frameGeometry().topLeft()
            )

            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):

        if self._grab is not None:

            target = (
                e.globalPosition().toPoint()
                - self._grab
            )

            screen = QGuiApplication.screenAt(
                target + QPoint(
                    self.width() // 2,
                    self.height() // 2
                )
            )

            if screen is None:
                screen = QGuiApplication.screenAt(
                    self.frameGeometry().center()
                )

            if screen is None:
                screen = QGuiApplication.primaryScreen()

            if screen is None:
                return

            area = screen.availableGeometry()

            x = max(
                area.left(),
                min(
                    target.x(),
                    area.right() - self.width() + 1
                )
            )

            y = max(
                area.top(),
                min(
                    target.y(),
                    area.bottom() - self.height() + 1
                )
            )

            self.move(x, y)

    def mouseReleaseEvent(self, e):

        if self._grab is not None:

            self._grab = None

            self.setCursor(Qt.OpenHandCursor)

            self.moved.emit(
                self.x(),
                self.y()
            )

    def contextMenuEvent(self, e):

        self.menu_requested.emit(
            e.globalPos()
        )

    # -----------------------------------------------------
    # RESTORE SAVED POSITION
    # -----------------------------------------------------

    def place(self, x, y):

        """Restore saved position inside an available monitor."""

        if x is not None and y is not None:

            point = QPoint(
                x + self.width() // 2,
                y + self.height() // 2
            )

            screen = QGuiApplication.screenAt(point)

            if screen is not None:

                area = screen.availableGeometry()

                x = max(
                    area.left(),
                    min(
                        x,
                        area.right() - self.width() + 1
                    )
                )

                y = max(
                    area.top(),
                    min(
                        y,
                        area.bottom() - self.height() + 1
                    )
                )

                self.move(x, y)

                return

        screen = QGuiApplication.primaryScreen()

        area = screen.availableGeometry()

        self.move(
            area.right() - self.width() - 24,
            area.top() + 24
        )


# ---------------------------------------------------------
# NETWORK CONNECTION THREAD
# ---------------------------------------------------------

class LinkThread(QThread):

    tally = Signal(str, object)
    conn = Signal(bool, str)
    identity = Signal(str)

    def __init__(self, observer_id, host, port):

        super().__init__()

        self.args = (
            observer_id,
            host,
            port
        )

        self.loop = None
        self.link = None

    def run(self):

        self.loop = asyncio.new_event_loop()

        asyncio.set_event_loop(self.loop)

        self.link = ObserverLink(
            *self.args,
            on_tally=lambda s, i: self.tally.emit(s, i),
            on_conn=lambda ok, d: self.conn.emit(ok, d),
            on_identity=lambda oid: self.identity.emit(oid)
        )

        try:

            self.loop.run_until_complete(
                self.link.run()
            )

        finally:

            self.loop.close()

    def stop(self):

        if (
            self.loop
            and self.link
            and self.loop.is_running()
        ):

            self.loop.call_soon_threadsafe(
                self.link.stop
            )

        self.wait(5000)


# ---------------------------------------------------------
# SETTINGS WINDOW STYLE
# ---------------------------------------------------------

STYLE = """
QDialog{background:#FFFFFF}
QLabel{color:#5A6A8C;font-size:14px}
QLabel#title{color:#F0213F;font:700 22px 'Bahnschrift','Segoe UI'}
QLabel#err{color:#F0213F;font-weight:600}
QLineEdit,QComboBox,QSpinBox{
    border:2px solid #CFF6FA;
    border-radius:10px;
    padding:7px 10px;
    font-size:15px;
    color:#5A6A8C;
    background:#FFFFFF
}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus{
    border-color:#12C4D6
}
QCheckBox{
    color:#5A6A8C;
    font-size:14px
}
QPushButton{
    background:#F0213F;
    color:#FFFFFF;
    border:0;
    border-radius:18px;
    padding:9px 22px;
    font:700 15px 'Segoe UI'
}
QPushButton#cancel{
    background:#EBFBFD;
    color:#0A8EA3
}
"""


# ---------------------------------------------------------
# OBSERVER SETTINGS DIALOG
# ---------------------------------------------------------

class SettingsDialog(QDialog):

    def __init__(self, cfg, first_run=False):

        super().__init__()

        self.setWindowTitle("Observer setup")
        self.setStyleSheet(STYLE)

        self.result_cfg = None
        self.cfg = dict(cfg)

        title = QLabel(
            "Who are you, and where's the controller?"
        )

        title.setObjectName("title")

        hint = QLabel(
            "Pick this PC's observer ID. Leave the controller "
            "address empty to discover it automatically on the same LAN.\n"
            "You can still enter a fixed IP if automatic discovery "
            "is blocked by your network."
        )

        self.id_box = QComboBox()
        self.id_box.addItems(OBS_IDS)
        self.id_box.setCurrentText(cfg["observer_id"])

        self.ip = QLineEdit(cfg["server_ip"])
        self.ip.setPlaceholderText(
            "Empty = automatic discovery"
        )

        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(
            cfg["server_port"] or 8765
        )

        self.auto = QCheckBox(
            "Start automatically when Windows starts"
        )

        self.auto.setChecked(cfg["autostart"])

        self.err = QLabel("")
        self.err.setObjectName("err")
        self.err.setWordWrap(True)

        form = QFormLayout()

        form.addRow("Observer ID", self.id_box)
        form.addRow("Controller PC address", self.ip)
        form.addRow("Port", self.port)

        ok = QPushButton("Save and connect")
        ok.setDefault(True)
        ok.clicked.connect(self._save)

        no = QPushButton(
            "Quit" if first_run else "Cancel"
        )

        no.setObjectName("cancel")
        no.clicked.connect(self.reject)

        lay = QVBoxLayout(self)

        for w in (title, hint):
            lay.addWidget(w)

        lay.addLayout(form)
        lay.addWidget(self.auto)
        lay.addWidget(self.err)
        lay.addWidget(ok)
        lay.addWidget(no)

        self.setMinimumWidth(420)

    def _save(self):

        new = dict(
            self.cfg,
            observer_id=self.id_box.currentText(),
            server_ip=self.ip.text(),
            server_port=self.port.value(),
            autostart=self.auto.isChecked()
        )

        clean, errors = validate_observer(
            new,
            require_server=False
        )

        if errors:

            self.err.setText(
                "\n".join(errors)
            )

            return

        self.result_cfg = clean

        self.accept()


# ---------------------------------------------------------
# TRAY ICON
# ---------------------------------------------------------

def tray_icon():

    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)

    p = QPainter(pm)

    p.setRenderHint(QPainter.Antialiasing)

    p.setBrush(QColor("#FF6FAE"))
    p.setPen(QPen(QColor("#FFFFFF"), 5))

    p.drawEllipse(6, 6, 52, 52)

    p.setBrush(QColor("#12C4D6"))
    p.setPen(Qt.NoPen)

    p.drawEllipse(22, 22, 20, 20)

    p.end()

    return QIcon(pm)


# ---------------------------------------------------------
# MAIN OBSERVER APPLICATION
# ---------------------------------------------------------

class ObserverApp(QObject):

    def __init__(self, app, mgr):

        super().__init__()

        self.app = app
        self.mgr = mgr
        self.thread = None

        self.state = "CONNECTION_LOST"
        self.connected = False
        self.detail = "Not connected yet"

        self.overlay = Overlay()

        self.overlay.moved.connect(
            self._save_pos
        )

        self.overlay.menu_requested.connect(
            self._menu
        )

        self.tray = QSystemTrayIcon(
            tray_icon(),
            self
        )

        self.hide_act = QAction(
            "Hide overlay",
            self
        )

        self.hide_act.triggered.connect(
            self.toggle
        )

        tray_menu = QMenu()

        tray_menu.addAction(self.hide_act)

        tray_menu.addAction(
            "Observer setup...",
            self.open_settings
        )

        tray_menu.addSeparator()

        tray_menu.addAction(
            "Quit",
            self.quit
        )

        self.tray.setContextMenu(tray_menu)

        self.tray.show()

    def start(self):

        c = self.mgr.cfg

        self.overlay.place(
            c["overlay_x"],
            c["overlay_y"]
        )

        self.overlay.show()

        make_noactivate(self.overlay)

        self._connect()

    def _connect(self):

        if self.thread:
            self.thread.stop()

        c = self.mgr.cfg

        self.state = "CONNECTION_LOST"
        self.connected = False

        self._refresh()

        self.thread = LinkThread(
            c["observer_id"],
            c["server_ip"],
            c["server_port"]
        )

        self.thread.tally.connect(
            self._on_tally
        )

        self.thread.conn.connect(
            self._on_conn
        )

        self.thread.identity.connect(
            self._on_identity
        )

        self.thread.start()

        log.info(
            "%s connecting using %s discovery",
            c["observer_id"],
            "manual controller IP"
            if c["server_ip"]
            else "automatic LAN"
        )

    def _on_tally(self, state, _inp):

        self.state = state

        self._refresh()

    def _on_identity(self, observer_id):

        self.mgr.cfg["observer_id"] = observer_id

        self.mgr.save()

        log.info(
            "Controller reassigned this PC to %s",
            observer_id
        )

    def _on_conn(self, ok, detail):

        self.connected = ok

        self.detail = (
            detail
            or (
                "Connected to the controller"
                if ok
                else "Not connected"
            )
        )

        self._refresh()

    def _refresh(self):

        self.overlay.set_status(
            self.state,
            self.connected
        )

        self.tray.setToolTip(
            f"{self.mgr.cfg['observer_id']}: "
            f"{LOOK[self.overlay.state][2].title()}. "
            f"{self.detail}"
        )

    def _save_pos(self, x, y):

        self.mgr.cfg["overlay_x"] = x
        self.mgr.cfg["overlay_y"] = y

        self.mgr.save()

    def toggle(self):

        if self.overlay.isVisible():

            self.overlay.hide()

            self.hide_act.setText(
                "Show overlay"
            )

        else:

            self.overlay.show()

            make_noactivate(self.overlay)

            self.hide_act.setText(
                "Hide overlay"
            )

    def _menu(self, pos):

        m = QMenu()

        m.addAction(
            "Hide overlay (bring it back from the tray icon)",
            self.toggle
        )

        m.addAction(
            "Observer setup...",
            self.open_settings
        )

        m.addSeparator()

        m.addAction(
            "Quit",
            self.quit
        )

        m.exec(pos)

    def open_settings(self, first_run=False):

        dlg = SettingsDialog(
            self.mgr.cfg,
            first_run=bool(first_run)
        )

        if dlg.exec() != QDialog.Accepted:
            return False

        was_auto = self.mgr.cfg["autostart"]

        dlg.result_cfg.update(
            overlay_x=self.mgr.cfg["overlay_x"],
            overlay_y=self.mgr.cfg["overlay_y"]
        )

        self.mgr.save(
            dlg.result_cfg
        )

        try:

            if (
                dlg.result_cfg["autostart"] != was_auto
                or dlg.result_cfg["autostart"]
            ):

                set_autostart(
                    dlg.result_cfg["autostart"]
                )

        except OSError as e:

            QMessageBox.warning(
                None,
                "Autostart",
                f"Couldn't change the Windows startup entry: {e}"
            )

        if self.overlay.isVisible() or not first_run:

            self._connect()

        return True

    def quit(self):

        if self.thread:
            self.thread.stop()

        self.tray.hide()

        self.app.quit()


# ---------------------------------------------------------
# APPLICATION ENTRY POINT
# ---------------------------------------------------------

def main():

    setup_logging("observer")

    app = QApplication(sys.argv)

    app.setQuitOnLastWindowClosed(False)

    lock = QLockFile(
        os.path.join(
            tempfile.gettempdir(),
            "bhaven_tally_observer.lock"
        )
    )

    if not lock.tryLock(200):

        QMessageBox.information(
            None,
            "Already running",
            "The observer overlay is already running on this PC."
        )

        return 0

    mgr = ObserverConfigManager()

    ctl = ObserverApp(
        app,
        mgr
    )

    if (
        not mgr.configured
        and not ctl.open_settings(first_run=True)
    ):

        return 0

    ctl.start()

    code = app.exec()

    lock.unlock()

    return code


if __name__ == "__main__":
    sys.exit(main())
