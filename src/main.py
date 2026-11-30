"""
Crosop Inventory - Web Application Server & Browser Launcher
"Crosop Inventory by Crosopide Technologies"
Starts the local Store & Chairman web server (Port 5050) and navigates directly to the Web App.
"""
import sys
import os
import time
import socket
import subprocess
import threading
import webbrowser

# Ensure package import resolution
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QSystemTrayIcon, QMenu, QMessageBox
)
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QImage, QIcon, QAction
import base64

from src.database import init_db, get_config, get_connection, hash_password
from src.time_sync import time_server
from src.server import EmbeddedServerManager, get_host_recovery_code


def get_asset_path(filename: str) -> str:
    if getattr(sys, 'frozen', False):
        base_dir = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
        candidates = [
            os.path.join(base_dir, "src", "static", "assets", filename),
            os.path.join(base_dir, "static", "assets", filename),
            os.path.join(base_dir, filename),
        ]
        for p in candidates:
            if os.path.exists(p):
                return p
    return os.path.join(CURRENT_DIR, "static", "assets", filename)


def is_port_listening(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def wait_for_port(port: int, timeout_s: float = 5.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if is_port_listening(port):
            return True
        time.sleep(0.1)
    return False


def find_app_browser() -> str | None:
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.join(local_app, r"Google\Chrome\Application\chrome.exe"),
        os.path.join(local_app, r"Microsoft\Edge\Application\msedge.exe"),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None


def open_web_app(url: str):
    """Open the Store or Chairman web app in standalone browser app-mode (or default browser)."""
    browser = find_app_browser()
    if browser:
        try:
            subprocess.Popen([browser, f"--app={url}"], close_fds=True)
            return
        except Exception:
            pass
    webbrowser.open(url)


class WebLauncherWindow(QWidget):
    """Compact Web Server Hub & Tray Controller for Crosop Inventory Web App."""

    def __init__(self, server_mgr: EmbeddedServerManager, port: int):
        super().__init__()
        self.server_mgr = server_mgr
        self.port = port
        self.store_url = f"http://localhost:{port}/"
        self.lan_detective_url = f"{server_mgr.get_server_url()}/detective"
        self._force_quit = False
        self.tray = None
        self.setup_ui()
        self.setup_tray()

    def setup_ui(self):
        self.setWindowTitle("Crosop Inventory • Web Application Server")
        self.setFixedSize(460, 610)
        self.setObjectName("WebHubWindow")
        self.setStyleSheet("""
            QWidget#WebHubWindow { background-color: #FAF9F7; }
            QFrame#HubCard {
                background-color: #FFFFFF;
                border: 1.5px solid #FED7AA;
                border-radius: 16px;
            }
        """)

        logo_png = get_asset_path("crosopide_logo.png")
        if os.path.exists(logo_png):
            self.setWindowIcon(QIcon(logo_png))

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)

        card = QFrame()
        card.setObjectName("HubCard")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(22, 20, 22, 20)
        c_layout.setSpacing(10)

        logo_lbl = QLabel()
        logo_lbl.setAlignment(Qt.AlignCenter)
        logo_path = get_asset_path("crosopide_logo.jpg")
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path).scaled(220, 82, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_lbl.setPixmap(pix)
        else:
            logo_lbl.setText("CROSOPIDE TECHNOLOGIES")
            logo_lbl.setStyleSheet("font-size: 18px; font-weight: 800; color: #0F172A;")
        c_layout.addWidget(logo_lbl)

        title = QLabel("Crosop Inventory • Web Server Active")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #0F172A;")
        c_layout.addWidget(title)

        pill = QLabel(f"🟠 Store Web App Running at {self.store_url}")
        pill.setAlignment(Qt.AlignCenter)
        pill.setStyleSheet(
            "background-color: #FFF7ED; color: #C2410C; border: 1px solid #FED7AA; font-weight: 700; "
            "font-size: 12px; padding: 6px 12px; border-radius: 8px;"
        )
        c_layout.addWidget(pill)

        btn_store = QPushButton("🌐 Open Store Web App ➔")
        btn_store.setFixedHeight(44)
        btn_store.setCursor(Qt.PointingHandCursor)
        btn_store.setStyleSheet("""
            QPushButton {
                background-color: #EA580C; color: #FFFFFF;
                font-size: 14px; font-weight: 700; border-radius: 8px; border: none;
            }
            QPushButton:hover { background-color: #C2410C; }
        """)
        btn_store.clicked.connect(lambda: open_web_app(self.store_url))
        c_layout.addWidget(btn_store)

        btn_detective = QPushButton("🕵️ Open Chairman Detective (/detective)")
        btn_detective.setFixedHeight(40)
        btn_detective.setCursor(Qt.PointingHandCursor)
        btn_detective.setStyleSheet("""
            QPushButton {
                background-color: #18181B; color: #FFFFFF;
                font-size: 13px; font-weight: 700; border-radius: 8px; border: none;
            }
            QPushButton:hover { background-color: #27272A; }
        """)
        btn_detective.clicked.connect(lambda: open_web_app(f"http://localhost:{self.port}/detective"))
        c_layout.addWidget(btn_detective)

        qr_box = QFrame()
        qr_box.setStyleSheet("background-color: #FFF7ED; border: 1px solid #FED7AA; border-radius: 10px;")
        q_layout = QHBoxLayout(qr_box)
        q_layout.setContentsMargins(12, 10, 12, 10)
        q_layout.setSpacing(12)

        try:
            qr_b64 = self.server_mgr.get_qr_code_data()
            img = QImage.fromData(base64.b64decode(qr_b64))
            qr_lbl = QLabel()
            qr_lbl.setPixmap(QPixmap.fromImage(img).scaled(110, 110, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            q_layout.addWidget(qr_lbl)
        except Exception:
            pass

        info_v = QVBoxLayout()
        info_v.setSpacing(4)
        lbl_h = QLabel("Mobile / Chairman Wi-Fi Link")
        lbl_h.setStyleSheet("font-size: 12px; font-weight: 800; color: #1E293B;")
        lbl_u = QLabel(self.lan_detective_url)
        lbl_u.setWordWrap(True)
        lbl_u.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lbl_u.setStyleSheet("font-size: 12px; font-weight: 700; color: #C2410C;")
        lbl_s = QLabel("Keep this server running while using the Web App or Mobile App.")
        lbl_s.setWordWrap(True)
        lbl_s.setStyleSheet("font-size: 11px; color: #64748B;")
        info_v.addWidget(lbl_h)
        info_v.addWidget(lbl_u)
        info_v.addWidget(lbl_s)
        q_layout.addLayout(info_v, 1)
        c_layout.addWidget(qr_box)

        btn_recover = QPushButton("🔑 Forgot Login / Host Recovery Key")
        btn_recover.setFixedHeight(36)
        btn_recover.setCursor(Qt.PointingHandCursor)
        btn_recover.setStyleSheet("""
            QPushButton {
                background-color: #FFF7ED; color: #C2410C;
                font-size: 12px; font-weight: 700; border-radius: 8px; border: 1px solid #FDBA74;
            }
            QPushButton:hover { background-color: #FFEDD5; }
        """)
        btn_recover.clicked.connect(self.show_recovery_dialog)
        c_layout.addWidget(btn_recover)

        btn_quit = QPushButton("⏻ Stop Web Server & Exit")
        btn_quit.setFixedHeight(36)
        btn_quit.setCursor(Qt.PointingHandCursor)
        btn_quit.setStyleSheet("""
            QPushButton {
                background-color: #FEE2E2; color: #991B1B;
                font-size: 12px; font-weight: 700; border-radius: 8px; border: 1px solid #FECACA;
            }
            QPushButton:hover { background-color: #FECACA; }
        """)
        btn_quit.clicked.connect(self.quit_server)
        c_layout.addWidget(btn_quit)

        root.addWidget(card)

    def setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        logo_png = get_asset_path("crosopide_logo.png")
        icon = QIcon(logo_png) if os.path.exists(logo_png) else self.windowIcon()
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(f"Crosop Inventory Web Server ({self.store_url})")

        menu = QMenu()
        act_store = QAction("Open Store Web App", self)
        act_store.triggered.connect(lambda: open_web_app(self.store_url))
        menu.addAction(act_store)

        act_det = QAction("Open Chairman Detective", self)
        act_det.triggered.connect(lambda: open_web_app(f"http://localhost:{self.port}/detective"))
        menu.addAction(act_det)

        act_show = QAction("Show Server Hub", self)
        act_show.triggered.connect(self.showNormal)
        menu.addAction(act_show)

        act_rec = QAction("Forgot Login / Recovery Key", self)
        act_rec.triggered.connect(self.show_recovery_dialog)
        menu.addAction(act_rec)

        menu.addSeparator()
        act_quit = QAction("Stop Server & Exit", self)
        act_quit.triggered.connect(self.quit_server)
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.showNormal() if reason == QSystemTrayIcon.DoubleClick else None
        )
        self.tray.show()

    def closeEvent(self, event):
        if not self._force_quit and self.tray and self.tray.isVisible():
            self.hide()
            self.tray.showMessage(
                "Crosop Inventory Web Server",
                f"Web server stays active at {self.store_url}. Right-click tray icon to exit.",
                QSystemTrayIcon.Information,
                2500,
            )
            event.ignore()
            return
        event.accept()

    def show_recovery_dialog(self):
        code = get_host_recovery_code()
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT username, full_name, role, is_active FROM users ORDER BY id ASC"
            ).fetchall()
        finally:
            conn.close()

        acct_lines = [
            f"• {r['username']} ({r['role'].upper()} - {r['full_name']})"
            + ("" if r['is_active'] else " [Disabled]")
            for r in rows
        ]
        accounts_text = "\n".join(acct_lines) if acct_lines else "• admin (ADMIN)"

        box = QMessageBox(self)
        box.setWindowTitle("Crosop Account Recovery")
        box.setIcon(QMessageBox.Information)
        box.setText(
            f"Host Recovery Key:  {code}\n\n"
            "Paste this 6-digit key into 'Forgot Username or Password?' on the Web Login page "
            "to look up usernames or set a new password.\n\n"
            f"Registered Accounts:\n{accounts_text}"
        )
        btn_reset = box.addButton("Reset Admin to Admin*26", QMessageBox.ActionRole)
        box.addButton("Close", QMessageBox.AcceptRole)
        box.exec()

        if box.clickedButton() == btn_reset:
            confirm = QMessageBox.question(
                self,
                "Confirm Admin Reset",
                "Reset 'admin' password back to default ('Admin*26') and require a new password on next login?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if confirm == QMessageBox.Yes:
                conn = get_connection()
                try:
                    conn.execute(
                        "UPDATE users SET password_hash = ?, is_active = 1 WHERE username = 'admin'",
                        (hash_password("Admin*26"),),
                    )
                    conn.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('admin_must_change_password', '1')")
                    conn.commit()
                finally:
                    conn.close()
                QMessageBox.information(
                    self,
                    "Admin Reset Complete",
                    "Username: admin\nTemporary Password: Admin*26\n\nSign in on the Web App to set your new password.",
                )

    def quit_server(self):
        self._force_quit = True
        if self.tray:
            self.tray.hide()
        self.server_mgr.stop()
        QApplication.quit()


def main():
    # 1. Initialize local database
    init_db()
    try:
        port = int(get_config("server_port", "5050"))
    except Exception:
        port = 5050

    store_url = f"http://localhost:{port}/"

    # 2. If server is already running (double-clicked exe again), just navigate to Web App
    if is_port_listening(port):
        open_web_app(store_url)
        return

    # 3. Start embedded Flask web server & background Google time sync
    server_mgr = EmbeddedServerManager.get_instance()
    server_mgr.start(port=port)
    wait_for_port(port, timeout_s=5.0)
    threading.Thread(target=time_server.sync, daemon=True).start()

    # 4. Initialize Server Hub + Tray and navigate straight to the Web App
    app = QApplication(sys.argv)
    app.setApplicationName("Crosop Inventory")
    app.setOrganizationName("Crosopide Technologies")
    app.setQuitOnLastWindowClosed(False)

    hub = WebLauncherWindow(server_mgr, port)
    hub.show()
    hub.showMinimized()

    QTimer.singleShot(150, lambda: open_web_app(store_url))

    exit_code = app.exec()
    server_mgr.stop()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
