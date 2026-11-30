"""
Crosop Inventory - Paper Loss Prevention & Photocopy Counter
Specialized counter to eliminate paper wastage and track every sheet:
1. Student & Staff (Personal Paid Copies)
2. Staff (Official Institutional Free Copies - mandatory staff name, department & reason)
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QComboBox, QSpinBox,
    QDoubleSpinBox, QHeaderView, QMessageBox, QGroupBox, QFrame
)
from PySide6.QtCore import Qt, Signal
from ..database import get_connection, get_config, set_config
from ..time_sync import time_server

class PaperTab(QWidget):
    paper_updated = Signal()

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.cost_per_copy = float(get_config("cost_per_copy", "1.50"))
        self.setup_ui()
        self.refresh_data()

    def set_current_user(self, user):
        self.current_user = user

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(14)

        # Top Metric Banner
        metric_frame = QFrame()
        metric_frame.setStyleSheet("background-color: #FFFFFF; border: 1.5px solid #CBD5E1; border-radius: 8px; padding: 12px;")
        metric_layout = QHBoxLayout(metric_frame)

        self.stock_sheets_label = QLabel("5000 Sheets")
        self.stock_sheets_label.setObjectName("MetricVal")
        self.stock_sheets_label.setStyleSheet("color: #0D3B66; font-size: 20px; font-weight: 900;")

        self.paid_today_label = QLabel("0 Copies (₹0)")
        self.paid_today_label.setObjectName("MetricVal")
        self.paid_today_label.setStyleSheet("color: #16A34A; font-size: 20px; font-weight: 900;")

        self.official_today_label = QLabel("0 Copies")
        self.official_today_label.setObjectName("MetricVal")
        self.official_today_label.setStyleSheet("color: #EA580C; font-size: 20px; font-weight: 900;")

        self.total_sheets_today_label = QLabel("0 Sheets")
        self.total_sheets_today_label.setObjectName("MetricVal")
        self.total_sheets_today_label.setStyleSheet("color: #1E40AF; font-size: 20px; font-weight: 900;")

        def add_metric_col(title, widget):
            vbox = QVBoxLayout()
            lbl = QLabel(title)
            lbl.setObjectName("MetricTitle")
            vbox.addWidget(lbl)
            vbox.addWidget(widget)
            metric_layout.addLayout(vbox)

        add_metric_col("Remaining Paper Stock", self.stock_sheets_label)
        metric_layout.addSpacing(20)
        add_metric_col("Today Paid Copies", self.paid_today_label)
        metric_layout.addSpacing(20)
        add_metric_col("Today Official Free Copies", self.official_today_label)
        metric_layout.addSpacing(20)
        add_metric_col("Total Paper Consumed Today", self.total_sheets_today_label)

        main_layout.addWidget(metric_frame)

        # Two Operations Panels side by side
        forms_layout = QHBoxLayout()
        forms_layout.setSpacing(16)

        # Panel 1: Personal Use (Paid)
        paid_box = QFrame()
        paid_box.setObjectName("SaasCard")
        paid_layout = QVBoxLayout(paid_box)
        paid_layout.setContentsMargins(16, 16, 16, 16)
        paid_layout.setSpacing(12)

        paid_header = QLabel("1. Personal Photocopy (Student & Staff - PAID)")
        paid_header.setStyleSheet("font-size: 14px; font-weight: 800; color: #166534;")
        paid_layout.addWidget(paid_header)

        paid_grid = QGridLayout()

        paid_grid.addWidget(QLabel("Number of Copies:"), 0, 0)
        self.paid_copies_spin = QSpinBox()
        self.paid_copies_spin.setRange(1, 10000)
        self.paid_copies_spin.setValue(1)
        self.paid_copies_spin.valueChanged.connect(self.calculate_paid_total)
        paid_grid.addWidget(self.paid_copies_spin, 0, 1)

        paid_grid.addWidget(QLabel("Cost Per Copy:"), 1, 0)
        self.rate_label = QLabel(f"₹{self.cost_per_copy:.2f}")
        self.rate_label.setStyleSheet("font-weight: 700; color: #0D3B66;")
        paid_grid.addWidget(self.rate_label, 1, 1)

        paid_grid.addWidget(QLabel("Total Amount:"), 2, 0)
        self.paid_total_label = QLabel(f"₹{self.cost_per_copy:.2f}")
        self.paid_total_label.setStyleSheet("font-size: 18px; font-weight: 900; color: #16A34A;")
        paid_grid.addWidget(self.paid_total_label, 2, 1)

        paid_grid.addWidget(QLabel("Payment Mode:"), 3, 0)
        self.paid_pay_combo = QComboBox()
        self.paid_pay_combo.addItems(["Cash", "UPI", "Card"])
        paid_grid.addWidget(self.paid_pay_combo, 3, 1)

        paid_layout.addLayout(paid_grid)
        paid_layout.addStretch()

        self.submit_paid_btn = QPushButton("💵 Complete Paid Copy Transaction")
        self.submit_paid_btn.setObjectName("BtnSuccess")
        self.submit_paid_btn.setFixedHeight(38)
        self.submit_paid_btn.clicked.connect(self.record_paid_copies)
        paid_layout.addWidget(self.submit_paid_btn)

        forms_layout.addWidget(paid_box, 1)

        # Panel 2: Official Institutional Use (Free / Not Paid)
        official_box = QFrame()
        official_box.setObjectName("SaasCard")
        official_layout = QVBoxLayout(official_box)
        official_layout.setContentsMargins(16, 16, 16, 16)
        official_layout.setSpacing(12)

        off_header = QLabel("2. College Institutional Use (Staff - FREE / AUDITED)")
        off_header.setStyleSheet("font-size: 14px; font-weight: 800; color: #9A3412;")
        official_layout.addWidget(off_header)

        official_grid = QGridLayout()

        official_grid.addWidget(QLabel("Staff Member Name:"), 0, 0)
        self.staff_name_edit = QLineEdit()
        self.staff_name_edit.setPlaceholderText("Full name of faculty or staff")
        official_grid.addWidget(self.staff_name_edit, 0, 1)

        official_grid.addWidget(QLabel("Department:"), 1, 0)
        self.dept_combo = QComboBox()
        self.dept_combo.setEditable(True)
        self.dept_combo.addItems([
            "Computer Science & Engineering",
            "Mechanical Engineering",
            "Electronics & Communication",
            "Civil Engineering",
            "Electrical & Electronics",
            "Science & Humanities",
            "Examination Section",
            "College Library",
            "Principal Office",
            "Administrative Section",
            "Accounts Office",
            "Physical Education / Sports",
            "Other Institutional Use"
        ])
        official_grid.addWidget(self.dept_combo, 1, 1)

        official_grid.addWidget(QLabel("Number of Copies:"), 2, 0)
        self.official_copies_spin = QSpinBox()
        self.official_copies_spin.setRange(1, 10000)
        self.official_copies_spin.setValue(10)
        official_grid.addWidget(self.official_copies_spin, 2, 1)

        official_grid.addWidget(QLabel("Purpose / Reason (Mandatory):"), 3, 0)
        self.reason_edit = QLineEdit()
        self.reason_edit.setPlaceholderText("e.g. Unit Test Papers, Syllabus Copy, Lab Sheets...")
        official_grid.addWidget(self.reason_edit, 3, 1)

        official_layout.addLayout(official_grid)
        official_layout.addStretch()

        self.submit_official_btn = QPushButton("📋 Log Official Staff Copies (No Charge)")
        self.submit_official_btn.setObjectName("BtnWarning")
        self.submit_official_btn.setFixedHeight(38)
        self.submit_official_btn.clicked.connect(self.record_official_copies)
        official_layout.addWidget(self.submit_official_btn)

        forms_layout.addWidget(official_box, 1)
        main_layout.addLayout(forms_layout)

        # Lower Ledger: Today's Paper Copies Audit
        ledger_box = QFrame()
        ledger_box.setObjectName("SaasCard")
        ledger_layout = QVBoxLayout(ledger_box)
        ledger_layout.setContentsMargins(16, 16, 16, 16)
        ledger_layout.setSpacing(10)

        ledger_title = QLabel("Today's Paper Loss Audit Trail (Real-Time Deduction Ledger)")
        ledger_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #0F172A;")
        ledger_layout.addWidget(ledger_title)

        self.audit_table = QTableWidget()
        self.audit_table.setColumnCount(7)
        self.audit_table.setHorizontalHeaderLabels([
            "Time", "Type", "Copies", "Amount", "Recipient / Staff", "Dept & Reason", "Counter Operator"
        ])
        self.audit_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.audit_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.audit_table.verticalHeader().setDefaultSectionSize(40)
        ledger_layout.addWidget(self.audit_table)

        main_layout.addWidget(ledger_box)

    def calculate_paid_total(self):
        copies = self.paid_copies_spin.value()
        total = copies * self.cost_per_copy
        self.paid_total_label.setText(f"₹{total:.2f}")

    def refresh_data(self):
        self.cost_per_copy = float(get_config("cost_per_copy", "1.50"))
        self.rate_label.setText(f"₹{self.cost_per_copy:.2f}")
        self.calculate_paid_total()

        paper_stock = int(get_config("paper_stock_sheets", "5000"))
        self.stock_sheets_label.setText(f"{paper_stock:,} Sheets")

        # Today's copy stats
        today = time_server.get_date_str()
        conn = get_connection()
        cur = conn.cursor()

        cur.execute("""
        SELECT 
            COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN num_copies ELSE 0 END), 0) as paid_copies,
            COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN total_amount ELSE 0 END), 0) as paid_rev,
            COALESCE(SUM(CASE WHEN copy_type = 'OFFICIAL' THEN num_copies ELSE 0 END), 0) as official_copies,
            COALESCE(SUM(num_copies), 0) as total_copies
        FROM copy_transactions
        WHERE date_str = ?
        """, (today,))
        stats = cur.fetchone()

        self.paid_today_label.setText(f"{stats['paid_copies']} Copies (₹{stats['paid_rev']:.2f})")
        self.official_today_label.setText(f"{stats['official_copies']} Copies")
        self.total_sheets_today_label.setText(f"{stats['total_copies']} Sheets")

        # Load table rows
        cur.execute("""
        SELECT timestamp, copy_type, num_copies, total_amount, payment_mode,
               official_staff_name, department, reason, operator_staff_name
        FROM copy_transactions
        WHERE date_str = ?
        ORDER BY id DESC
        """, (today,))
        logs = cur.fetchall()
        conn.close()

        self.audit_table.setRowCount(len(logs))
        for r_idx, row in enumerate(logs):
            time_part = row['timestamp'].split(' ')[1] if ' ' in row['timestamp'] else row['timestamp']
            self.audit_table.setItem(r_idx, 0, QTableWidgetItem(time_part))

            type_item = QTableWidgetItem("Paid Personal" if row['copy_type'] == 'PAID' else "Official (Free)")
            if row['copy_type'] == 'PAID':
                type_item.setForeground(Qt.darkGreen)
            else:
                type_item.setForeground(Qt.darkRed)
            self.audit_table.setItem(r_idx, 1, type_item)

            self.audit_table.setItem(r_idx, 2, QTableWidgetItem(str(row['num_copies'])))
            self.audit_table.setItem(r_idx, 3, QTableWidgetItem(f"₹{row['total_amount']:.2f}" if row['total_amount'] > 0 else "Free"))

            recipient = row['official_staff_name'] if row['official_staff_name'] else "Student / Staff Walk-in"
            self.audit_table.setItem(r_idx, 4, QTableWidgetItem(recipient))

            dept_reason = f"{row['department']} - {row['reason']}" if row['reason'] else "Personal Photocopy"
            self.audit_table.setItem(r_idx, 5, QTableWidgetItem(dept_reason))

            self.audit_table.setItem(r_idx, 6, QTableWidgetItem(row['operator_staff_name']))

    def record_paid_copies(self):
        copies = self.paid_copies_spin.value()
        if copies <= 0:
            return

        current_stock = int(get_config("paper_stock_sheets", "5000"))
        if copies > current_stock:
            QMessageBox.warning(self, "Insufficient Paper Stock", f"Only {current_stock} sheets available in store.")
            return

        total_amount = copies * self.cost_per_copy
        pay_mode = self.paid_pay_combo.currentText()
        operator = self.current_user['full_name'] if self.current_user else "Store Operator"
        operator_id = self.current_user['id'] if self.current_user else None

        now_dt = time_server.get_now()
        timestamp = time_server.get_datetime_str()
        date_str = time_server.get_date_str()
        receipt_no = f"CPY-{now_dt.strftime('%Y%m%d%H%M%S')}"

        conn = get_connection()
        cur = conn.cursor()

        try:
            # Insert into sales
            cur.execute("""
            INSERT INTO sales (receipt_no, sale_type, total_amount, payment_mode, staff_id, staff_name, timestamp, date_str, notes)
            VALUES (?, 'COPY_PAID', ?, ?, ?, ?, ?, ?, ?)
            """, (receipt_no, total_amount, pay_mode, operator_id, operator, timestamp, date_str, f"Paid Photocopy: {copies} sheets"))

            sale_id = cur.lastrowid

            # Insert into copy_transactions
            cur.execute("""
            INSERT INTO copy_transactions (sale_id, copy_type, num_copies, cost_per_copy, total_amount, payment_mode, operator_staff_name, official_staff_name, department, reason, timestamp, date_str)
            VALUES (?, 'PAID', ?, ?, ?, ?, ?, 'Student/Staff (Personal)', 'Personal', 'Personal Photocopy', ?, ?)
            """, (sale_id, copies, self.cost_per_copy, total_amount, pay_mode, operator, timestamp, date_str))

            # Deduct from paper stock
            new_stock = current_stock - copies
            cur.execute("UPDATE system_config SET value = ? WHERE key = 'paper_stock_sheets'", (str(new_stock),))

            conn.commit()
        except Exception as e:
            conn.rollback()
            conn.close()
            QMessageBox.critical(self, "Error", f"Failed to record copy transaction: {str(e)}")
            return

        conn.close()
        QMessageBox.information(self, "Success", f"Recorded {copies} paid copies (₹{total_amount:.2f}). Paper stock updated.")
        self.paid_copies_spin.setValue(1)
        self.refresh_data()
        self.paper_updated.emit()

    def record_official_copies(self):
        staff = self.staff_name_edit.text().strip()
        dept = self.dept_combo.currentText().strip()
        copies = self.official_copies_spin.value()
        reason = self.reason_edit.text().strip()

        if not staff:
            QMessageBox.warning(self, "Missing Staff Name", "Please enter the staff member's name.")
            return

        if not reason:
            QMessageBox.warning(self, "Missing Reason", "Please provide the official college purpose/reason for paper copies.")
            return

        current_stock = int(get_config("paper_stock_sheets", "5000"))
        if copies > current_stock:
            QMessageBox.warning(self, "Insufficient Paper Stock", f"Only {current_stock} sheets available in store.")
            return

        operator = self.current_user['full_name'] if self.current_user else "Store Operator"
        operator_id = self.current_user['id'] if self.current_user else None

        now_dt = time_server.get_now()
        timestamp = time_server.get_datetime_str()
        date_str = time_server.get_date_str()
        receipt_no = f"OFF-{now_dt.strftime('%Y%m%d%H%M%S')}"

        conn = get_connection()
        cur = conn.cursor()

        try:
            # Insert into sales with zero amount
            cur.execute("""
            INSERT INTO sales (receipt_no, sale_type, total_amount, payment_mode, staff_id, staff_name, timestamp, date_str, notes)
            VALUES (?, 'COPY_OFFICIAL', 0.0, 'Free_Official', operator_id, operator, timestamp, date_str, ?)
            """, (receipt_no, f"Official Copy: {copies} sheets for {staff} ({dept}) - {reason}"))

            sale_id = cur.lastrowid

            # Insert into copy_transactions
            cur.execute("""
            INSERT INTO copy_transactions (sale_id, copy_type, num_copies, cost_per_copy, total_amount, payment_mode, operator_staff_name, official_staff_name, department, reason, timestamp, date_str)
            VALUES (?, 'OFFICIAL', ?, 0.0, 0.0, 'Free_Official', ?, ?, ?, ?, ?, ?)
            """, (sale_id, copies, operator, staff, dept, reason, timestamp, date_str))

            # Deduct from paper stock
            new_stock = current_stock - copies
            cur.execute("UPDATE system_config SET value = ? WHERE key = 'paper_stock_sheets'", (str(new_stock),))

            conn.commit()
        except Exception as e:
            conn.rollback()
            conn.close()
            QMessageBox.critical(self, "Error", f"Failed to record official copies: {str(e)}")
            return

        conn.close()
        QMessageBox.information(self, "Logged Successfully", f"Audited & logged {copies} official copies for '{staff}' ({dept}).")
        self.staff_name_edit.clear()
        self.reason_edit.clear()
        self.official_copies_spin.setValue(10)
        self.refresh_data()
        self.paper_updated.emit()

