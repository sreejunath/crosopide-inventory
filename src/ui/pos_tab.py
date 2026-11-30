"""
Crosop Inventory - Ultra-Easy Visual POS / Sales Counter
Designed like modern retail POS (Square, Shopify POS):
- Visual product tiles (1-click tap to add to bill)
- Category filter pills (Stationery, Notebooks, Paper, etc.)
- Quick +/- quantity adjustment in cart
- Big payment buttons (Cash, UPI, Card)
- Single-click checkout with instant receipt
"""
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView, QMessageBox,
    QFrame, QScrollArea, QDialog, QTextEdit
)
from PySide6.QtCore import Qt, Signal
from ..database import get_connection
from ..time_sync import time_server

class SaleReceiptDialog(QDialog):
    def __init__(self, receipt_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Receipt - {receipt_data['receipt_no']}")
        self.setFixedSize(420, 500)
        self.data = receipt_data
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)

        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setStyleSheet("font-family: 'Courier New', monospace; font-size: 13px; background-color: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px;")

        items_lines = ""
        for it in self.data['items']:
            items_lines += f"{it['name'][:22]:<22} x{it['qty']:<2} ₹{it['subtotal']:.2f}\n"

        receipt_text = f"""
========================================
       CROSOP COLLEGE CENTRAL STORE     
       Managed with Crosop Inventory    
========================================
Receipt No : {self.data['receipt_no']}
Date & Time: {self.data['timestamp']}
Sync Source: {self.data['time_source']}
Operator   : {self.data['staff_name']}
Payment    : {self.data['payment_mode']}
----------------------------------------
ITEM                   QTY    AMOUNT
----------------------------------------
{items_lines}----------------------------------------
TOTAL AMOUNT : ₹{self.data['total_amount']:.2f}
========================================
     Thank you! College Central Store   
"""
        txt.setText(receipt_text)
        layout.addWidget(txt)

        close_btn = QPushButton("Done / Print")
        close_btn.setFixedHeight(40)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class ProductTile(QFrame):
    """Clickable modern product tile for 1-click addition to cart."""
    clicked = Signal(dict)

    def __init__(self, item_data, parent=None):
        super().__init__(parent)
        self.item_data = item_data
        self.setObjectName("ProductCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(132)
        self.setFixedHeight(132)
        self.setup_ui()

    def setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        # Category pill
        top_h = QHBoxLayout()
        cat_lbl = QLabel(self.item_data['category'])
        cat_lbl.setStyleSheet("font-size: 10px; font-weight: 700; color: #1E40AF; background: #EFF6FF; padding: 2px 6px; border-radius: 4px; border: none;")
        top_h.addWidget(cat_lbl)
        top_h.addStretch()

        stock_qty = self.item_data['stock_quantity']
        if stock_qty <= 0:
            stk_lbl = QLabel("Out of stock")
            stk_lbl.setStyleSheet("font-size: 10px; font-weight: 700; color: #EF4444; border: none; background: transparent;")
        elif stock_qty <= self.item_data['min_alert_stock']:
            stk_lbl = QLabel(f"Low: {stock_qty}")
            stk_lbl.setStyleSheet("font-size: 10px; font-weight: 700; color: #F59E0B; border: none; background: transparent;")
        else:
            stk_lbl = QLabel(f"Stock: {stock_qty}")
            stk_lbl.setStyleSheet("font-size: 10px; font-weight: 600; color: #10B981; border: none; background: transparent;")
        top_h.addWidget(stk_lbl)
        layout.addLayout(top_h)

        # Item name (clean 2-line height without overlapping)
        name_lbl = QLabel(self.item_data['name'])
        name_lbl.setObjectName("ProductCardName")
        name_lbl.setWordWrap(True)
        name_lbl.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        name_lbl.setFixedHeight(38)
        layout.addWidget(name_lbl)

        layout.addStretch()

        # Price in large bold text
        price_lbl = QLabel(f"₹{self.item_data['unit_price']:.2f}")
        price_lbl.setObjectName("ProductCardPrice")
        layout.addWidget(price_lbl)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.item_data)
        super().mousePressEvent(event)


class PosTab(QWidget):
    sale_completed = Signal()

    def __init__(self, current_user, parent=None):
        super().__init__(parent)
        self.current_user = current_user
        self.cart = [] # [{id, code, name, price, qty, subtotal, max_stock}]
        self.all_items = []
        self.current_category = "All"
        self.selected_payment = "Cash"
        self.setup_ui()
        self.load_inventory_items()

    def set_current_user(self, user):
        self.current_user = user

    def setup_ui(self):
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(18)

        # ================= LEFT: PRODUCT CATALOG & VISUAL GRID =================
        left_frame = QFrame()
        left_frame.setObjectName("SaasCard")
        left_layout = QVBoxLayout(left_frame)
        left_layout.setContentsMargins(16, 16, 16, 16)
        left_layout.setSpacing(12)

        # Top Search Bar
        search_box = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("🔍 Search by item name, barcode, or code...")
        self.search_edit.setFixedHeight(40)
        self.search_edit.textChanged.connect(self.filter_products)
        search_box.addWidget(self.search_edit)
        left_layout.addLayout(search_box)

        # Category Filter Bar (Touch / Click Pills)
        self.cat_bar_layout = QHBoxLayout()
        self.cat_bar_layout.setSpacing(8)
        self.cat_buttons = []
        categories = ["All", "Stationery", "Notebooks", "Paper", "Electronics", "Drawing"]
        for cat in categories:
            btn = QPushButton(cat)
            btn.setFixedHeight(32)
            btn.setCheckable(True)
            if cat == "All":
                btn.setChecked(True)
                btn.setStyleSheet("background-color: #0066FF; color: #FFFFFF; font-weight: 700; border-radius: 16px; padding: 4px 14px;")
            else:
                btn.setStyleSheet("background-color: #F1F5F9; color: #475569; font-weight: 600; border-radius: 16px; padding: 4px 14px; border: 1px solid #E2E8F0;")
            btn.clicked.connect(lambda _, c=cat: self.filter_by_category(c))
            self.cat_bar_layout.addWidget(btn)
            self.cat_buttons.append(btn)
        self.cat_bar_layout.addStretch()
        left_layout.addLayout(self.cat_bar_layout)

        # Scroll Area with Product Grid
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea { border: none; background-color: transparent; }")

        self.grid_container = QWidget()
        self.grid_container.setStyleSheet("background-color: transparent;")
        self.grid_layout = QGridLayout(self.grid_container)
        self.grid_layout.setSpacing(12)
        self.grid_layout.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.scroll.setWidget(self.grid_container)

        left_layout.addWidget(self.scroll, 1)
        main_layout.addWidget(left_frame, 6)

        # ================= RIGHT: CHECKOUT COUNTER & CART =================
        right_frame = QFrame()
        right_frame.setObjectName("SaasCard")
        right_layout = QVBoxLayout(right_frame)
        right_layout.setContentsMargins(18, 18, 18, 18)
        right_layout.setSpacing(14)

        # Cart Header
        cart_header = QHBoxLayout()
        cart_title = QLabel("Current Sale")
        cart_title.setStyleSheet("font-size: 16px; font-weight: 800; color: #0F172A;")
        cart_header.addWidget(cart_title)

        self.cart_items_count_lbl = QLabel("0 Items")
        self.cart_items_count_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #0066FF; background: #EFF6FF; padding: 2px 8px; border-radius: 10px;")
        cart_header.addWidget(self.cart_items_count_lbl)
        cart_header.addStretch()

        clear_btn = QPushButton("Clear")
        clear_btn.setObjectName("BtnSecondary")
        clear_btn.setFixedHeight(28)
        clear_btn.clicked.connect(self.clear_cart)
        cart_header.addWidget(clear_btn)
        right_layout.addLayout(cart_header)

        # Cart Table (with +/- buttons)
        self.cart_table = QTableWidget()
        self.cart_table.setColumnCount(4)
        self.cart_table.setHorizontalHeaderLabels(["Item Name", "Qty", "Amount", ""])
        self.cart_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.cart_table.setColumnWidth(1, 100)
        self.cart_table.setColumnWidth(2, 75)
        self.cart_table.setColumnWidth(3, 40)
        self.cart_table.verticalHeader().setDefaultSectionSize(42)
        right_layout.addWidget(self.cart_table, 1)

        # Payment Mode Buttons
        right_layout.addWidget(QLabel("Payment Method:"))
        pay_box = QHBoxLayout()
        pay_box.setSpacing(8)

        self.btn_cash = QPushButton("💵 Cash")
        self.btn_cash.setFixedHeight(38)
        self.btn_cash.clicked.connect(lambda: self.set_payment_mode("Cash"))
        pay_box.addWidget(self.btn_cash)

        self.btn_upi = QPushButton("📱 UPI / QR")
        self.btn_upi.setFixedHeight(38)
        self.btn_upi.clicked.connect(lambda: self.set_payment_mode("UPI"))
        pay_box.addWidget(self.btn_upi)

        self.btn_card = QPushButton("💳 Card")
        self.btn_card.setFixedHeight(38)
        self.btn_card.clicked.connect(lambda: self.set_payment_mode("Card"))
        pay_box.addWidget(self.btn_card)

        right_layout.addLayout(pay_box)
        self.set_payment_mode("Cash")

        # Total Card
        total_card = QFrame()
        total_card.setStyleSheet("background: #F8FAFC; border: 1.5px solid #E2E8F0; border-radius: 10px; padding: 12px;")
        t_box = QHBoxLayout(total_card)
        t_title = QLabel("Total Payable:")
        t_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #475569;")
        t_box.addWidget(t_title)
        t_box.addStretch()

        self.total_lbl = QLabel("₹0.00")
        self.total_lbl.setStyleSheet("font-size: 26px; font-weight: 900; color: #10B981;")
        t_box.addWidget(self.total_lbl)
        right_layout.addWidget(total_card)

        # Huge Easy Checkout Button
        self.checkout_btn = QPushButton("💳 COMPLETE SALE")
        self.checkout_btn.setFixedHeight(50)
        self.checkout_btn.setStyleSheet("""
            QPushButton {
                background-color: #10B981;
                color: #FFFFFF;
                font-size: 16px;
                font-weight: 800;
                border-radius: 10px;
                letter-spacing: 0.5px;
            }
            QPushButton:hover {
                background-color: #059669;
            }
        """)
        self.checkout_btn.clicked.connect(self.process_sale)
        right_layout.addWidget(self.checkout_btn)

        main_layout.addWidget(right_frame, 4)

    def load_inventory_items(self):
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit FROM inventory ORDER BY name ASC")
        self.all_items = [dict(r) for r in cur.fetchall()]
        conn.close()
        self.render_product_grid(self.all_items)

    def render_product_grid(self, items):
        # Clear existing grid
        while self.grid_layout.count():
            child = self.grid_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        columns = 3
        for idx, it in enumerate(items):
            row = idx // columns
            col = idx % columns
            tile = ProductTile(it)
            tile.clicked.connect(self.on_product_tile_click)
            self.grid_layout.addWidget(tile, row, col)

    def filter_by_category(self, category):
        self.current_category = category
        for btn in self.cat_buttons:
            if btn.text() == category:
                btn.setChecked(True)
                btn.setStyleSheet("background-color: #0066FF; color: #FFFFFF; font-weight: 700; border-radius: 16px; padding: 4px 14px; border: none;")
            else:
                btn.setChecked(False)
                btn.setStyleSheet("background-color: #F1F5F9; color: #475569; font-weight: 600; border-radius: 16px; padding: 4px 14px; border: 1px solid #E2E8F0;")
        self.apply_filters()

    def filter_products(self, text):
        self.apply_filters()

    def apply_filters(self):
        query = self.search_edit.text().strip().lower()
        filtered = self.all_items

        if self.current_category != "All":
            filtered = [it for it in filtered if it['category'].lower() == self.current_category.lower()]

        if query:
            filtered = [
                it for it in filtered
                if query in it['name'].lower() or query in it['item_code'].lower() or query in it['category'].lower()
            ]

        self.render_product_grid(filtered)

    def on_product_tile_click(self, item_data):
        if item_data['stock_quantity'] <= 0:
            QMessageBox.warning(self, "Out of Stock", f"'{item_data['name']}' is currently out of stock.")
            return

        existing = next((x for x in self.cart if x['id'] == item_data['id']), None)
        if existing:
            if existing['qty'] + 1 > item_data['stock_quantity']:
                QMessageBox.warning(self, "Stock Limit", f"Only {item_data['stock_quantity']} units available in store.")
                return
            existing['qty'] += 1
            existing['subtotal'] = existing['qty'] * existing['price']
        else:
            self.cart.append({
                'id': item_data['id'],
                'code': item_data['item_code'],
                'name': item_data['name'],
                'price': item_data['unit_price'],
                'qty': 1,
                'subtotal': item_data['unit_price'],
                'max_stock': item_data['stock_quantity']
            })

        self.update_cart_display()

    def set_payment_mode(self, mode):
        self.selected_payment = mode
        buttons = [("Cash", self.btn_cash), ("UPI", self.btn_upi), ("Card", self.btn_card)]
        for m, btn in buttons:
            if m == mode:
                btn.setStyleSheet("background-color: #0066FF; color: #FFFFFF; font-weight: 700; border-radius: 8px;")
            else:
                btn.setStyleSheet("background-color: #FFFFFF; color: #334155; border: 1px solid #CBD5E1; font-weight: 600; border-radius: 8px;")

    def update_cart_display(self):
        self.cart_table.setRowCount(len(self.cart))
        total = 0.0
        total_items = 0

        for r_idx, item in enumerate(self.cart):
            self.cart_table.setItem(r_idx, 0, QTableWidgetItem(item['name']))

            # Plus / Minus Quantity Buttons Widget
            qty_widget = QWidget()
            q_layout = QHBoxLayout(qty_widget)
            q_layout.setContentsMargins(0, 0, 0, 0)
            q_layout.setSpacing(4)

            btn_minus = QPushButton("−")
            btn_minus.setFixedSize(24, 24)
            btn_minus.setObjectName("BtnSecondary")
            btn_minus.clicked.connect(lambda _, idx=r_idx: self.decrement_qty(idx))
            q_layout.addWidget(btn_minus)

            qty_lbl = QLabel(str(item['qty']))
            qty_lbl.setAlignment(Qt.AlignCenter)
            qty_lbl.setStyleSheet("font-weight: 800; font-size: 13px;")
            q_layout.addWidget(qty_lbl)

            btn_plus = QPushButton("+")
            btn_plus.setFixedSize(24, 24)
            btn_plus.setObjectName("BtnSecondary")
            btn_plus.clicked.connect(lambda _, idx=r_idx: self.increment_qty(idx))
            q_layout.addWidget(btn_plus)

            self.cart_table.setCellWidget(r_idx, 1, qty_widget)
            self.cart_table.setItem(r_idx, 2, QTableWidgetItem(f"₹{item['subtotal']:.2f}"))

            # Trash button
            del_btn = QPushButton("✕")
            del_btn.setFixedSize(26, 26)
            del_btn.setStyleSheet("background: transparent; color: #EF4444; font-weight: 800; border: none;")
            del_btn.clicked.connect(lambda _, idx=r_idx: self.remove_cart_item(idx))
            self.cart_table.setCellWidget(r_idx, 3, del_btn)

            total += item['subtotal']
            total_items += item['qty']

        self.total_lbl.setText(f"₹{total:.2f}")
        self.cart_items_count_lbl.setText(f"{total_items} Items")

    def increment_qty(self, idx):
        if 0 <= idx < len(self.cart):
            it = self.cart[idx]
            if it['qty'] + 1 > it['max_stock']:
                QMessageBox.warning(self, "Stock Limit", f"Only {it['max_stock']} available in stock.")
                return
            it['qty'] += 1
            it['subtotal'] = it['qty'] * it['price']
            self.update_cart_display()

    def decrement_qty(self, idx):
        if 0 <= idx < len(self.cart):
            it = self.cart[idx]
            if it['qty'] > 1:
                it['qty'] -= 1
                it['subtotal'] = it['qty'] * it['price']
            else:
                del self.cart[idx]
            self.update_cart_display()

    def remove_cart_item(self, idx):
        if 0 <= idx < len(self.cart):
            del self.cart[idx]
            self.update_cart_display()

    def clear_cart(self):
        self.cart.clear()
        self.update_cart_display()

    def process_sale(self):
        if not self.cart:
            QMessageBox.warning(self, "Empty Cart", "Please tap items from the catalog to add them to the sale.")
            return

        total_amount = sum(it['subtotal'] for it in self.cart)
        pay_mode = self.selected_payment
        staff_name = self.current_user['full_name'] if self.current_user else "Store Staff"
        staff_id = self.current_user['id'] if self.current_user else None

        now_dt = time_server.get_now()
        timestamp = time_server.get_datetime_str()
        date_str = time_server.get_date_str()
        time_info = time_server.get_status_info()

        receipt_no = f"RCP-{now_dt.strftime('%Y%m%d%H%M%S')}"

        conn = get_connection()
        cur = conn.cursor()

        try:
            cur.execute("""
            INSERT INTO sales (receipt_no, sale_type, total_amount, payment_mode, staff_id, staff_name, timestamp, date_str, notes)
            VALUES (?, 'ITEM_SALE', ?, ?, ?, ?, ?, ?, ?)
            """, (receipt_no, total_amount, pay_mode, staff_id, staff_name, timestamp, date_str, f"Quick sale of {len(self.cart)} items"))

            sale_id = cur.lastrowid

            for it in self.cart:
                cur.execute("""
                INSERT INTO sale_items (sale_id, item_id, item_name, quantity, unit_price, subtotal)
                VALUES (?, ?, ?, ?, ?, ?)
                """, (sale_id, it['id'], it['name'], it['qty'], it['price'], it['subtotal']))

                cur.execute("""
                UPDATE inventory SET stock_quantity = stock_quantity - ?, updated_at = ?
                WHERE id = ?
                """, (it['qty'], timestamp, it['id']))

            conn.commit()
        except Exception as e:
            conn.rollback()
            conn.close()
            QMessageBox.critical(self, "Transaction Failed", f"Database error: {str(e)}")
            return

        conn.close()

        receipt_data = {
            'receipt_no': receipt_no,
            'timestamp': timestamp,
            'time_source': time_info['source'],
            'staff_name': staff_name,
            'payment_mode': pay_mode,
            'total_amount': total_amount,
            'items': list(self.cart)
        }

        # Show Receipt Dialog
        dlg = SaleReceiptDialog(receipt_data, parent=self)
        dlg.exec()

        self.clear_cart()
        self.load_inventory_items()
        self.sale_completed.emit()
