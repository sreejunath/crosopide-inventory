"""
Crosop Inventory - Modern Enterprise SaaS Dashboard
Executive overview with KPIs, live activity feed, and instant operational shortcuts.
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QPushButton, QFrame, QTableWidget, QTableWidgetItem, QHeaderView
)
from PySide6.QtCore import Qt, Signal
from ..database import get_connection, get_config
from ..time_sync import time_server

class DashboardTab(QWidget):
    navigate_to = Signal(int)

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.setup_ui()
        self.refresh_dashboard()

    def set_current_user(self, user):
        self.current_user = user
        if hasattr(self, 'welcome_lbl'):
            self.welcome_lbl.setText(f"Welcome back, {self.current_user['full_name']}")

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(18)

        # Header Ribbon
        header_card = QFrame()
        header_card.setObjectName("SaasCard")
        h_layout = QHBoxLayout(header_card)
        h_layout.setContentsMargins(18, 14, 18, 14)

        v_welcome = QVBoxLayout()
        v_welcome.setSpacing(2)
        user_name = self.current_user['full_name'] if self.current_user else "Administrator"
        self.welcome_lbl = QLabel(f"Welcome back, {user_name}")
        self.welcome_lbl.setStyleSheet("font-size: 18px; font-weight: 800; color: #0F172A;")
        v_welcome.addWidget(self.welcome_lbl)

        college = get_config("college_name", "Crosop College Central Store")
        college_lbl = QLabel(f"🏢 {college} • Store Management Portal")
        college_lbl.setStyleSheet("font-size: 12px; color: #64748B; font-weight: 600;")
        v_welcome.addWidget(college_lbl)
        h_layout.addLayout(v_welcome)

        h_layout.addStretch()

        # Quick action pills
        pos_btn = QPushButton("🛒 New Sale")
        pos_btn.clicked.connect(lambda: self.navigate_to.emit(1))
        h_layout.addWidget(pos_btn)

        copy_btn = QPushButton("📄 Log Copies")
        copy_btn.setObjectName("BtnWarning")
        copy_btn.clicked.connect(lambda: self.navigate_to.emit(2))
        h_layout.addWidget(copy_btn)

        main_layout.addWidget(header_card)

        # 4 KPI Cards Grid
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(14)

        # Card 1: Revenue
        self.card_revenue = self._create_kpi_card("Today's Revenue", "₹0.00", "Total store gross sales", "#16A34A")
        kpi_grid.addWidget(self.card_revenue, 0, 0)

        # Card 2: Transactions
        self.card_trans = self._create_kpi_card("Today Transactions", "0", "Store counter sales", "#1E40AF")
        kpi_grid.addWidget(self.card_trans, 0, 1)

        # Card 3: Paper Consumed
        self.card_paper = self._create_kpi_card("Paper Sheets Consumed", "0 Sheets", "Paid: 0 | Official Free: 0", "#EA580C")
        kpi_grid.addWidget(self.card_paper, 0, 2)

        # Card 4: Inventory Alerts
        self.card_alerts = self._create_kpi_card("Stock Attention", "0 Items", "Out of stock & low stock", "#DC2626")
        kpi_grid.addWidget(self.card_alerts, 0, 3)

        main_layout.addLayout(kpi_grid)

        # Two Columns: Recent Transactions & Low Stock Watchlist
        mid_layout = QHBoxLayout()
        mid_layout.setSpacing(16)

        # Left: Recent Transactions
        trans_card = QFrame()
        trans_card.setObjectName("SaasCard")
        trans_v = QVBoxLayout(trans_card)
        t_header = QHBoxLayout()
        t_title = QLabel("Recent Counter Sales")
        t_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #0F172A;")
        t_header.addWidget(t_title)
        t_header.addStretch()
        view_all_trans = QPushButton("View All")
        view_all_trans.setObjectName("BtnSecondary")
        view_all_trans.setFixedHeight(28)
        view_all_trans.clicked.connect(lambda: self.navigate_to.emit(5))
        t_header.addWidget(view_all_trans)
        trans_v.addLayout(t_header)

        self.recent_table = QTableWidget()
        self.recent_table.setColumnCount(4)
        self.recent_table.setHorizontalHeaderLabels(["Receipt", "Details", "Amount", "Mode"])
        self.recent_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.recent_table.verticalHeader().setDefaultSectionSize(36)
        trans_v.addWidget(self.recent_table)
        mid_layout.addWidget(trans_card, 3)

        # Right: Stock Alert Card
        stock_card = QFrame()
        stock_card.setObjectName("SaasCard")
        stock_v = QVBoxLayout(stock_card)
        s_header = QHBoxLayout()
        s_title = QLabel("Inventory Alerts Watchlist")
        s_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #0F172A;")
        s_header.addWidget(s_title)
        s_header.addStretch()
        view_all_stock = QPushButton("Manage Stock")
        view_all_stock.setObjectName("BtnSecondary")
        view_all_stock.setFixedHeight(28)
        view_all_stock.clicked.connect(lambda: self.navigate_to.emit(3))
        s_header.addWidget(view_all_stock)
        stock_v.addLayout(s_header)

        self.stock_alert_table = QTableWidget()
        self.stock_alert_table.setColumnCount(3)
        self.stock_alert_table.setHorizontalHeaderLabels(["Item Name", "Stock", "Status"])
        self.stock_alert_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.stock_alert_table.verticalHeader().setDefaultSectionSize(36)
        stock_v.addWidget(self.stock_alert_table)
        mid_layout.addWidget(stock_card, 2)

        main_layout.addLayout(mid_layout, 1)

    def _create_kpi_card(self, title, val, sub, val_color):
        card = QFrame()
        card.setObjectName("MetricCard")
        v = QVBoxLayout(card)
        v.setSpacing(2)
        v.setContentsMargins(16, 14, 16, 14)

        t = QLabel(title)
        t.setObjectName("MetricCardTitle")
        v.addWidget(t)

        val_lbl = QLabel(val)
        val_lbl.setObjectName("MetricCardValue")
        val_lbl.setStyleSheet(f"color: {val_color}; font-size: 22px; font-weight: 800;")
        v.addWidget(val_lbl)

        sub_lbl = QLabel(sub)
        sub_lbl.setObjectName("MetricCardSub")
        v.addWidget(sub_lbl)

        card.val_lbl = val_lbl
        card.sub_lbl = sub_lbl
        return card

    def refresh_dashboard(self):
        today = time_server.get_date_str()
        conn = get_connection()
        cur = conn.cursor()

        # Revenue & Transactions today
        cur.execute("SELECT COALESCE(SUM(total_amount), 0) as rev, COUNT(*) as count FROM sales WHERE date_str = ?", (today,))
        s_row = cur.fetchone()

        # Paper Copies today
        cur.execute("""
        SELECT 
            COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN num_copies ELSE 0 END), 0) as paid_c,
            COALESCE(SUM(CASE WHEN copy_type = 'OFFICIAL' THEN num_copies ELSE 0 END), 0) as off_c
        FROM copy_transactions WHERE date_str = ?
        """, (today,))
        c_row = cur.fetchone()

        # Stock alerts
        cur.execute("SELECT COUNT(*) as count FROM inventory WHERE stock_quantity <= 0")
        out_count = cur.fetchone()['count']
        cur.execute("SELECT COUNT(*) as count FROM inventory WHERE stock_quantity > 0 AND stock_quantity <= min_alert_stock")
        low_count = cur.fetchone()['count']

        # Recent 5 transactions
        cur.execute("""
        SELECT receipt_no, total_amount, payment_mode, notes, sale_type
        FROM sales ORDER BY id DESC LIMIT 5
        """)
        recent_sales = cur.fetchall()

        # Urgent items
        cur.execute("""
        SELECT name, stock_quantity, unit, min_alert_stock
        FROM inventory
        WHERE stock_quantity <= min_alert_stock
        ORDER BY stock_quantity ASC LIMIT 5
        """)
        urgent_items = cur.fetchall()
        conn.close()

        # Update KPI labels
        self.card_revenue.val_lbl.setText(f"₹{s_row['rev']:,.2f}")
        self.card_trans.val_lbl.setText(f"{s_row['count']} Sales")
        
        total_sheets = c_row['paid_c'] + c_row['off_c']
        self.card_paper.val_lbl.setText(f"{total_sheets} Sheets")
        self.card_paper.sub_lbl.setText(f"Paid: {c_row['paid_c']} | Official: {c_row['off_c']}")

        total_alerts = out_count + low_count
        self.card_alerts.val_lbl.setText(f"{total_alerts} Items")
        self.card_alerts.sub_lbl.setText(f"{out_count} Out of stock • {low_count} Low")

        # Fill Recent Sales
        self.recent_table.setRowCount(len(recent_sales))
        for r_idx, s in enumerate(recent_sales):
            self.recent_table.setItem(r_idx, 0, QTableWidgetItem(s['receipt_no']))
            self.recent_table.setItem(r_idx, 1, QTableWidgetItem(s['notes'] or s['sale_type']))
            self.recent_table.setItem(r_idx, 2, QTableWidgetItem(f"₹{s['total_amount']:.2f}"))
            self.recent_table.setItem(r_idx, 3, QTableWidgetItem(s['payment_mode']))

        # Fill Urgent Items
        self.stock_alert_table.setRowCount(len(urgent_items))
        for r_idx, it in enumerate(urgent_items):
            self.stock_alert_table.setItem(r_idx, 0, QTableWidgetItem(it['name']))
            self.stock_alert_table.setItem(r_idx, 1, QTableWidgetItem(f"{it['stock_quantity']} {it['unit']}"))
            status = "❌ Out of Stock" if it['stock_quantity'] <= 0 else f"⚠️ Low ({it['stock_quantity']})"
            self.stock_alert_table.setItem(r_idx, 2, QTableWidgetItem(status))

