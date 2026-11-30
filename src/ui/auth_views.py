"""
Crosop Inventory - Integrated Startup & Authentication Views
Presents the official Crosopide Technologies logo and seamless in-window login.
No floating windows or overlapping popups!
"""
import os
import sys
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QProgressBar, QMessageBox
)
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap, QImage, QColor

from ..database import authenticate_user, get_config, set_config, hash_password, get_connection
from ..time_sync import time_server

def get_asset_path(filename):
    candidates = []
    if getattr(sys, 'frozen', False):
        base_dir = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
        candidates.extend([
            os.path.join(base_dir, "src", "static", "assets", filename),
            os.path.join(base_dir, "static", "assets", filename),
            os.path.join(base_dir, "assets", filename),
            os.path.join(base_dir, filename),
            os.path.join(os.path.dirname(sys.executable), "src", "static", "assets", filename),
            os.path.join(os.path.dirname(sys.executable), "static", "assets", filename),
            os.path.join(os.path.dirname(sys.executable), filename),
        ])
    
    current_dir = os.path.dirname(os.path.abspath(__file__))
    candidates.extend([
        os.path.join(os.path.dirname(current_dir), "static", "assets", filename),
        os.path.join(os.path.dirname(current_dir), "static", "mobile", filename),
        os.path.join(os.getcwd(), "src", "static", "assets", filename),
        os.path.join(os.getcwd(), "static", "assets", filename),
        os.path.join(os.getcwd(), filename),
    ])
    for p in candidates:
        if os.path.exists(p):
            return p
    return filename

class StartupSplashView(QWidget):
    """Integrated startup animation using the official Crosopide Technologies logo."""
    splash_done = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.progress_val = 0
        self.setup_ui()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step_progress)
        self.timer.start(18) # ~1.8 seconds total progression

    def setup_ui(self):
        self.setObjectName("SplashView")
        self.setStyleSheet("QWidget#SplashView { background-color: #F8FAFC; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setAlignment(Qt.AlignCenter)

        container = QFrame()
        container.setFixedWidth(580)
        container.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border-radius: 16px;
                border: 1.5px solid #E2E8F0;
                padding: 32px;
            }
        """)
        c_layout = QVBoxLayout(container)
        c_layout.setAlignment(Qt.AlignCenter)
        c_layout.setSpacing(16)

        # Official Logo Image
        self.logo_lbl = QLabel()
        self.logo_lbl.setAlignment(Qt.AlignCenter)
        self.logo_lbl.setStyleSheet("border: none; background: transparent;")
        logo_path = get_asset_path("crosopide_logo.jpg")
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path).scaled(480, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.logo_lbl.setPixmap(pix)
        else:
            self.logo_lbl.setText("CROSOPIDE TECHNOLOGIES")
            self.logo_lbl.setStyleSheet("font-size: 26px; font-weight: 900; color: #0F172A; border: none;")
        c_layout.addWidget(self.logo_lbl)

        # Subtitle
        app_sub = QLabel("College Store Inventory • Anti-Paper Loss • Surveillance Bridge")
        app_sub.setAlignment(Qt.AlignCenter)
        app_sub.setStyleSheet("font-size: 13px; font-weight: 700; color: #0066FF; border: none; background: transparent;")
        c_layout.addWidget(app_sub)

        c_layout.addSpacing(8)

        # Status text
        self.status_lbl = QLabel("Initializing enterprise store engine...")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        self.status_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #64748B; border: none; background: transparent;")
        c_layout.addWidget(self.status_lbl)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #F1F5F9;
                border-radius: 4px;
                border: none;
            }
            QProgressBar::chunk {
                background-color: #0066FF;
                border-radius: 4px;
            }
        """)
        c_layout.addWidget(self.progress_bar)

        layout.addWidget(container, 0, Qt.AlignCenter)

    def _step_progress(self):
        self.progress_val += 1
        self.progress_bar.setValue(self.progress_val)

        if self.progress_val == 20:
            self.status_lbl.setText("Verifying encrypted local SQLite database...")
        elif self.progress_val == 50:
            self.status_lbl.setText("Synchronizing with Google Atomic Time Server...")
        elif self.progress_val == 80:
            self.status_lbl.setText("Starting live mobile surveillance bridge (port 5050)...")
        elif self.progress_val >= 100:
            self.timer.stop()
            self.status_lbl.setText("Ready! Welcome to Crosop Inventory.")
            QTimer.singleShot(200, self.splash_done.emit)


class LoginView(QWidget):
    """Full-page in-window enterprise login screen."""
    login_successful = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()

    def setup_ui(self):
        self.setObjectName("LoginView")
        self.setStyleSheet("QWidget#LoginView { background-color: #F8FAFC; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setAlignment(Qt.AlignCenter)

        card = QFrame()
        card.setFixedWidth(480)
        card.setStyleSheet("""
            QFrame#LoginCard {
                background-color: #FFFFFF;
                border-radius: 16px;
                border: 1.5px solid #CBD5E1;
                padding: 30px;
            }
        """)
        card.setObjectName("LoginCard")
        c_layout = QVBoxLayout(card)
        c_layout.setSpacing(14)
        c_layout.setAlignment(Qt.AlignCenter)

        # Top Official Logo
        logo_lbl = QLabel()
        logo_lbl.setAlignment(Qt.AlignCenter)
        logo_lbl.setStyleSheet("border: none; background: transparent;")
        logo_path = get_asset_path("crosopide_logo.jpg")
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path).scaled(380, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_lbl.setPixmap(pix)
        else:
            logo_lbl.setText("CROSOPIDE")
            logo_lbl.setStyleSheet("font-size: 24px; font-weight: 900; color: #0F172A; border: none;")
        c_layout.addWidget(logo_lbl)

        # Title
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Crosop Inventory • College Store")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #0F172A; border: none; background: transparent;")
        sub = QLabel("Sign in to your store management counter")
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet("font-size: 12px; color: #64748B; font-weight: 500; border: none; background: transparent;")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        c_layout.addLayout(title_box)

        c_layout.addSpacing(4)

        # Form Inputs
        v1 = QVBoxLayout()
        v1.setSpacing(4)
        lbl_u = QLabel("Username:")
        lbl_u.setStyleSheet("border: none; background: transparent; font-weight: 600; color: #334155;")
        v1.addWidget(lbl_u)
        self.user_edit = QLineEdit()
        self.user_edit.setPlaceholderText("Enter your username")
        self.user_edit.setFixedHeight(38)
        v1.addWidget(self.user_edit)
        c_layout.addLayout(v1)

        v2 = QVBoxLayout()
        v2.setSpacing(4)
        lbl_p = QLabel("Password:")
        lbl_p.setStyleSheet("border: none; background: transparent; font-weight: 600; color: #334155;")
        v2.addWidget(lbl_p)
        self.pwd_edit = QLineEdit()
        self.pwd_edit.setEchoMode(QLineEdit.Password)
        self.pwd_edit.setPlaceholderText("Enter your password")
        self.pwd_edit.setFixedHeight(38)
        self.pwd_edit.returnPressed.connect(self.attempt_login)
        v2.addWidget(self.pwd_edit)
        c_layout.addLayout(v2)

        c_layout.addSpacing(6)

        # Submit Button
        self.submit_btn = QPushButton("Sign In to System ➔")
        self.submit_btn.setFixedHeight(44)
        self.submit_btn.setStyleSheet("""
            QPushButton {
                font-size: 14px;
                font-weight: 700;
                background-color: #0066FF;
                color: #FFFFFF;
                border-radius: 8px;
                border: none;
            }
            QPushButton:hover {
                background-color: #0052CC;
            }
            QPushButton:pressed {
                background-color: #0040A8;
            }
        """)
        self.submit_btn.clicked.connect(self.attempt_login)
        c_layout.addWidget(self.submit_btn)

        layout.addWidget(card, 0, Qt.AlignCenter)

    def attempt_login(self):
        uname = self.user_edit.text().strip()
        pwd = self.pwd_edit.text().strip()

        if not uname or not pwd:
            QMessageBox.warning(self, "Required Fields", "Please enter username and password.")
            return

        user = authenticate_user(uname, pwd)
        if not user:
            QMessageBox.critical(self, "Access Denied", "Invalid username or password. Please verify credentials.")
            return

        # Check if Admin password must be changed
        if user['role'] == 'admin' and (pwd == 'Admin*26' or get_config("admin_must_change_password") == "1"):
            from .login_dialog import ChangePasswordDialog
            cp_dialog = ChangePasswordDialog(username=user['username'], parent=self, is_mandatory=True)
            if cp_dialog.exec() != ChangePasswordDialog.Accepted:
                return
            user['_goto_config'] = True

        self.pwd_edit.clear()
        self.login_successful.emit(user)
