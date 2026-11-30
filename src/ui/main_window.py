"""
Crosop Inventory - Modern Enterprise SaaS MainWindow
Single-window architecture:
- Screen 0: Animated Startup Splash with official Crosopide Technologies logo
- Screen 1: Seamless In-Window Enterprise Login
- Screen 2: Full SaaS Workspace (Dashboard, Visual POS, Paper Audit, Inventory, Requests, Financial, Admin)
No clunky overlapping popups or windows loading behind each other!
"""
import os
import sys
import base64
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QStackedWidget, QMessageBox, QDialog
)
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap, QImage, QIcon

from ..database import get_config
from ..time_sync import time_server
from ..server import EmbeddedServerManager
from .auth_views import StartupSplashView, LoginView, get_asset_path
from .dashboard_tab import DashboardTab
from .pos_tab import PosTab
from .paper_tab import PaperTab
from .inventory_tab import InventoryTab
from .requests_tab import RequestsTab
from .transactions_tab import TransactionsTab
from .admin_panel import AdminPanelWidget
from .login_dialog import LoginDialog

class QRCodeModal(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mobile Surveillance App QR Code - crosop-detective")
        self.setFixedSize(380, 440)
        self.server_mgr = EmbeddedServerManager.get_instance()
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        title = QLabel("Mobile Surveillance Portal")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("font-size: 16px; font-weight: 800; color: #0F172A;")
        layout.addWidget(title)

        url = self.server_mgr.get_server_url()
        url_lbl = QLabel(url)
        url_lbl.setAlignment(Qt.AlignCenter)
        url_lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #1E40AF; background: #EFF6FF; padding: 6px; border-radius: 6px;")
        layout.addWidget(url_lbl)

        qr_lbl = QLabel()
        qr_lbl.setAlignment(Qt.AlignCenter)
        try:
            b64_data = self.server_mgr.get_qr_code_data()
            img_bytes = base64.b64decode(b64_data)
            qimg = QImage.fromData(img_bytes)
            pix = QPixmap.fromImage(qimg).scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            qr_lbl.setPixmap(pix)
        except Exception as e:
            qr_lbl.setText(f"Error loading QR: {str(e)}")
        layout.addWidget(qr_lbl, 0, Qt.AlignCenter)

        hint = QLabel("Scan with any mobile camera on the same Wi-Fi network to open 'crosop-detective' with Chairman accessibility.")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("font-size: 11px; color: #64748B;")
        layout.addWidget(hint)

        close_btn = QPushButton("Done")
        close_btn.setObjectName("BtnSecondary")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class MainWorkspaceWidget(QWidget):
    """Full Enterprise SaaS Workspace with Sidebar and 7 Tabs."""
    logout_requested = Signal()

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.server_mgr = EmbeddedServerManager.get_instance()
        self.setup_ui()

        # Google Time Clock Timer (ticks every 1s)
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_live_time)
        self.clock_timer.start(1000)
        self.update_live_time()

    def set_current_user(self, user):
        self.current_user = user
        self.u_name_lbl.setText(user.get('full_name', user.get('username', 'User')))
        role_str = "ADMINISTRATOR" if user.get('role') == 'admin' else "STORE OPERATOR"
        self.u_role_lbl.setText(role_str)
        self.dashboard_tab.set_current_user(user)
        self.pos_tab.set_current_user(user)
        self.switch_view(0)

    def setup_ui(self):
        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ================= 1. LEFT SAAS SIDEBAR =================
        sidebar = QFrame()
        sidebar.setObjectName("SidebarFrame")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(14, 18, 14, 14)
        sidebar_layout.setSpacing(8)

        # Brand Header Container
        brand_container = QFrame()
        brand_container.setObjectName("SidebarLogoBox")
        b_layout = QVBoxLayout(brand_container)
        b_layout.setContentsMargins(4, 4, 4, 10)
        b_layout.setSpacing(6)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)

        logo_icon = QLabel("📦")
        logo_icon.setFixedSize(36, 36)
        logo_icon.setAlignment(Qt.AlignCenter)
        logo_icon.setStyleSheet("font-size: 18px; background: #0066FF; border-radius: 8px; color: #FFFFFF;")
        brand_row.addWidget(logo_icon)

        brand_text_v = QVBoxLayout()
        brand_text_v.setSpacing(1)
        brand_name = QLabel("Crosop Store")
        brand_name.setObjectName("SidebarLogoText")
        brand_sub = QLabel("COLLEGE STORE • SAAS")
        brand_sub.setObjectName("SidebarSubtitle")
        brand_text_v.addWidget(brand_name)
        brand_text_v.addWidget(brand_sub)
        brand_row.addLayout(brand_text_v)
        brand_row.addStretch()
        b_layout.addLayout(brand_row)

        byline = QLabel("By Crosopide Technologies")
        byline.setObjectName("SidebarByline")
        b_layout.addWidget(byline)

        sidebar_layout.addWidget(brand_container)

        # Navigation Buttons
        self.nav_buttons = []
        nav_items = [
            ("📊 Dashboard", 0, "Executive overview & store metrics"),
            ("🛒 POS Counter", 1, "Quick billing & counter sales"),
            ("📄 Paper Loss Audit", 2, "Photocopy tracking & free copies log"),
            ("📦 Inventory Catalog", 3, "Stock status, Excel import & items"),
            ("📝 Staff Requests", 4, "Procurement & restock requests"),
            ("📈 Financial Ledger", 5, "Custom date sales reports & Excel export"),
            ("🛡️ Administration", 6, "Staff access, pricing, paper stock & server")
        ]

        for label, idx, tooltip in nav_items:
            btn = QPushButton(label)
            btn.setObjectName("SidebarNavBtn")
            btn.setToolTip(tooltip)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _, index=idx: self.switch_view(index))
            sidebar_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        sidebar_layout.addStretch()

        # Sidebar Bottom Footer
        footer_frame = QFrame()
        footer_frame.setObjectName("SidebarFooter")
        f_layout = QHBoxLayout(footer_frame)
        f_layout.setContentsMargins(8, 8, 8, 8)
        f_layout.setSpacing(10)

        # User Avatar
        avatar_lbl = QLabel("👑" if self.current_user.get('role') == 'admin' else "👤")
        avatar_lbl.setFixedSize(32, 32)
        avatar_lbl.setAlignment(Qt.AlignCenter)
        avatar_lbl.setStyleSheet("background: rgba(0, 102, 255, 0.25); border: 1px solid rgba(0, 102, 255, 0.5); border-radius: 16px; font-size: 14px;")
        f_layout.addWidget(avatar_lbl)

        # User Info Text
        u_info = QVBoxLayout()
        u_info.setSpacing(1)
        self.u_name_lbl = QLabel(self.current_user.get('full_name', 'Store User'))
        self.u_name_lbl.setObjectName("SidebarUserName")
        role_str = "ADMINISTRATOR" if self.current_user.get('role') == 'admin' else "STORE OPERATOR"
        self.u_role_lbl = QLabel(role_str)
        self.u_role_lbl.setObjectName("SidebarUserRole")
        u_info.addWidget(self.u_name_lbl)
        u_info.addWidget(self.u_role_lbl)
        f_layout.addLayout(u_info)
        f_layout.addStretch()

        # Logout Button
        logout_btn = QPushButton("🚪")
        logout_btn.setObjectName("SidebarLogoutBtn")
        logout_btn.setToolTip("Sign Out of Session")
        logout_btn.clicked.connect(self.handle_logout)
        f_layout.addWidget(logout_btn)

        sidebar_layout.addWidget(footer_frame)
        root_layout.addWidget(sidebar)

        # ================= 2. RIGHT SAAS CONTENT AREA =================
        content_area = QWidget()
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Top App Bar
        top_bar = QFrame()
        top_bar.setObjectName("TopHeaderBar")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(24, 12, 24, 12)
        top_layout.setSpacing(16)

        # Breadcrumbs Title & Subtitle
        top_text_v = QVBoxLayout()
        top_text_v.setSpacing(3)
        self.page_title_lbl = QLabel("Executive Dashboard")
        self.page_title_lbl.setObjectName("TopHeaderTitle")
        self.page_sub_lbl = QLabel("Real-time operational overview and performance indicators")
        self.page_sub_lbl.setObjectName("TopHeaderSubtitle")
        top_text_v.addWidget(self.page_title_lbl)
        top_text_v.addWidget(self.page_sub_lbl)
        top_layout.addLayout(top_text_v)

        top_layout.addStretch()

        # Google Atomic Time Sync Badge
        self.time_pill = QLabel("🕒 Google Time: Synced")
        self.time_pill.setObjectName("StatusPillSuccess")
        top_layout.addWidget(self.time_pill)

        # Mobile Server Bridge Pill
        server_url = self.server_mgr.get_server_url()
        self.server_pill = QLabel(f"📡 Bridge: {server_url}")
        self.server_pill.setObjectName("StatusPillPrimary")
        top_layout.addWidget(self.server_pill)

        # Action Buttons
        self.qr_btn = QPushButton("📱 Mobile QR")
        self.qr_btn.setObjectName("BtnSecondary")
        self.qr_btn.setFixedHeight(34)
        self.qr_btn.setToolTip("Scan QR code from smartphone to open crosop-detective")
        self.qr_btn.clicked.connect(self.open_qr_modal)
        top_layout.addWidget(self.qr_btn)

        self.refresh_btn = QPushButton("🔄 Refresh")
        self.refresh_btn.setObjectName("BtnSecondary")
        self.refresh_btn.setFixedHeight(34)
        self.refresh_btn.clicked.connect(self.on_data_mutated)
        top_layout.addWidget(self.refresh_btn)

        content_layout.addWidget(top_bar)

        # Stacked Pages
        self.stack = QStackedWidget()

        # Page 0: Dashboard
        self.dashboard_tab = DashboardTab(self.current_user, parent=self)
        self.dashboard_tab.navigate_to.connect(self.switch_view)
        self.stack.addWidget(self.dashboard_tab)

        # Page 1: POS Billing Counter
        self.pos_tab = PosTab(self.current_user, parent=self)
        self.pos_tab.sale_completed.connect(self.on_data_mutated)
        self.stack.addWidget(self.pos_tab)

        # Page 2: Paper Loss Audit
        self.paper_tab = PaperTab(self.current_user, parent=self)
        self.paper_tab.paper_updated.connect(self.on_data_mutated)
        self.stack.addWidget(self.paper_tab)

        # Page 3: Inventory Catalog
        self.inventory_tab = InventoryTab(self.current_user, parent=self)
        self.inventory_tab.inventory_changed.connect(self.on_data_mutated)
        self.stack.addWidget(self.inventory_tab)

        # Page 4: Staff Requests
        self.requests_tab = RequestsTab(self.current_user, parent=self)
        self.requests_tab.request_submitted.connect(self.on_data_mutated)
        self.stack.addWidget(self.requests_tab)

        # Page 5: Financial Ledger & Reports
        self.transactions_tab = TransactionsTab(self.current_user, parent=self)
        self.stack.addWidget(self.transactions_tab)

        # Page 6: Administration & Settings (EMBEDDED FULL VIEW - NO CLUNKY MODAL!)
        self.admin_widget = AdminPanelWidget(self.current_user, parent=self)
        self.admin_widget.config_changed.connect(self.on_admin_config_changed)
        self.stack.addWidget(self.admin_widget)

        content_layout.addWidget(self.stack, 1)
        root_layout.addWidget(content_area, 1)

        # Set default view to Dashboard
        self.switch_view(0)

    def switch_view(self, idx):
        # If accessing Admin and not admin, prompt credentials
        if idx == 6 and self.current_user.get('role') != 'admin':
            login_dlg = LoginDialog(parent=self)
            login_dlg.setWindowTitle("Administrator Authentication Required")
            if login_dlg.exec() != QDialog.Accepted or login_dlg.authenticated_user['role'] != 'admin':
                QMessageBox.warning(self, "Access Denied", "Administrator permissions are required to access Administration.")
                return

        titles = [
            ("Executive Dashboard", "Real-time operational overview and performance indicators"),
            ("POS / Billing Counter", "Rapid point-of-sale checkout, multi-mode billing, and receipts"),
            ("Anti-Paper Loss & Photocopy Audit", "Track every sheet consumed: Personal paid vs Audited institutional staff free copies"),
            ("Inventory Catalog & Stock Control", "Monitor in-stock levels, low stock warnings, manual adding, and Excel bulk sync"),
            ("Staff Procurement Requests", "Review items and stationery requested by faculty and staff for store procurement"),
            ("Financial Ledger & Analytics", "Custom date range transaction analysis, payment breakdown, and Excel exports"),
            ("System Administration & Control", "Manage staff credentials, store parameters, mobile bridge, and security")
        ]

        self.stack.setCurrentIndex(idx)
        if 0 <= idx < len(titles):
            self.page_title_lbl.setText(titles[idx][0])
            self.page_sub_lbl.setText(titles[idx][1])

        # Update sidebar button active state
        for i, btn in enumerate(self.nav_buttons):
            if i == idx:
                btn.setProperty("active", "true")
            else:
                btn.setProperty("active", "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # Refresh page data when switching
        if idx == 0:
            self.dashboard_tab.refresh_dashboard()
        elif idx == 1:
            self.pos_tab.load_inventory_items()
        elif idx == 2:
            self.paper_tab.refresh_data()
        elif idx == 3:
            self.inventory_tab.load_inventory()
        elif idx == 4:
            self.requests_tab.load_requests()
        elif idx == 5:
            self.transactions_tab.load_transactions()
        elif idx == 6:
            self.admin_widget.load_users_table()

    def update_live_time(self):
        info = time_server.get_status_info()
        source_str = "Google Time" if info['synced'] else "Local Clock"
        self.time_pill.setText(f"🕒 {info['current_time']} • {source_str}")

    def open_qr_modal(self):
        dlg = QRCodeModal(parent=self)
        dlg.exec()

    def on_admin_config_changed(self):
        self.paper_tab.refresh_data()
        self.on_data_mutated()

    def on_data_mutated(self):
        self.dashboard_tab.refresh_dashboard()
        self.pos_tab.load_inventory_items()
        self.paper_tab.refresh_data()
        self.inventory_tab.load_inventory()
        self.requests_tab.load_requests()
        self.transactions_tab.load_transactions()

    def handle_logout(self):
        res = QMessageBox.question(
            self, "Confirm Sign Out", "Are you sure you want to sign out?",
            QMessageBox.Yes | QMessageBox.No
        )
        if res == QMessageBox.Yes:
            self.logout_requested.emit()


class MainWindow(QMainWindow):
    """
    Root Single Application Window.
    Hosts Splash -> Login -> SaaS Workspace in a single seamless frame.
    No popup dialogs loading behind active windows!
    """
    def __init__(self, current_user=None):
        super().__init__()
        self.server_mgr = EmbeddedServerManager.get_instance()
        self.setWindowTitle("Crosop Inventory • College Store Management System")
        self.resize(1280, 820)
        self.setMinimumSize(1100, 700)

        # Set Window Icon
        icon_path = get_asset_path("crosopide_logo.png")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # Root Stacked Widget
        self.root_stack = QStackedWidget(self)
        self.setCentralWidget(self.root_stack)

        # Screen 0: Animated Startup Splash
        self.splash_view = StartupSplashView(self)
        self.splash_view.splash_done.connect(self.show_login_screen)
        self.root_stack.addWidget(self.splash_view)

        # Screen 1: Seamless In-Window Login
        self.login_view = LoginView(self)
        self.login_view.login_successful.connect(self.on_user_logged_in)
        self.root_stack.addWidget(self.login_view)

        # Screen 2: Main SaaS Workspace
        self.workspace_view = None

        if current_user:
            self.on_user_logged_in(current_user)
        else:
            self.root_stack.setCurrentIndex(0)

    def show_login_screen(self):
        self.root_stack.setCurrentIndex(1)

    def on_user_logged_in(self, user):
        from ..database import get_config
        if self.workspace_view is None:
            self.workspace_view = MainWorkspaceWidget(user, parent=self)
            self.workspace_view.logout_requested.connect(self.show_login_screen)
            self.root_stack.addWidget(self.workspace_view)
        else:
            self.workspace_view.set_current_user(user)

        self.root_stack.setCurrentIndex(2)
        if user.get('role') == 'admin' and (user.get('_goto_config') or get_config("is_configured", "0") != "1"):
            self.workspace_view.switch_view(6)
            self.workspace_view.admin_widget.switch_admin_tab(1)

    def closeEvent(self, event):
        self.server_mgr.stop()
        super().closeEvent(event)
