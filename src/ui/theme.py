"""
Crosop Inventory - Enterprise SaaS Design System (Crosopide Technologies Brand)
Inspired by modern POS (Square, Shopify) and enterprise SaaS (Stripe, Linear).
Palette: Crosopide Electric Blue (#0066FF), Carbon Black (#0B132B), Slate White (#F8FAFC).
"""

SAAS_THEME = """
/* Global Reset & Typography - Never set background on universal QWidget */
QMainWindow, QDialog {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: -apple-system, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif;
    font-size: 13px;
    font-weight: 500;
}

QLabel {
    background: transparent;
    color: #0F172A;
}

/* ================= LEFT SIDEBAR ================= */
#SidebarFrame {
    background-color: #0B132B;
    border-right: 1px solid #1E293B;
    min-width: 250px;
    max-width: 250px;
}

#SidebarFrame QLabel {
    background: transparent;
    border: none;
}

#SidebarLogoBox {
    background: transparent;
    border: none;
    padding-bottom: 12px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    margin-bottom: 8px;
}

#SidebarLogoText {
    color: #FFFFFF;
    font-size: 16px;
    font-weight: 800;
    letter-spacing: 0.5px;
    background: transparent;
}

#SidebarSubtitle {
    color: #38BDF8;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    background: transparent;
}

#SidebarByline {
    color: #64748B;
    font-size: 10px;
    font-weight: 600;
    background: transparent;
}

#SidebarNavBtn {
    background-color: transparent;
    color: #94A3B8;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}

#SidebarNavBtn:hover {
    background-color: rgba(255, 255, 255, 0.08);
    color: #FFFFFF;
}

#SidebarNavBtn[active="true"] {
    background-color: #0066FF;
    color: #FFFFFF;
    font-weight: 700;
}

/* ================= SIDEBAR USER PROFILE FOOTER ================= */
#SidebarFooter {
    background-color: rgba(255, 255, 255, 0.05);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 10px;
    padding: 8px 10px;
}

#SidebarFooter QLabel {
    background: transparent;
    border: none;
}

#SidebarUserName {
    color: #FFFFFF;
    font-weight: 700;
    font-size: 12px;
    background: transparent;
}

#SidebarUserRole {
    color: #38BDF8;
    font-size: 10px;
    font-weight: 600;
    background: transparent;
}

#SidebarLogoutBtn {
    background-color: rgba(239, 68, 68, 0.15);
    border: 1px solid rgba(239, 68, 68, 0.3);
    color: #F87171;
    border-radius: 6px;
    padding: 4px;
    font-size: 13px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
}

#SidebarLogoutBtn:hover {
    background-color: #EF4444;
    color: #FFFFFF;
    border-color: #EF4444;
}

/* ================= TOP HEADER BAR ================= */
#TopHeaderBar {
    background-color: #FFFFFF;
    border-bottom: 1px solid #E2E8F0;
    padding: 12px 24px;
    min-height: 52px;
}

#TopHeaderTitle {
    font-size: 18px;
    font-weight: 800;
    color: #0F172A;
    background: transparent;
}

#TopHeaderSubtitle {
    font-size: 12px;
    color: #64748B;
    font-weight: 500;
    background: transparent;
}

#StatusPillSuccess {
    background-color: #ECFDF5;
    border: 1px solid #A7F3D0;
    color: #065F46;
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}

#StatusPillPrimary {
    background-color: #EFF6FF;
    border: 1px solid #BFDBFE;
    color: #1D4ED8;
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}

/* ================= SAAS CARDS ================= */
QFrame#SaasCard {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}

QFrame#MetricCard {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 16px;
}

#MetricCardTitle {
    color: #64748B;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    background: transparent;
}

#MetricCardValue {
    font-size: 24px;
    font-weight: 800;
    color: #0F172A;
    margin: 4px 0px;
    background: transparent;
}

#MetricCardSub {
    color: #64748B;
    font-size: 11px;
    font-weight: 500;
    background: transparent;
}

/* ================= MODERN PRODUCT TILES (EASY POS) ================= */
QFrame#ProductCard {
    background-color: #FFFFFF;
    border: 1.5px solid #E2E8F0;
    border-radius: 10px;
}

QFrame#ProductCard:hover {
    border: 1.5px solid #0066FF;
    background-color: #F8FAFC;
}

#ProductCardName {
    font-size: 13px;
    font-weight: 700;
    color: #0F172A;
    background: transparent;
}

#ProductCardPrice {
    font-size: 16px;
    font-weight: 800;
    color: #0066FF;
    background: transparent;
}

#ProductCardStock {
    font-size: 11px;
    font-weight: 600;
    color: #10B981;
    background: transparent;
}

/* ================= BUTTONS ================= */
QPushButton {
    background-color: #0066FF;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    min-height: 22px;
}

QPushButton:hover {
    background-color: #0052CC;
}

QPushButton:pressed {
    background-color: #0040A8;
}

QPushButton#BtnSecondary {
    background-color: #FFFFFF;
    color: #334155;
    border: 1px solid #CBD5E1;
}

QPushButton#BtnSecondary:hover {
    background-color: #F8FAFC;
    border-color: #94A3B8;
    color: #0F172A;
}

QPushButton#BtnSuccess {
    background-color: #10B981;
    color: #FFFFFF;
    font-weight: 700;
}

QPushButton#BtnSuccess:hover {
    background-color: #059669;
}

QPushButton#BtnDanger {
    background-color: #EF4444;
    color: #FFFFFF;
}

QPushButton#BtnDanger:hover {
    background-color: #DC2626;
}

QPushButton#BtnWarning {
    background-color: #F59E0B;
    color: #FFFFFF;
}

QPushButton#BtnWarning:hover {
    background-color: #D97706;
}

/* ================= INPUTS & CONTROLS ================= */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit {
    background-color: #FFFFFF;
    border: 1.5px solid #CBD5E1;
    border-radius: 8px;
    padding: 8px 12px;
    color: #0F172A;
    font-size: 13px;
    min-height: 20px;
    selection-background-color: #0066FF;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QDateEdit:focus, QTextEdit:focus {
    border: 1.5px solid #0066FF;
    background-color: #FFFFFF;
}

QComboBox::drop-down {
    border: none;
    width: 26px;
}

/* ================= DATA TABLES ================= */
QTableWidget {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    gridline-color: #F1F5F9;
    selection-background-color: #EFF6FF;
    selection-color: #0F172A;
    font-size: 13px;
    alternate-background-color: #F8FAFC;
}

QHeaderView::section {
    background-color: #F8FAFC;
    color: #475569;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    padding: 10px 12px;
    border: none;
    border-bottom: 2px solid #E2E8F0;
}

QTableWidget::item {
    padding: 8px 10px;
    border-bottom: 1px solid #F1F5F9;
}

QScrollBar:vertical {
    border: none;
    background: #F8FAFC;
    width: 8px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #CBD5E1;
    min-height: 24px;
    border-radius: 4px;
}
"""

APP_STYLESHEET = SAAS_THEME
