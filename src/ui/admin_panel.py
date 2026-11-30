"""
Crosop Inventory - Enterprise SaaS Admin Panel
Spacious, modern administration view for user management, pricing, paper audits, and surveillance bridge.
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QComboBox,
    QSpinBox, QDoubleSpinBox, QHeaderView, QMessageBox, QFrame,
    QStackedWidget, QDialog
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QImage
import base64

from ..database import (
    get_connection, get_config, set_config, hash_password
)
from ..time_sync import time_server
from ..server import EmbeddedServerManager

class AdminPanelWidget(QWidget):
    config_changed = Signal()

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.server_mgr = EmbeddedServerManager.get_instance()
        self.setup_ui()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(16)

        # Top Section Header
        header_card = QFrame()
        header_card.setObjectName("SaasCard")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(16, 12, 16, 12)

        icon_lbl = QLabel("🛡️")
        icon_lbl.setStyleSheet("font-size: 24px;")
        h_layout.addWidget(icon_lbl)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        admin_title = QLabel("System Administration & Configuration")
        admin_title.setStyleSheet("font-size: 16px; font-weight: 800; color: #0F172A;")
        admin_sub = QLabel("Manage staff credentials, store pricing, paper stock parameters, and live mobile bridge")
        admin_sub.setStyleSheet("font-size: 12px; color: #64748B;")
        title_box.addWidget(admin_title)
        title_box.addWidget(admin_sub)
        h_layout.addLayout(title_box)

        h_layout.addStretch()
        main_layout.addWidget(header_card)

        # Sub Navigation Bar (Modern Pill Buttons instead of ugly cramped tabs!)
        sub_nav_frame = QFrame()
        sub_nav_layout = QHBoxLayout(sub_nav_frame)
        sub_nav_layout.setContentsMargins(0, 0, 0, 0)
        sub_nav_layout.setSpacing(8)

        self.nav_buttons = []
        tabs_info = [
            ("👥 Staff Accounts", 0),
            ("⚙️ Pricing & Paper Stock", 1),
            ("📡 Mobile Bridge & QR", 2),
            ("📝 Restock Requests", 3),
            ("🔒 Security & Password", 4)
        ]

        for label, idx in tabs_info:
            btn = QPushButton(label)
            btn.setObjectName("BtnSecondary")
            btn.setCheckable(True)
            btn.setFixedHeight(36)
            btn.clicked.connect(lambda _, index=idx: self.switch_admin_tab(index))
            sub_nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        sub_nav_layout.addStretch()
        main_layout.addWidget(sub_nav_frame)

        # Content Stacked Widget
        self.stack = QStackedWidget()

        # Page 0: Staff Management
        self.page_staff = QWidget()
        self.setup_staff_page()
        self.stack.addWidget(self.page_staff)

        # Page 1: Pricing & Paper
        self.page_pricing = QWidget()
        self.setup_pricing_page()
        self.stack.addWidget(self.page_pricing)

        # Page 2: Mobile Server
        self.page_server = QWidget()
        self.setup_server_page()
        self.stack.addWidget(self.page_server)

        # Page 3: Request Approvals
        self.page_requests = QWidget()
        self.setup_requests_page()
        self.stack.addWidget(self.page_requests)

        # Page 4: Security
        self.page_security = QWidget()
        self.setup_security_page()
        self.stack.addWidget(self.page_security)

        main_layout.addWidget(self.stack, 1)

        # Set first tab active
        self.switch_admin_tab(0)

    def switch_admin_tab(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self.nav_buttons):
            if i == idx:
                btn.setStyleSheet("background-color: #1E40AF; color: #FFFFFF; font-weight: 700; border: none;")
                btn.setChecked(True)
            else:
                btn.setStyleSheet("background-color: #FFFFFF; color: #334155; font-weight: 600; border: 1px solid #CBD5E1;")
                btn.setChecked(False)

        if idx == 0:
            self.load_users_table()
        elif idx == 2:
            self.refresh_qr_code()
        elif idx == 3:
            self.load_approvals()

    # ---------------- 1. STAFF MANAGEMENT ----------------
    def setup_staff_page(self):
        layout = QVBoxLayout(self.page_staff)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        # Form Card
        form_card = QFrame()
        form_card.setObjectName("SaasCard")
        form_layout = QVBoxLayout(form_card)

        form_title = QLabel("Register New Staff Account")
        form_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #0F172A; margin-bottom: 6px;")
        form_layout.addWidget(form_title)

        grid = QGridLayout()
        grid.setSpacing(10)

        # Row 1
        v1 = QVBoxLayout()
        v1.addWidget(QLabel("Full Name:"))
        self.staff_fullname_edit = QLineEdit()
        self.staff_fullname_edit.setPlaceholderText("e.g. Ramesh Kumar")
        v1.addWidget(self.staff_fullname_edit)
        grid.addLayout(v1, 0, 0)

        v2 = QVBoxLayout()
        v2.addWidget(QLabel("Phone Number:"))
        self.staff_phone_edit = QLineEdit()
        self.staff_phone_edit.setPlaceholderText("+91 9876543210")
        v2.addWidget(self.staff_phone_edit)
        grid.addLayout(v2, 0, 1)

        v3 = QVBoxLayout()
        v3.addWidget(QLabel("Role:"))
        self.staff_role_combo = QComboBox()
        self.staff_role_combo.addItems(["staff", "admin"])
        v3.addWidget(self.staff_role_combo)
        grid.addLayout(v3, 0, 2)

        # Row 2
        v4 = QVBoxLayout()
        v4.addWidget(QLabel("Login Username:"))
        self.staff_user_edit = QLineEdit()
        self.staff_user_edit.setPlaceholderText("Unique username")
        v4.addWidget(self.staff_user_edit)
        grid.addLayout(v4, 1, 0)

        v5 = QVBoxLayout()
        v5.addWidget(QLabel("Login Password:"))
        self.staff_pwd_edit = QLineEdit()
        self.staff_pwd_edit.setEchoMode(QLineEdit.Password)
        self.staff_pwd_edit.setPlaceholderText("Temporary password")
        v5.addWidget(self.staff_pwd_edit)
        grid.addLayout(v5, 1, 1)

        v6 = QVBoxLayout()
        v6.addWidget(QLabel(" ")) # spacing
        self.add_staff_btn = QPushButton("➕ Register User")
        self.add_staff_btn.setFixedHeight(36)
        self.add_staff_btn.clicked.connect(self.create_staff_user)
        v6.addWidget(self.add_staff_btn)
        grid.addLayout(v6, 1, 2)

        form_layout.addLayout(grid)
        layout.addWidget(form_card)

        # Staff Table Card
        table_card = QFrame()
        table_card.setObjectName("SaasCard")
        t_layout = QVBoxLayout(table_card)

        tbl_title = QLabel("Active Staff Roster & Permissions")
        tbl_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #0F172A; margin-bottom: 6px;")
        t_layout.addWidget(tbl_title)

        self.users_table = QTableWidget()
        self.users_table.setColumnCount(6)
        self.users_table.setHorizontalHeaderLabels(["ID", "Username", "Full Name", "Role", "Phone", "Action"])
        
        # Generous column sizing so NO text clipping occurs!
        self.users_table.setColumnWidth(0, 60)
        self.users_table.setColumnWidth(1, 140)
        self.users_table.setColumnWidth(2, 220)
        self.users_table.setColumnWidth(3, 110)
        self.users_table.setColumnWidth(4, 160)
        self.users_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.users_table.verticalHeader().setDefaultSectionSize(44)
        t_layout.addWidget(self.users_table)

        layout.addWidget(table_card, 1)

    def load_users_table(self):
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, username, full_name, role, phone, is_active FROM users ORDER BY id ASC")
        rows = cur.fetchall()
        conn.close()

        self.users_table.setRowCount(len(rows))
        for r_idx, u in enumerate(rows):
            self.users_table.setItem(r_idx, 0, QTableWidgetItem(str(u['id'])))
            
            uname_item = QTableWidgetItem(u['username'])
            uname_item.setFont(self.font())
            self.users_table.setItem(r_idx, 1, uname_item)
            
            self.users_table.setItem(r_idx, 2, QTableWidgetItem(u['full_name']))

            role_item = QTableWidgetItem(u['role'].upper())
            if u['role'] == 'admin':
                role_item.setForeground(Qt.darkBlue)
            self.users_table.setItem(r_idx, 3, role_item)

            self.users_table.setItem(r_idx, 4, QTableWidgetItem(u['phone'] or "-"))

            btn_box = QWidget()
            h = QHBoxLayout(btn_box)
            h.setContentsMargins(6, 4, 6, 4)

            btn = QPushButton("Deactivate" if u['is_active'] else "Activate")
            btn.setFixedHeight(30)
            if u['username'] == 'admin':
                btn.setEnabled(False)
                btn.setText("Super Admin")
                btn.setObjectName("BtnSecondary")
            else:
                if u['is_active']:
                    btn.setObjectName("BtnDanger")
                else:
                    btn.setObjectName("BtnSuccess")
            btn.clicked.connect(lambda _, uid=u['id'], act=u['is_active']: self.toggle_user_status(uid, act))
            h.addWidget(btn)

            self.users_table.setCellWidget(r_idx, 5, btn_box)

    def create_staff_user(self):
        full_name = self.staff_fullname_edit.text().strip()
        phone = self.staff_phone_edit.text().strip()
        uname = self.staff_user_edit.text().strip()
        pwd = self.staff_pwd_edit.text().strip()
        role = self.staff_role_combo.currentText()

        if not full_name or not uname or not pwd:
            QMessageBox.warning(self, "Validation Error", "Please provide Full Name, Username, and Password.")
            return

        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT id FROM users WHERE username = ?", (uname,))
        if cur.fetchone():
            conn.close()
            QMessageBox.warning(self, "Conflict", f"Username '{uname}' already exists. Please choose another.")
            return

        p_hash = hash_password(pwd)
        now_str = time_server.get_datetime_str()
        cur.execute("""
        INSERT INTO users (username, password_hash, full_name, role, phone, created_at, is_active)
        VALUES (?, ?, ?, ?, ?, ?, 1)
        """, (uname, p_hash, full_name, role, phone, now_str))
        conn.commit()
        conn.close()

        QMessageBox.information(self, "Registered", f"User '{uname}' registered successfully.")
        self.staff_fullname_edit.clear()
        self.staff_phone_edit.clear()
        self.staff_user_edit.clear()
        self.staff_pwd_edit.clear()
        self.load_users_table()

    def toggle_user_status(self, user_id, current_active):
        new_val = 0 if current_active else 1
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_val, user_id))
        conn.commit()
        conn.close()
        self.load_users_table()

    # ---------------- 2. PRICING & PAPER CONFIG ----------------
    def setup_pricing_page(self):
        layout = QVBoxLayout(self.page_pricing)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("SaasCard")
        c_layout = QVBoxLayout(card)

        title = QLabel("Store Operational & Anti-Paper Loss Configuration")
        title.setStyleSheet("font-size: 15px; font-weight: 800; color: #0F172A; margin-bottom: 6px;")
        c_layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(16)

        # College Name
        v1 = QVBoxLayout()
        v1.addWidget(QLabel("College Name (Displayed on Header & Mobile):"))
        self.college_name_edit = QLineEdit(get_config("college_name", "Crosop College Central Store"))
        v1.addWidget(self.college_name_edit)
        grid.addLayout(v1, 0, 0)

        # Cost per copy
        v2 = QVBoxLayout()
        v2.addWidget(QLabel("Cost Per Copy (Paid Photocopy Rate in ₹):"))
        self.copy_price_spin = QDoubleSpinBox()
        self.copy_price_spin.setRange(0.25, 50.0)
        self.copy_price_spin.setSingleStep(0.25)
        self.copy_price_spin.setValue(float(get_config("cost_per_copy", "1.50")))
        v2.addWidget(self.copy_price_spin)
        grid.addLayout(v2, 0, 1)

        # Store Paper Stock
        v3 = QVBoxLayout()
        v3.addWidget(QLabel("Paper Stock in Store (Total Available Sheets):"))
        self.paper_stock_spin = QSpinBox()
        self.paper_stock_spin.setRange(0, 1000000)
        self.paper_stock_spin.setSingleStep(500)
        self.paper_stock_spin.setValue(int(get_config("paper_stock_sheets", "5000")))
        v3.addWidget(self.paper_stock_spin)
        grid.addLayout(v3, 1, 0)

        # Store Keeper Phone Number
        v4 = QVBoxLayout()
        v4.addWidget(QLabel("Store Keeper Phone Number (Mobile App 1-Tap Call):"))
        self.keeper_phone_edit = QLineEdit(get_config("store_keeper_phone", "+91 9876543210"))
        v4.addWidget(self.keeper_phone_edit)
        grid.addLayout(v4, 1, 1)

        # Store Keeper Name
        v5 = QVBoxLayout()
        v5.addWidget(QLabel("Store Keeper Name:"))
        self.keeper_name_edit = QLineEdit(get_config("store_keeper_name", "Senior Store Keeper"))
        v5.addWidget(self.keeper_name_edit)
        grid.addLayout(v5, 2, 0)

        c_layout.addLayout(grid)
        c_layout.addSpacing(14)

        save_btn = QPushButton("💾 Save Pricing & Paper Settings")
        save_btn.setFixedHeight(42)
        save_btn.clicked.connect(self.save_pricing_settings)
        c_layout.addWidget(save_btn)

        layout.addWidget(card)
        layout.addStretch()

    def save_pricing_settings(self):
        set_config("is_configured", "1")
        set_config("college_name", self.college_name_edit.text().strip())
        set_config("cost_per_copy", str(self.copy_price_spin.value()))
        set_config("paper_stock_sheets", str(self.paper_stock_spin.value()))
        set_config("store_keeper_name", self.keeper_name_edit.text().strip())
        set_config("store_keeper_phone", self.keeper_phone_edit.text().strip())

        QMessageBox.information(self, "Success", "Pricing, Paper Inventory, and Store Keeper Contact updated successfully.")
        self.config_changed.emit()

    # ---------------- 3. SERVER & MOBILE BRIDGE ----------------
    def setup_server_page(self):
        layout = QVBoxLayout(self.page_server)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("SaasCard")
        c_layout = QHBoxLayout(card)
        c_layout.setSpacing(24)

        # Left Info
        left_box = QVBoxLayout()
        title = QLabel("Mobile Surveillance LAN Bridge (crosop-detective)")
        title.setStyleSheet("font-size: 15px; font-weight: 800; color: #0F172A; margin-bottom: 6px;")
        left_box.addWidget(title)

        status_str = "🟢 SERVER ACTIVE AND LISTENING" if self.server_mgr.is_running else "🔴 SERVER STOPPED"
        self.server_status_lbl = QLabel(status_str)
        self.server_status_lbl.setStyleSheet("font-weight: 700; color: #16A34A;" if self.server_mgr.is_running else "font-weight: 700; color: #DC2626;")
        left_box.addWidget(self.server_status_lbl)

        server_url = self.server_mgr.get_server_url()
        left_box.addWidget(QLabel("Local Network URL:"))
        url_lbl = QLabel(server_url)
        url_lbl.setStyleSheet("font-size: 15px; font-weight: 800; color: #1E40AF; padding: 8px 12px; background: #EFF6FF; border-radius: 6px;")
        left_box.addWidget(url_lbl)

        hint = QLabel("Any mobile device, tablet, or laptop connected to the college Wi-Fi can open this link to access the Chairman's surveillance dashboard.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #64748B; font-size: 12px; margin-top: 6px;")
        left_box.addWidget(hint)
        left_box.addStretch()

        c_layout.addLayout(left_box, 1)

        # Right QR
        right_box = QVBoxLayout()
        qr_title = QLabel("Scan to Open on Mobile")
        qr_title.setStyleSheet("font-weight: 800; color: #0F172A; font-size: 13px;")
        qr_title.setAlignment(Qt.AlignCenter)
        right_box.addWidget(qr_title)

        self.qr_label = QLabel()
        self.qr_label.setFixedSize(220, 220)
        self.qr_label.setAlignment(Qt.AlignCenter)
        right_box.addWidget(self.qr_label, 0, Qt.AlignCenter)
        c_layout.addLayout(right_box)

        layout.addWidget(card)
        layout.addStretch()
        self.refresh_qr_code()

    def refresh_qr_code(self):
        try:
            b64_data = self.server_mgr.get_qr_code_data()
            img_bytes = base64.b64decode(b64_data)
            qimg = QImage.fromData(img_bytes)
            pix = QPixmap.fromImage(qimg).scaled(210, 210, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.qr_label.setPixmap(pix)
        except Exception as e:
            self.qr_label.setText(f"QR Error: {str(e)}")

    # ---------------- 4. REQUEST APPROVALS ----------------
    def setup_requests_page(self):
        layout = QVBoxLayout(self.page_requests)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("SaasCard")
        c_layout = QVBoxLayout(card)

        top_h = QHBoxLayout()
        t = QLabel("Staff Restock & Procurement Approvals")
        t.setStyleSheet("font-size: 15px; font-weight: 800; color: #0F172A;")
        top_h.addWidget(t)
        top_h.addStretch()
        ref_btn = QPushButton("🔄 Refresh Requests")
        ref_btn.setObjectName("BtnSecondary")
        ref_btn.clicked.connect(self.load_approvals)
        top_h.addWidget(ref_btn)
        c_layout.addLayout(top_h)

        self.req_table = QTableWidget()
        self.req_table.setColumnCount(8)
        self.req_table.setHorizontalHeaderLabels([
            "ID", "Date", "Item Name & Reason", "Qty", "Urgency", "Requested By", "Status", "Actions"
        ])
        self.req_table.setColumnWidth(0, 50)
        self.req_table.setColumnWidth(1, 100)
        self.req_table.setColumnWidth(2, 240)
        self.req_table.setColumnWidth(3, 70)
        self.req_table.setColumnWidth(4, 90)
        self.req_table.setColumnWidth(5, 140)
        self.req_table.setColumnWidth(6, 100)
        self.req_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        self.req_table.verticalHeader().setDefaultSectionSize(48)
        c_layout.addWidget(self.req_table)

        layout.addWidget(card)

    def load_approvals(self):
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("""
        SELECT id, requested_at, item_name, quantity, urgency, requested_by_staff_name, status, reason
        FROM item_requests
        ORDER BY CASE WHEN status = 'Pending' THEN 1 ELSE 2 END, id DESC
        """)
        rows = cur.fetchall()
        conn.close()

        self.req_table.setRowCount(len(rows))
        for r_idx, r in enumerate(rows):
            self.req_table.setItem(r_idx, 0, QTableWidgetItem(str(r['id'])))
            self.req_table.setItem(r_idx, 1, QTableWidgetItem(r['requested_at'].split(' ')[0]))
            self.req_table.setItem(r_idx, 2, QTableWidgetItem(f"{r['item_name']}\nReason: {r['reason']}"))
            self.req_table.setItem(r_idx, 3, QTableWidgetItem(str(r['quantity'])))

            urg_item = QTableWidgetItem(r['urgency'])
            if r['urgency'] == 'Urgent':
                urg_item.setForeground(Qt.red)
            elif r['urgency'] == 'High':
                urg_item.setForeground(Qt.darkYellow)
            self.req_table.setItem(r_idx, 4, urg_item)

            self.req_table.setItem(r_idx, 5, QTableWidgetItem(r['requested_by_staff_name']))
            self.req_table.setItem(r_idx, 6, QTableWidgetItem(r['status']))

            action_widget = QWidget()
            h = QHBoxLayout(action_widget)
            h.setContentsMargins(4, 4, 4, 4)
            h.setSpacing(6)

            appr_btn = QPushButton("Approve")
            appr_btn.setFixedHeight(28)
            appr_btn.setObjectName("BtnPrimary")
            appr_btn.clicked.connect(lambda _, req_id=r['id']: self.update_request_status(req_id, 'Approved'))
            h.addWidget(appr_btn)

            restock_btn = QPushButton("Restocked")
            restock_btn.setFixedHeight(28)
            restock_btn.setObjectName("BtnSuccess")
            restock_btn.clicked.connect(lambda _, req_id=r['id']: self.update_request_status(req_id, 'Restocked'))
            h.addWidget(restock_btn)

            rej_btn = QPushButton("Reject")
            rej_btn.setFixedHeight(28)
            rej_btn.setObjectName("BtnDanger")
            rej_btn.clicked.connect(lambda _, req_id=r['id']: self.update_request_status(req_id, 'Rejected'))
            h.addWidget(rej_btn)

            self.req_table.setCellWidget(r_idx, 7, action_widget)

    def update_request_status(self, req_id, new_status):
        now_str = time_server.get_datetime_str()
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("""
        UPDATE item_requests SET status = ?, admin_remarks = ?, updated_at = ?
        WHERE id = ?
        """, (new_status, f"Marked as {new_status} by Admin", now_str, req_id))
        conn.commit()
        conn.close()
        self.load_approvals()

    # ---------------- 5. SECURITY & PASSWORD ----------------
    def setup_security_page(self):
        layout = QVBoxLayout(self.page_security)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        card = QFrame()
        card.setObjectName("SaasCard")
        c_layout = QVBoxLayout(card)

        title = QLabel("Admin Security & Master Password")
        title.setStyleSheet("font-size: 15px; font-weight: 800; color: #0F172A; margin-bottom: 6px;")
        c_layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(14)

        v1 = QVBoxLayout()
        v1.addWidget(QLabel("New Master Password:"))
        self.new_admin_pwd = QLineEdit()
        self.new_admin_pwd.setEchoMode(QLineEdit.Password)
        self.new_admin_pwd.setPlaceholderText("Enter new secure password")
        v1.addWidget(self.new_admin_pwd)
        grid.addLayout(v1, 0, 0)

        v2 = QVBoxLayout()
        v2.addWidget(QLabel("Confirm New Password:"))
        self.confirm_admin_pwd = QLineEdit()
        self.confirm_admin_pwd.setEchoMode(QLineEdit.Password)
        self.confirm_admin_pwd.setPlaceholderText("Re-enter new password")
        v2.addWidget(self.confirm_admin_pwd)
        grid.addLayout(v2, 0, 1)

        c_layout.addLayout(grid)
        c_layout.addSpacing(14)

        btn = QPushButton("🔒 Update Admin Password")
        btn.setFixedHeight(40)
        btn.clicked.connect(self.update_admin_password)
        c_layout.addWidget(btn)

        layout.addWidget(card)
        layout.addStretch()

    def update_admin_password(self):
        p1 = self.new_admin_pwd.text().strip()
        p2 = self.confirm_admin_pwd.text().strip()

        if not p1 or not p2:
            QMessageBox.warning(self, "Validation", "Both password fields are required.")
            return

        if p1 != p2:
            QMessageBox.warning(self, "Mismatch", "New password and confirmation do not match.")
            return

        new_hash = hash_password(p1)
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("UPDATE users SET password_hash = ? WHERE username = 'admin'", (new_hash,))
        conn.commit()
        conn.close()

        set_config("admin_must_change_password", "0")
        QMessageBox.information(self, "Success", "Admin password successfully updated!")
        self.new_admin_pwd.clear()
        self.confirm_admin_pwd.clear()


class AdminPanelDialog(QDialog):
    """Fallback modal wrapper if called separately."""
    config_changed = Signal()

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.setWindowTitle("System Administration - Crosop Inventory")
        self.resize(960, 680)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        self.admin_widget = AdminPanelWidget(current_user, parent=self)
        self.admin_widget.config_changed.connect(self.config_changed.emit)
        layout.addWidget(self.admin_widget)
