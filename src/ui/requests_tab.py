"""
Crosop Inventory - Staff Item Requests Tab
Allows store staff and faculties to request new items or restocks to the store.
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QComboBox, QSpinBox,
    QHeaderView, QMessageBox, QGroupBox, QTextEdit, QFrame
)
from PySide6.QtCore import Qt, Signal
from ..database import get_connection
from ..time_sync import time_server

class RequestsTab(QWidget):
    request_submitted = Signal()

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.setup_ui()
        self.load_requests()

    def set_current_user(self, user):
        self.current_user = user

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(14)

        # Top Section: New Request Form
        form_box = QFrame()
        form_box.setObjectName("SaasCard")
        form_layout = QVBoxLayout(form_box)
        form_layout.setContentsMargins(16, 16, 16, 16)
        form_layout.setSpacing(12)

        form_title = QLabel("Submit New Restock / Procurement Request")
        form_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #0F172A;")
        form_layout.addWidget(form_title)

        grid = QGridLayout()

        grid.addWidget(QLabel("Item Name:"), 0, 0)
        self.item_name_edit = QLineEdit()
        self.item_name_edit.setPlaceholderText("e.g. Engineering Graph Paper Pads, Scientific Calculators...")
        grid.addWidget(self.item_name_edit, 0, 1)

        grid.addWidget(QLabel("Category:"), 0, 2)
        self.cat_combo = QComboBox()
        self.cat_combo.setEditable(True)
        self.cat_combo.addItems(["Stationery", "Paper", "Notebooks", "Drawing", "Electronics", "Lab Supplies", "Other"])
        grid.addWidget(self.cat_combo, 0, 3)

        grid.addWidget(QLabel("Quantity Needed:"), 1, 0)
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 9999)
        self.qty_spin.setValue(10)
        grid.addWidget(self.qty_spin, 1, 1)

        grid.addWidget(QLabel("Urgency Level:"), 1, 2)
        self.urgency_combo = QComboBox()
        self.urgency_combo.addItems(["Normal", "High", "Urgent"])
        grid.addWidget(self.urgency_combo, 1, 3)

        grid.addWidget(QLabel("Reason / Justification:"), 2, 0)
        self.reason_edit = QLineEdit()
        self.reason_edit.setPlaceholderText("e.g. Required by Mechanical dept students for engineering graphics project")
        grid.addWidget(self.reason_edit, 2, 1, 1, 2)

        self.submit_btn = QPushButton("📨 Submit Restock Request")
        self.submit_btn.setFixedHeight(36)
        self.submit_btn.clicked.connect(self.submit_request)
        grid.addWidget(self.submit_btn, 2, 3)

        form_layout.addLayout(grid)
        main_layout.addWidget(form_box)

        # Bottom Section: Request History Table
        history_box = QFrame()
        history_box.setObjectName("SaasCard")
        history_layout = QVBoxLayout(history_box)
        history_layout.setContentsMargins(16, 16, 16, 16)
        history_layout.setSpacing(10)

        top_hist = QHBoxLayout()
        hist_title = QLabel("Procurement Status Tracker")
        hist_title.setStyleSheet("font-size: 14px; font-weight: 800; color: #0F172A;")
        top_hist.addWidget(hist_title)
        top_hist.addStretch()
        refresh_btn = QPushButton("🔄 Refresh")
        refresh_btn.setObjectName("BtnSecondary")
        refresh_btn.clicked.connect(self.load_requests)
        top_hist.addWidget(refresh_btn)
        history_layout.addLayout(top_hist)

        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels([
            "Date", "Item Name", "Category", "Qty", "Urgency", "Requested By", "Status", "Admin Remarks"
        ])
        self.table.setColumnWidth(0, 100)
        self.table.setColumnWidth(1, 200)
        self.table.setColumnWidth(2, 120)
        self.table.setColumnWidth(3, 70)
        self.table.setColumnWidth(4, 90)
        self.table.setColumnWidth(5, 140)
        self.table.setColumnWidth(6, 100)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(40)
        history_layout.addWidget(self.table)

        main_layout.addWidget(history_box, 1)

    def submit_request(self):
        item_name = self.item_name_edit.text().strip()
        cat = self.cat_combo.currentText().strip()
        qty = self.qty_spin.value()
        urgency = self.urgency_combo.currentText()
        reason = self.reason_edit.text().strip()

        if not item_name:
            QMessageBox.warning(self, "Missing Name", "Please enter the item name.")
            return

        if not reason:
            QMessageBox.warning(self, "Missing Reason", "Please provide a reason or note for this request.")
            return

        staff_name = self.current_user['full_name'] if self.current_user else "Store Staff"
        now_str = time_server.get_datetime_str()

        conn = get_connection()
        cur = conn.cursor()
        try:
            cur.execute("""
            INSERT INTO item_requests (item_name, category, quantity, urgency, reason, requested_by_staff_name, status, requested_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 'Pending', ?, ?)
            """, (item_name, cat, qty, urgency, reason, staff_name, now_str, now_str))
            conn.commit()
        except Exception as e:
            conn.close()
            QMessageBox.critical(self, "Error", f"Could not submit request: {str(e)}")
            return

        conn.close()
        QMessageBox.information(self, "Submitted", f"Request for '{item_name}' (Qty: {qty}) submitted successfully to Admin.")
        self.item_name_edit.clear()
        self.reason_edit.clear()
        self.qty_spin.setValue(10)
        self.load_requests()
        self.request_submitted.emit()

    def load_requests(self):
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("""
        SELECT requested_at, item_name, category, quantity, urgency, requested_by_staff_name, status, admin_remarks
        FROM item_requests
        ORDER BY CASE WHEN status = 'Pending' THEN 1 ELSE 2 END, id DESC
        """)
        rows = cur.fetchall()
        conn.close()

        self.table.setRowCount(len(rows))
        for r_idx, r in enumerate(rows):
            self.table.setItem(r_idx, 0, QTableWidgetItem(r['requested_at'].split(' ')[0]))
            self.table.setItem(r_idx, 1, QTableWidgetItem(r['item_name']))
            self.table.setItem(r_idx, 2, QTableWidgetItem(r['category']))
            self.table.setItem(r_idx, 3, QTableWidgetItem(str(r['quantity'])))

            urg_item = QTableWidgetItem(r['urgency'])
            if r['urgency'] == 'Urgent':
                urg_item.setForeground(Qt.red)
            elif r['urgency'] == 'High':
                urg_item.setForeground(Qt.darkYellow)
            self.table.setItem(r_idx, 4, urg_item)

            self.table.setItem(r_idx, 5, QTableWidgetItem(r['requested_by_staff_name']))

            status_item = QTableWidgetItem(r['status'])
            if r['status'] == 'Approved':
                status_item.setForeground(Qt.blue)
            elif r['status'] == 'Restocked':
                status_item.setForeground(Qt.darkGreen)
            elif r['status'] == 'Rejected':
                status_item.setForeground(Qt.red)
            else:
                status_item.setForeground(Qt.darkYellow)
            self.table.setItem(r_idx, 6, status_item)

            self.table.setItem(r_idx, 7, QTableWidgetItem(r['admin_remarks'] or "-"))

