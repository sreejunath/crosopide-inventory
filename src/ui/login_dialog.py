"""
Crosop Inventory - Authentication & Admin Security Dialogs
Handles login for Admin and Staff, and enforces initial Admin password change.
"""
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QFrame
)
from PySide6.QtCore import Qt
from ..database import authenticate_user, set_config, get_config, hash_password, get_connection

class ChangePasswordDialog(QDialog):
    def __init__(self, username, parent=None, is_mandatory=False):
        super().__init__(parent)
        self.username = username
        self.is_mandatory = is_mandatory
        self.setWindowTitle("Security Notice - Change Password")
        self.setFixedSize(410, 320)
        self.setStyleSheet("""
            QDialog { background-color: #FFFFFF; }
            QLabel { color: #1E293B; font-size: 13px; font-weight: 600; }
            QLineEdit {
                background-color: #F8FAFC;
                color: #0F172A;
                border: 1.5px solid #CBD5E1;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 13px;
            }
            QLineEdit:focus { border-color: #0066FF; background-color: #FFFFFF; }
        """)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 24, 24, 24)

        title = QLabel("Update Admin Password")
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #0D3B66;")
        layout.addWidget(title)

        if self.is_mandatory:
            msg = QLabel("For store security, you must change the default password ('Admin*26') before accessing the system.")
            msg.setWordWrap(True)
            msg.setStyleSheet("color: #B91C1C; font-weight: 700; font-size: 12px;")
            layout.addWidget(msg)

        layout.addWidget(QLabel("New Password:"))
        self.new_pass_edit = QLineEdit()
        self.new_pass_edit.setEchoMode(QLineEdit.Password)
        self.new_pass_edit.setPlaceholderText("Enter new secure password")
        layout.addWidget(self.new_pass_edit)

        layout.addWidget(QLabel("Confirm New Password:"))
        self.confirm_pass_edit = QLineEdit()
        self.confirm_pass_edit.setEchoMode(QLineEdit.Password)
        self.confirm_pass_edit.setPlaceholderText("Re-enter new password")
        self.confirm_pass_edit.returnPressed.connect(self.save_password)
        layout.addWidget(self.confirm_pass_edit)

        layout.addSpacing(8)

        btn_box = QHBoxLayout()
        btn_box.setSpacing(10)
        self.save_btn = QPushButton("Done ➔")
        self.save_btn.setFixedHeight(42)
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #0066FF;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 700;
                border-radius: 8px;
                border: none;
                padding: 0 18px;
            }
            QPushButton:hover { background-color: #0052CC; }
            QPushButton:pressed { background-color: #0040A8; }
        """)
        self.save_btn.clicked.connect(self.save_password)
        btn_box.addWidget(self.save_btn)

        if not self.is_mandatory:
            cancel_btn = QPushButton("Cancel")
            cancel_btn.setFixedHeight(42)
            cancel_btn.setCursor(Qt.PointingHandCursor)
            cancel_btn.setStyleSheet("""
                QPushButton {
                    background-color: #E2E8F0;
                    color: #1E293B;
                    font-size: 13px;
                    font-weight: 700;
                    border-radius: 8px;
                    border: none;
                    padding: 0 16px;
                }
                QPushButton:hover { background-color: #CBD5E1; }
            """)
            cancel_btn.clicked.connect(self.reject)
            btn_box.addWidget(cancel_btn)

        layout.addLayout(btn_box)

    def save_password(self):
        p1 = self.new_pass_edit.text().strip()
        p2 = self.confirm_pass_edit.text().strip()

        if not p1 or not p2:
            QMessageBox.warning(self, "Validation Error", "Please fill both password fields.")
            return

        if p1 != p2:
            QMessageBox.warning(self, "Mismatch", "New password and confirmation do not match.")
            return

        if len(p1) < 4:
            QMessageBox.warning(self, "Weak Password", "Password should be at least 4 characters long.")
            return

        if p1 == "Admin*26" or p1.lower() == "admin":
            QMessageBox.warning(self, "Insecure Password", "Please choose a secure password other than the default password.")
            return

        # Update in DB
        new_hash = hash_password(p1)
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("UPDATE users SET password_hash = ? WHERE username = ?", (new_hash, self.username))
        conn.commit()
        conn.close()

        set_config("admin_must_change_password", "0")
        QMessageBox.information(self, "Success", "Password updated successfully!")
        self.accept()


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Crosop Inventory - System Authentication")
        self.setFixedSize(400, 360)
        self.authenticated_user = None
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(12)

        # Header
        header = QLabel("Crosop Store")
        header.setStyleSheet("font-size: 22px; font-weight: 900; color: #0F172A; letter-spacing: 0.5px;")
        header.setAlignment(Qt.AlignCenter)
        layout.addWidget(header)

        sub = QLabel("ENTERPRISE STORE MANAGEMENT")
        sub.setStyleSheet("font-size: 11px; font-weight: 800; color: #2563EB; letter-spacing: 1px;")
        sub.setAlignment(Qt.AlignCenter)
        layout.addWidget(sub)

        layout.addSpacing(10)

        # Username
        layout.addWidget(QLabel("Username:"))
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("Enter username")
        layout.addWidget(self.username_edit)

        # Password
        layout.addWidget(QLabel("Password:"))
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setPlaceholderText("Enter password")
        self.password_edit.returnPressed.connect(self.attempt_login)
        layout.addWidget(self.password_edit)

        layout.addSpacing(10)

        # Login button
        self.login_btn = QPushButton("Sign In to Portal")
        self.login_btn.setFixedHeight(42)
        self.login_btn.setCursor(Qt.PointingHandCursor)
        self.login_btn.setStyleSheet("""
            QPushButton {
                background-color: #0066FF;
                color: #FFFFFF;
                font-size: 14px;
                font-weight: 700;
                border-radius: 8px;
                border: none;
            }
            QPushButton:hover { background-color: #0052CC; }
            QPushButton:pressed { background-color: #0040A8; }
        """)
        self.login_btn.clicked.connect(self.attempt_login)
        layout.addWidget(self.login_btn)

    def attempt_login(self):
        uname = self.username_edit.text().strip()
        pwd = self.password_edit.text().strip()

        if not uname or not pwd:
            QMessageBox.warning(self, "Required Fields", "Please enter username and password.")
            return

        user = authenticate_user(uname, pwd)
        if not user:
            QMessageBox.critical(self, "Access Denied", "Invalid username or password. Please verify credentials.")
            return

        # Check if Admin password must be changed
        if user['role'] == 'admin' and (pwd == 'Admin*26' or get_config("admin_must_change_password") == "1"):
            cp_dialog = ChangePasswordDialog(username=user['username'], parent=self, is_mandatory=True)
            if cp_dialog.exec() != QDialog.Accepted:
                return # Did not change password, reject login

        self.authenticated_user = user
        self.accept()

