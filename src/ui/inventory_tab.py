"""
Crosop Inventory - Inventory Management
Features:
- Live stock levels (In Stock, Low Stock, Out of Stock)
- Easy manual item adding & editing
- Bulk Excel Sheet Import (.xlsx) & Export using openpyxl
- Download sample Excel template
"""
import os
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QComboBox, QSpinBox,
    QDoubleSpinBox, QHeaderView, QMessageBox, QGroupBox, QDialog,
    QFileDialog, QFrame
)
from PySide6.QtCore import Qt, Signal
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

from ..database import get_connection
from ..time_sync import time_server

class ItemEditDialog(QDialog):
    def __init__(self, item_data=None, parent=None):
        super().__init__(parent)
        self.item_data = item_data
        self.setWindowTitle("Edit Inventory Item" if item_data else "Add New Inventory Item")
        self.setFixedSize(420, 440)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 20, 20, 20)

        title = QLabel("Item Information Details")
        title.setStyleSheet("font-size: 15px; font-weight: 800; color: #0D3B66;")
        layout.addWidget(title)

        layout.addWidget(QLabel("Item Code / Barcode:"))
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("e.g. STN-101")
        layout.addWidget(self.code_edit)

        layout.addWidget(QLabel("Item Name:"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Blue Gel Pen (0.5mm)")
        layout.addWidget(self.name_edit)

        layout.addWidget(QLabel("Category:"))
        self.cat_combo = QComboBox()
        self.cat_combo.setEditable(True)
        self.cat_combo.addItems(["Stationery", "Notebooks", "Paper", "Electronics", "Drawing", "Lab Supplies", "Accessories", "Miscellaneous"])
        layout.addWidget(self.cat_combo)

        # Prices
        prices_box = QHBoxLayout()
        v1 = QVBoxLayout()
        v1.addWidget(QLabel("Selling Price (₹):"))
        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.1, 99999.0)
        self.price_spin.setValue(10.0)
        v1.addWidget(self.price_spin)
        prices_box.addLayout(v1)

        v2 = QVBoxLayout()
        v2.addWidget(QLabel("Cost Price (₹):"))
        self.cost_spin = QDoubleSpinBox()
        self.cost_spin.setRange(0.0, 99999.0)
        self.cost_spin.setValue(6.0)
        v2.addWidget(self.cost_spin)
        prices_box.addLayout(v2)
        layout.addLayout(prices_box)

        # Stock & Alerts
        stock_box = QHBoxLayout()
        v3 = QVBoxLayout()
        v3.addWidget(QLabel("Current Stock:"))
        self.stock_spin = QSpinBox()
        self.stock_spin.setRange(0, 99999)
        self.stock_spin.setValue(50)
        v3.addWidget(self.stock_spin)
        stock_box.addLayout(v3)

        v4 = QVBoxLayout()
        v4.addWidget(QLabel("Min Alert Level:"))
        self.alert_spin = QSpinBox()
        self.alert_spin.setRange(0, 9999)
        self.alert_spin.setValue(10)
        v4.addWidget(self.alert_spin)
        stock_box.addLayout(v4)

        v5 = QVBoxLayout()
        v5.addWidget(QLabel("Unit:"))
        self.unit_combo = QComboBox()
        self.unit_combo.setEditable(True)
        self.unit_combo.addItems(["Pcs", "Box", "Pack", "Ream", "Pad", "Set", "Sheets"])
        v5.addWidget(self.unit_combo)
        stock_box.addLayout(v5)
        layout.addLayout(stock_box)

        layout.addStretch()

        btn_box = QHBoxLayout()
        save_btn = QPushButton("Save Item")
        save_btn.clicked.connect(self.save_item)
        btn_box.addWidget(save_btn)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)
        layout.addLayout(btn_box)

        if self.item_data:
            self.code_edit.setText(self.item_data['item_code'])
            self.name_edit.setText(self.item_data['name'])
            self.cat_combo.setCurrentText(self.item_data['category'])
            self.price_spin.setValue(self.item_data['unit_price'])
            self.cost_spin.setValue(self.item_data['cost_price'])
            self.stock_spin.setValue(self.item_data['stock_quantity'])
            self.alert_spin.setValue(self.item_data['min_alert_stock'])
            self.unit_combo.setCurrentText(self.item_data['unit'])

    def save_item(self):
        code = self.code_edit.text().strip()
        name = self.name_edit.text().strip()
        cat = self.cat_combo.currentText().strip()

        if not code or not name:
            QMessageBox.warning(self, "Validation", "Item Code and Item Name are required.")
            return

        price = self.price_spin.value()
        cost = self.cost_spin.value()
        stock = self.stock_spin.value()
        alert = self.alert_spin.value()
        unit = self.unit_combo.currentText().strip() or "Pcs"
        now_str = time_server.get_datetime_str()

        conn = get_connection()
        cur = conn.cursor()

        try:
            if self.item_data:
                cur.execute("""
                UPDATE inventory SET item_code = ?, name = ?, category = ?, unit_price = ?,
                       cost_price = ?, stock_quantity = ?, min_alert_stock = ?, unit = ?, updated_at = ?
                WHERE id = ?
                """, (code, name, cat, price, cost, stock, alert, unit, now_str, self.item_data['id']))
            else:
                cur.execute("""
                INSERT INTO inventory (item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (code, name, cat, price, cost, stock, alert, unit, now_str))
            conn.commit()
        except Exception as e:
            conn.close()
            QMessageBox.critical(self, "Database Error", f"Could not save item: {str(e)}")
            return

        conn.close()
        self.accept()


class InventoryTab(QWidget):
    inventory_changed = Signal()

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.setup_ui()
        self.load_inventory()

    def set_current_user(self, user):
        self.current_user = user

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # Top Control Bar
        top_bar = QHBoxLayout()

        top_bar.addWidget(QLabel("Filter Stock:"))
        self.filter_combo = QComboBox()
        self.filter_combo.addItems(["All Items", "In Stock Only", "Low Stock Only (⚠️)", "Out of Stock Only (❌)"])
        self.filter_combo.currentIndexChanged.connect(self.load_inventory)
        top_bar.addWidget(self.filter_combo)

        top_bar.addWidget(QLabel("Search:"))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search item code, name, category...")
        self.search_edit.textChanged.connect(self.filter_table)
        top_bar.addWidget(self.search_edit)

        top_bar.addStretch()

        # Action Buttons
        self.add_btn = QPushButton("➕ Add Item")
        self.add_btn.clicked.connect(self.add_new_item)
        top_bar.addWidget(self.add_btn)

        self.import_btn = QPushButton("📥 Import Excel")
        self.import_btn.setObjectName("BtnSecondary")
        self.import_btn.clicked.connect(self.import_excel)
        top_bar.addWidget(self.import_btn)

        self.export_btn = QPushButton("📤 Export Excel")
        self.export_btn.setObjectName("BtnSecondary")
        self.export_btn.clicked.connect(self.export_excel)
        top_bar.addWidget(self.export_btn)

        self.template_btn = QPushButton("📄 Sample Template")
        self.template_btn.setObjectName("BtnSecondary")
        self.template_btn.clicked.connect(self.download_template)
        top_bar.addWidget(self.template_btn)

        main_layout.addLayout(top_bar)

        # Inventory Table in SaasCard Frame
        table_frame = QFrame()
        table_frame.setObjectName("SaasCard")
        t_layout = QVBoxLayout(table_frame)
        t_layout.setContentsMargins(12, 12, 12, 12)

        self.table = QTableWidget()
        self.table.setColumnCount(9)
        self.table.setHorizontalHeaderLabels([
            "Code", "Name", "Category", "Price", "Cost", "Stock", "Unit", "Status", "Actions"
        ])
        self.table.setColumnWidth(0, 90)
        self.table.setColumnWidth(1, 240)
        self.table.setColumnWidth(2, 120)
        self.table.setColumnWidth(3, 90)
        self.table.setColumnWidth(4, 90)
        self.table.setColumnWidth(5, 80)
        self.table.setColumnWidth(6, 70)
        self.table.setColumnWidth(7, 140)
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(40)
        t_layout.addWidget(self.table)

        main_layout.addWidget(table_frame, 1)

    def load_inventory(self):
        filter_text = self.filter_combo.currentText()
        conn = get_connection()
        cur = conn.cursor()

        query = "SELECT id, item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit FROM inventory"
        if "In Stock Only" in filter_text:
            query += " WHERE stock_quantity > min_alert_stock"
        elif "Low Stock Only" in filter_text:
            query += " WHERE stock_quantity > 0 AND stock_quantity <= min_alert_stock"
        elif "Out of Stock Only" in filter_text:
            query += " WHERE stock_quantity <= 0"

        query += " ORDER BY CASE WHEN stock_quantity <= 0 THEN 1 WHEN stock_quantity <= min_alert_stock THEN 2 ELSE 3 END, name ASC"

        cur.execute(query)
        self.items = [dict(r) for r in cur.fetchall()]
        conn.close()

        self.display_items(self.items)

    def display_items(self, items_list):
        self.table.setRowCount(len(items_list))
        for r_idx, it in enumerate(items_list):
            self.table.setItem(r_idx, 0, QTableWidgetItem(it['item_code']))
            self.table.setItem(r_idx, 1, QTableWidgetItem(it['name']))
            self.table.setItem(r_idx, 2, QTableWidgetItem(it['category']))
            self.table.setItem(r_idx, 3, QTableWidgetItem(f"₹{it['unit_price']:.2f}"))
            self.table.setItem(r_idx, 4, QTableWidgetItem(f"₹{it['cost_price']:.2f}"))
            self.table.setItem(r_idx, 5, QTableWidgetItem(str(it['stock_quantity'])))
            self.table.setItem(r_idx, 6, QTableWidgetItem(it['unit']))

            # Status Badge
            status_item = QTableWidgetItem()
            qty = it['stock_quantity']
            alert = it['min_alert_stock']
            if qty <= 0:
                status_item.setText("❌ OUT OF STOCK")
                status_item.setForeground(Qt.red)
            elif qty <= alert:
                status_item.setText(f"⚠️ LOW STOCK ({qty})")
                status_item.setForeground(Qt.darkYellow)
            else:
                status_item.setText("✅ IN STOCK")
                status_item.setForeground(Qt.darkGreen)
            self.table.setItem(r_idx, 7, status_item)

            # Actions
            btn_widget = QWidget()
            h_layout = QHBoxLayout(btn_widget)
            h_layout.setContentsMargins(0, 0, 0, 0)
            h_layout.setSpacing(4)

            edit_btn = QPushButton("✏️")
            edit_btn.setToolTip("Edit Item")
            edit_btn.setFixedWidth(32)
            edit_btn.clicked.connect(lambda _, item=it: self.edit_item(item))
            h_layout.addWidget(edit_btn)

            del_btn = QPushButton("🗑️")
            del_btn.setToolTip("Delete Item")
            del_btn.setFixedWidth(32)
            del_btn.setObjectName("DangerBtn")
            del_btn.clicked.connect(lambda _, item=it: self.delete_item(item))
            h_layout.addWidget(del_btn)

            self.table.setCellWidget(r_idx, 8, btn_widget)

    def filter_table(self, query):
        q = query.strip().lower()
        if not q:
            self.display_items(self.items)
            return
        filtered = [
            it for it in self.items
            if q in it['name'].lower() or q in it['item_code'].lower() or q in it['category'].lower()
        ]
        self.display_items(filtered)

    def add_new_item(self):
        dlg = ItemEditDialog(parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.load_inventory()
            self.inventory_changed.emit()

    def edit_item(self, item):
        dlg = ItemEditDialog(item_data=item, parent=self)
        if dlg.exec() == QDialog.Accepted:
            self.load_inventory()
            self.inventory_changed.emit()

    def delete_item(self, item):
        res = QMessageBox.question(
            self, "Confirm Delete",
            f"Are you sure you want to delete '{item['name']}' ({item['item_code']})?",
            QMessageBox.Yes | QMessageBox.No
        )
        if res == QMessageBox.Yes:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute("DELETE FROM inventory WHERE id = ?", (item['id'],))
            conn.commit()
            conn.close()
            self.load_inventory()
            self.inventory_changed.emit()

    def import_excel(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Inventory Excel Sheet", "", "Excel Files (*.xlsx *.xls)")
        if not file_path:
            return

        try:
            wb = openpyxl.load_workbook(file_path, data_only=True)
            sheet = wb.active

            rows = list(sheet.iter_rows(values_only=True))
            if len(rows) < 2:
                QMessageBox.warning(self, "Invalid File", "Excel file is empty or missing headers.")
                return

            header = [str(c).strip().lower() if c else "" for c in rows[0]]
            # Find column indexes
            def find_col(*aliases):
                for a in aliases:
                    for idx, h in enumerate(header):
                        if a in h:
                            return idx
                return -1

            idx_code = find_col("code", "barcode", "sku", "item code")
            idx_name = find_col("name", "item name", "product")
            idx_cat = find_col("category", "type")
            idx_price = find_col("price", "selling price", "mrp", "unit price")
            idx_cost = find_col("cost", "purchase price")
            idx_stock = find_col("stock", "quantity", "qty")
            idx_alert = find_col("alert", "min stock", "threshold")
            idx_unit = find_col("unit", "uom")

            if idx_code == -1 or idx_name == -1 or idx_price == -1:
                QMessageBox.critical(self, "Invalid Format", "Excel sheet must contain at least 'Item Code', 'Item Name', and 'Unit Price' columns.")
                return

            conn = get_connection()
            cur = conn.cursor()
            added = 0
            updated = 0
            now_str = time_server.get_datetime_str()

            for row in rows[1:]:
                if not row or row[idx_code] is None or row[idx_name] is None:
                    continue

                code = str(row[idx_code]).strip()
                name = str(row[idx_name]).strip()
                cat = str(row[idx_cat]).strip() if idx_cat != -1 and row[idx_cat] else "Stationery"
                price = float(row[idx_price]) if idx_price != -1 and row[idx_price] is not None else 10.0
                cost = float(row[idx_cost]) if idx_cost != -1 and row[idx_cost] is not None else 0.0
                stock = int(row[idx_stock]) if idx_stock != -1 and row[idx_stock] is not None else 0
                alert = int(row[idx_alert]) if idx_alert != -1 and row[idx_alert] is not None else 5
                unit = str(row[idx_unit]).strip() if idx_unit != -1 and row[idx_unit] else "Pcs"

                cur.execute("SELECT id FROM inventory WHERE item_code = ?", (code,))
                existing = cur.fetchone()

                if existing:
                    cur.execute("""
                    UPDATE inventory SET name = ?, category = ?, unit_price = ?, cost_price = ?,
                           stock_quantity = stock_quantity + ?, min_alert_stock = ?, unit = ?, updated_at = ?
                    WHERE id = ?
                    """, (name, cat, price, cost, stock, alert, unit, now_str, existing['id']))
                    updated += 1
                else:
                    cur.execute("""
                    INSERT INTO inventory (item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (code, name, cat, price, cost, stock, alert, unit, now_str))
                    added += 1

            conn.commit()
            conn.close()

            QMessageBox.information(self, "Import Successful", f"Excel import completed!\nAdded new: {added}\nUpdated stock: {updated}")
            self.load_inventory()
            self.inventory_changed.emit()

        except Exception as e:
            QMessageBox.critical(self, "Import Error", f"Failed to import Excel file: {str(e)}")

    def export_excel(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Inventory Excel", "crosop_inventory_export.xlsx", "Excel Files (*.xlsx)")
        if not file_path:
            return

        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Inventory Catalog"

            headers = ["Item Code", "Item Name", "Category", "Selling Price (₹)", "Cost Price (₹)", "Stock Quantity", "Min Alert Level", "Unit", "Status"]
            ws.append(headers)

            # Style Header
            header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
            header_fill = PatternFill(start_color="0D3B66", end_color="0D3B66", fill_type="solid")
            for col_num in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_num)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center", vertical="center")

            for it in self.items:
                status = "In Stock"
                if it['stock_quantity'] <= 0:
                    status = "Out of Stock"
                elif it['stock_quantity'] <= it['min_alert_stock']:
                    status = "Low Stock"

                ws.append([
                    it['item_code'], it['name'], it['category'], it['unit_price'],
                    it['cost_price'], it['stock_quantity'], it['min_alert_stock'], it['unit'], status
                ])

            # Auto fit width
            for col in ws.columns:
                max_len = max(len(str(cell.value or '')) for cell in col)
                col_letter = openpyxl.utils.get_column_letter(col[0].column)
                ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

            wb.save(file_path)
            QMessageBox.information(self, "Export Completed", f"Successfully exported inventory to:\n{file_path}")

        except Exception as e:
            QMessageBox.critical(self, "Export Failed", f"Could not export Excel file: {str(e)}")

    def download_template(self):
        file_path, _ = QFileDialog.getSaveFileName(self, "Save Sample Excel Template", "crosop_inventory_template.xlsx", "Excel Files (*.xlsx)")
        if not file_path:
            return

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Import Template"

        headers = ["Item Code", "Item Name", "Category", "Unit Price", "Cost Price", "Stock Quantity", "Min Alert Stock", "Unit"]
        ws.append(headers)

        # Style Header
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")
        for col_num in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_num)
            cell.font = header_font
            cell.fill = header_fill

        # Sample rows
        sample_rows = [
            ["PEN-01", "Cello Butterflow Blue", "Stationery", 10.0, 6.0, 100, 20, "Pcs"],
            ["NB-01", "Classmate Spiral Notebook", "Notebooks", 75.0, 52.0, 50, 10, "Pcs"],
            ["PPR-A4", "JK Copier Paper 75GSM", "Paper", 310.0, 240.0, 40, 5, "Ream"],
            ["MTR-01", "Geometry Compass Set", "Stationery", 85.0, 55.0, 30, 5, "Set"]
        ]
        for row in sample_rows:
            ws.append(row)

        for col in ws.columns:
            max_len = max(len(str(cell.value or '')) for cell in col)
            col_letter = openpyxl.utils.get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 3, 15)

        wb.save(file_path)
        QMessageBox.information(self, "Template Saved", f"Sample Excel template saved successfully at:\n{file_path}\nStaff can now fill in rows and use 'Import Excel'.")

