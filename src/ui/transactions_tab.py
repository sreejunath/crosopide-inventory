"""
Crosop Inventory - Transaction History & Custom Date Analytics
Allows filtering and reporting all store sales and copy transactions by custom date range, payment mode, and type.
"""
from datetime import datetime, timedelta
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QComboBox, QDateEdit,
    QHeaderView, QMessageBox, QGroupBox, QFrame, QFileDialog
)
from PySide6.QtCore import Qt, QDate
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

from ..database import get_connection
from ..time_sync import time_server

class TransactionsTab(QWidget):
    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.setup_ui()
        self.load_transactions()

    def set_current_user(self, user):
        self.current_user = user

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # Filter Control Panel
        filter_box = QFrame()
        filter_box.setObjectName("SaasCard")
        filter_layout = QHBoxLayout(filter_box)
        filter_layout.setContentsMargins(14, 14, 14, 14)
        filter_layout.setSpacing(12)

        filter_layout.addWidget(QLabel("From Date:"))
        self.from_date = QDateEdit()
        self.from_date.setCalendarPopup(True)
        self.from_date.setDate(QDate.currentDate().addDays(-7))
        filter_layout.addWidget(self.from_date)

        filter_layout.addWidget(QLabel("To Date:"))
        self.to_date = QDateEdit()
        self.to_date.setCalendarPopup(True)
        self.to_date.setDate(QDate.currentDate())
        filter_layout.addWidget(self.to_date)

        filter_layout.addWidget(QLabel("Type:"))
        self.type_combo = QComboBox()
        self.type_combo.addItems(["All Types", "Item Sales", "Paid Copies", "Official Free Copies"])
        filter_layout.addWidget(self.type_combo)

        filter_layout.addWidget(QLabel("Payment:"))
        self.pay_combo = QComboBox()
        self.pay_combo.addItems(["All Modes", "Cash", "UPI", "Card", "College_Account", "Free_Official"])
        filter_layout.addWidget(self.pay_combo)

        self.apply_btn = QPushButton("🔍 Filter")
        self.apply_btn.clicked.connect(self.load_transactions)
        filter_layout.addWidget(self.apply_btn)

        self.today_btn = QPushButton("Today Only")
        self.today_btn.setObjectName("BtnSecondary")
        self.today_btn.clicked.connect(self.set_today_filter)
        filter_layout.addWidget(self.today_btn)

        self.export_btn = QPushButton("📤 Export to Excel")
        self.export_btn.setObjectName("BtnSecondary")
        self.export_btn.clicked.connect(self.export_to_excel)
        filter_layout.addWidget(self.export_btn)

        main_layout.addWidget(filter_box)

        # Summary Metrics Ribbon for the filtered range
        summary_frame = QFrame()
        summary_frame.setStyleSheet("background-color: #FFFFFF; border: 1.5px solid #CBD5E1; border-radius: 8px; padding: 10px;")
        summary_layout = QHBoxLayout(summary_frame)

        self.sum_revenue_lbl = QLabel("₹0.00")
        self.sum_revenue_lbl.setStyleSheet("color: #16A34A; font-size: 18px; font-weight: 900;")

        self.sum_trans_lbl = QLabel("0")
        self.sum_trans_lbl.setStyleSheet("color: #0D3B66; font-size: 18px; font-weight: 900;")

        self.sum_paid_copies_lbl = QLabel("0")
        self.sum_paid_copies_lbl.setStyleSheet("color: #1E40AF; font-size: 18px; font-weight: 900;")

        self.sum_official_copies_lbl = QLabel("0")
        self.sum_official_copies_lbl.setStyleSheet("color: #EA580C; font-size: 18px; font-weight: 900;")

        def add_sub(title, w):
            v = QVBoxLayout()
            l = QLabel(title)
            l.setObjectName("MetricTitle")
            v.addWidget(l)
            v.addWidget(w)
            summary_layout.addLayout(v)

        add_sub("Filtered Total Revenue", self.sum_revenue_lbl)
        summary_layout.addSpacing(20)
        add_sub("Total Transactions", self.sum_trans_lbl)
        summary_layout.addSpacing(20)
        add_sub("Paid Copies Sold", self.sum_paid_copies_lbl)
        summary_layout.addSpacing(20)
        add_sub("Official Staff Copies (Free)", self.sum_official_copies_lbl)

        main_layout.addWidget(summary_frame)

        # Transactions Table
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            "Receipt No", "Date & Time", "Type", "Items / Summary", "Total Amount", "Payment Mode", "Staff Operator"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        main_layout.addWidget(self.table)

    def set_today_filter(self):
        curr = QDate.currentDate()
        self.from_date.setDate(curr)
        self.to_date.setDate(curr)
        self.load_transactions()

    def load_transactions(self):
        from_str = self.from_date.date().toString("yyyy-MM-dd")
        to_str = self.to_date.date().toString("yyyy-MM-dd")
        type_choice = self.type_combo.currentText()
        pay_choice = self.pay_combo.currentText()

        conn = get_connection()
        cur = conn.cursor()

        query = """
        SELECT s.id, s.receipt_no, s.sale_type, s.total_amount, s.payment_mode, s.staff_name, s.timestamp, s.date_str, s.notes,
               (SELECT GROUP_CONCAT(si.item_name || ' (x' || si.quantity || ')', ', ') FROM sale_items si WHERE si.sale_id = s.id) as items_summary
        FROM sales s
        WHERE s.date_str >= ? AND s.date_str <= ?
        """
        params = [from_str, to_str]

        if type_choice == "Item Sales":
            query += " AND s.sale_type = 'ITEM_SALE'"
        elif type_choice == "Paid Copies":
            query += " AND s.sale_type = 'COPY_PAID'"
        elif type_choice == "Official Free Copies":
            query += " AND s.sale_type = 'COPY_OFFICIAL'"

        if pay_choice != "All Modes":
            query += " AND s.payment_mode = ?"
            params.append(pay_choice)

        query += " ORDER BY s.id DESC"

        cur.execute(query, tuple(params))
        self.current_rows = [dict(r) for r in cur.fetchall()]

        # Compute summary stats for the range
        cur.execute("""
        SELECT 
            COALESCE(SUM(total_amount), 0) as total_rev,
            COUNT(*) as total_count
        FROM sales
        WHERE date_str >= ? AND date_str <= ?
        """, (from_str, to_str))
        gen_stats = cur.fetchone()

        cur.execute("""
        SELECT 
            COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN num_copies ELSE 0 END), 0) as paid_c,
            COALESCE(SUM(CASE WHEN copy_type = 'OFFICIAL' THEN num_copies ELSE 0 END), 0) as off_c
        FROM copy_transactions
        WHERE date_str >= ? AND date_str <= ?
        """, (from_str, to_str))
        copy_stats = cur.fetchone()

        conn.close()

        self.sum_revenue_lbl.setText(f"₹{gen_stats['total_rev']:.2f}")
        self.sum_trans_lbl.setText(f"{gen_stats['total_count']}")
        self.sum_paid_copies_lbl.setText(f"{copy_stats['paid_c']} Copies")
        self.sum_official_copies_lbl.setText(f"{copy_stats['off_c']} Copies")

        self.display_transactions(self.current_rows)

    def display_transactions(self, rows):
        self.table.setRowCount(len(rows))
        for r_idx, r in enumerate(rows):
            self.table.setItem(r_idx, 0, QTableWidgetItem(r['receipt_no']))
            self.table.setItem(r_idx, 1, QTableWidgetItem(r['timestamp']))

            type_item = QTableWidgetItem(r['sale_type'])
            if r['sale_type'] == 'COPY_OFFICIAL':
                type_item.setForeground(Qt.darkRed)
            elif r['sale_type'] == 'COPY_PAID':
                type_item.setForeground(Qt.darkGreen)
            else:
                type_item.setForeground(Qt.darkBlue)
            self.table.setItem(r_idx, 2, type_item)

            summary_text = r['items_summary'] or r['notes'] or "-"
            self.table.setItem(r_idx, 3, QTableWidgetItem(summary_text))

            amt_item = QTableWidgetItem(f"₹{r['total_amount']:.2f}")
            f = amt_item.font()
            f.setBold(True)
            amt_item.setFont(f)
            self.table.setItem(r_idx, 4, amt_item)

            self.table.setItem(r_idx, 5, QTableWidgetItem(r['payment_mode']))
            self.table.setItem(r_idx, 6, QTableWidgetItem(r['staff_name']))

    def export_to_excel(self):
        if not hasattr(self, 'current_rows') or not self.current_rows:
            QMessageBox.information(self, "No Data", "No transactions found in the selected date filter to export.")
            return

        file_path, _ = QFileDialog.getSaveFileName(self, "Save Transactions Report", "crosop_sales_report.xlsx", "Excel Files (*.xlsx)")
        if not file_path:
            return

        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Sales & Audit Report"

            headers = ["Receipt No", "Timestamp", "Type", "Details / Items", "Total Amount (₹)", "Payment Mode", "Staff Operator"]
            ws.append(headers)

            header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
            header_fill = PatternFill(start_color="0D3B66", end_color="0D3B66", fill_type="solid")
            for col_num in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_num)
                cell.font = header_font
                cell.fill = header_fill

            for r in self.current_rows:
                ws.append([
                    r['receipt_no'],
                    r['timestamp'],
                    r['sale_type'],
                    r['items_summary'] or r['notes'] or "-",
                    r['total_amount'],
                    r['payment_mode'],
                    r['staff_name']
                ])

            for col in ws.columns:
                max_len = max(len(str(cell.value or '')) for cell in col)
                col_letter = openpyxl.utils.get_column_letter(col[0].column)
                ws.column_dimensions[col_letter].width = max(max_len + 3, 14)

            wb.save(file_path)
            QMessageBox.information(self, "Export Successful", f"Transactions report exported successfully to:\n{file_path}")

        except Exception as e:
            QMessageBox.critical(self, "Export Error", f"Could not export report: {str(e)}")
