"""
Crosop Inventory - Intelligent Store AI Assistant Engine
Provides autonomous real-time intelligence, inventory forecasting,
anti-paper loss fraud detection, and instant executive analytics
across individual institute databases or consolidated across all institutes.
"""
from .database import (
    get_active_institutions,
    get_config,
    get_institute_config,
    get_institute_connection,
    get_institution_by_id,
)
from .time_sync import time_server


def query_store_ai(user_prompt: str, institution_id=None) -> dict:
    """
    Analyzes live store data from the target institute's separate database
    (or consolidated across all active institutes if institution_id is None).
    """
    prompt_lower = (user_prompt or "").strip().lower()
    today = time_server.get_date_str()

    if institution_id is not None:
        inst = get_institution_by_id(int(institution_id))
        target_insts = [inst] if inst else []
        scope_name = inst['name'] if inst else f"Institute #{institution_id}"
        keeper_name = get_institute_config(int(institution_id), "store_keeper_name", "Store Keeper")
        paper_stock = int(get_institute_config(int(institution_id), "paper_stock_sheets", "5000") or 5000)
    else:
        target_insts = get_active_institutions()
        scope_name = get_config("organization_name", "All Institutions (Consolidated)")
        keeper_name = get_config("store_keeper_name", "Store Keeper")
        paper_stock = 0
        for inst in target_insts:
            paper_stock += int(get_institute_config(inst['id'], "paper_stock_sheets", "5000") or 5000)

    today_sales_count = 0
    today_revenue = 0.0
    pay_modes = {}
    recent_transactions = []
    copy_summary = {"paid_copies": 0, "paid_revenue": 0.0, "official_copies": 0, "total_copies": 0}
    official_audits = []
    out_of_stock_items = []
    low_stock_items = []
    total_skus = 0
    pending_reqs = []

    for inst in target_insts:
        iid = inst['id']
        iname = inst['name']
        conn = get_institute_connection(iid)
        try:
            cur = conn.cursor()

            # 1. Sales & Revenue
            cur.execute("SELECT COUNT(*) as count, COALESCE(SUM(total_amount), 0) as rev FROM sales WHERE date_str = ?", (today,))
            sales_row = cur.fetchone()
            today_sales_count += sales_row['count']
            today_revenue += float(sales_row['rev'] or 0)

            # Payment mode breakdown
            cur.execute("SELECT payment_mode, COUNT(*) as cnt, COALESCE(SUM(total_amount), 0) as amt FROM sales WHERE date_str = ? GROUP BY payment_mode", (today,))
            for r in cur.fetchall():
                pm = pay_modes.setdefault(r['payment_mode'], {'count': 0, 'amount': 0.0})
                pm['count'] += r['cnt']
                pm['amount'] += float(r['amt'] or 0)

            # Recent sales items
            cur.execute("""
            SELECT s.receipt_no, s.sale_type, s.total_amount, s.payment_mode, s.staff_name, s.notes,
                   COALESCE((SELECT GROUP_CONCAT(si.item_name || ' (x' || si.quantity || ')', ', ') FROM sale_items si WHERE si.sale_id = s.id), s.notes) as details
            FROM sales s WHERE date_str = ? ORDER BY s.id DESC LIMIT 10
            """, (today,))
            for r in cur.fetchall():
                d = dict(r)
                d['institution_name'] = iname
                recent_transactions.append(d)

            # 2. Photocopy / Anti-Paper Loss Audit
            cur.execute("""
            SELECT 
                COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN num_copies ELSE 0 END), 0) as paid_copies,
                COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN total_amount ELSE 0 END), 0) as paid_revenue,
                COALESCE(SUM(CASE WHEN copy_type = 'OFFICIAL' THEN num_copies ELSE 0 END), 0) as official_copies,
                COALESCE(SUM(num_copies), 0) as total_copies
            FROM copy_transactions WHERE date_str = ?
            """, (today,))
            cs = dict(cur.fetchone())
            copy_summary['paid_copies'] += cs['paid_copies']
            copy_summary['paid_revenue'] += float(cs['paid_revenue'] or 0)
            copy_summary['official_copies'] += cs['official_copies']
            copy_summary['total_copies'] += cs['total_copies']

            # Official Free copy audit logs
            cur.execute("""
            SELECT official_staff_name, department, num_copies, reason, operator_staff_name, timestamp
            FROM copy_transactions WHERE date_str = ? AND copy_type = 'OFFICIAL'
            ORDER BY num_copies DESC
            """, (today,))
            for r in cur.fetchall():
                d = dict(r)
                d['institution_name'] = iname
                official_audits.append(d)

            # 3. Inventory Stock Health
            cur.execute("SELECT item_code, name, category, stock_quantity, min_alert_stock, unit_price FROM inventory WHERE stock_quantity <= 0")
            for r in cur.fetchall():
                d = dict(r)
                d['institution_name'] = iname
                out_of_stock_items.append(d)

            cur.execute("SELECT item_code, name, category, stock_quantity, min_alert_stock, unit_price FROM inventory WHERE stock_quantity > 0 AND stock_quantity <= min_alert_stock")
            for r in cur.fetchall():
                d = dict(r)
                d['institution_name'] = iname
                low_stock_items.append(d)

            cur.execute("SELECT COUNT(*) as total FROM inventory")
            total_skus += cur.fetchone()['total']

            # 4. Pending Requests
            cur.execute("SELECT item_name, quantity, urgency, requested_by_staff_name FROM item_requests WHERE status = 'Pending'")
            for r in cur.fetchall():
                d = dict(r)
                d['institution_name'] = iname
                pending_reqs.append(d)
        finally:
            conn.close()

    official_audits.sort(key=lambda x: x['num_copies'], reverse=True)

    # Smart Intent Detection & Response Synthesis
    if any(k in prompt_lower for k in ["paper", "copy", "photocopy", "copies", "loss", "free", "audit", "staff free"]):
        reply = f"### 📄 Anti-Paper Loss & Photocopy Audit Intelligence\n\n"
        reply += f"**Scope**: {scope_name} | **Audit Date**: {today}\n\n"
        reply += f"- **Current Paper Stock Reserve**: **{paper_stock:,} sheets** remaining\n"
        reply += f"- **Total Sheets Consumed Today**: **{copy_summary['total_copies']} sheets**\n"
        reply += f"  - **Personal Paid Copies**: {copy_summary['paid_copies']} sheets (Revenue: ₹{copy_summary['paid_revenue']:.2f})\n"
        reply += f"  - **Official College Free Copies**: **{copy_summary['official_copies']} sheets** (Institutional audits)\n\n"

        if official_audits:
            reply += "#### 🏛️ Faculty & Staff Free Copy Audit Logs:\n"
            reply += "| Staff Member | Department | Sheets | Reason Cited | Timestamp |\n"
            reply += "| :--- | :--- | :--- | :--- | :--- |\n"
            for a in official_audits:
                reply += f"| **{a['official_staff_name']}** | {a['department'] or 'General'} | **{a['num_copies']}** | {a['reason']} | {a['timestamp'].split(' ')[1] if ' ' in a['timestamp'] else a['timestamp']} |\n"
            reply += "\n"

            high_volume = [a for a in official_audits if a['num_copies'] >= 25]
            if high_volume:
                reply += f"> ⚠️ **Anti-Loss Audit Warning**: {len(high_volume)} audit(s) exceeded 25 sheets in a single request. Ensure exam papers and circular requisitions have departmental Dean endorsement.\n"
            else:
                reply += "> 🛡️ **Audit Status**: All staff paper allocations are within normal institutional quota thresholds.\n"
        else:
            reply += "> *No free institutional copies have been requested today. Paper loss risk is currently 0% (Optimal).*\n"

    elif any(k in prompt_lower for k in ["stock", "inventory", "low", "out of stock", "reorder", "order", "alert"]):
        reply = f"### 📦 Store Inventory & Replenishment Intelligence\n\n"
        reply += f"**Scope**: {scope_name} | **Total Active Catalog SKUs**: {total_skus}\n\n"

        if out_of_stock_items:
            reply += "#### 🚨 Critical: Completely Out of Stock (Counter Blocked):\n"
            for it in out_of_stock_items:
                inst_tag = f" [{it['institution_name']}]" if institution_id is None else ""
                reply += f"- **{it['name']}** (`{it['item_code']}`){inst_tag} — Current: **0 Pcs** | Min Alert: {it['min_alert_stock']} | Recommended Reorder: **{it['min_alert_stock'] * 3} Pcs**\n"
            reply += "\n"

        if low_stock_items:
            reply += "#### ⚡ Warning: Low Stock Items (Reorder Recommended):\n"
            for it in low_stock_items:
                inst_tag = f" [{it['institution_name']}]" if institution_id is None else ""
                reply += f"- **{it['name']}** (`{it['item_code']}`){inst_tag} — Remaining: **{it['stock_quantity']}** | Alert Threshold: {it['min_alert_stock']}\n"
            reply += "\n"

        if not out_of_stock_items and not low_stock_items:
            reply += "✅ **All inventory items are currently well-stocked above minimum thresholds.** No emergency restocking required.\n\n"

        if pending_reqs:
            reply += f"**Pending Faculty Procurement Requests ({len(pending_reqs)})**:\n"
            for r in pending_reqs:
                reply += f"- {r['item_name']} (Qty: {r['quantity']}, Priority: {r['urgency']}) by {r['requested_by_staff_name']}\n"

    elif any(k in prompt_lower for k in ["revenue", "sales", "payment", "upi", "cash", "money", "earnings", "card"]):
        reply = f"### 💰 Financial Performance & Payment Analytics\n\n"
        reply += f"**Date**: {today} | **Store**: {scope_name}\n\n"
        reply += f"- **Total Sales Revenue Today**: **₹{today_revenue:,.2f}**\n"
        reply += f"- **Completed Transactions**: **{today_sales_count}**\n\n"
        reply += "#### 💳 Payment Mode Breakdown:\n"
        if pay_modes:
            for mode, val in pay_modes.items():
                pct = (val['amount'] / today_revenue * 100) if today_revenue > 0 else 0
                reply += f"- **{mode}**: ₹{val['amount']:.2f} ({val['count']} sales, {pct:.1f}%)\n"
        else:
            reply += "*No sales processed today yet.*\n"

    else:
        reply = f"### 🤖 Crosop AI Executive Briefing\n\n"
        reply += f"**Scope**: {scope_name}\n"
        reply += f"**Live Google Synchronized Date**: {today} | **Store Keeper**: {keeper_name}\n\n"

        reply += "#### 📊 Today's Key Performance Indicators:\n"
        reply += f"- **Gross Revenue**: **₹{today_revenue:,.2f}** across **{today_sales_count} transactions**\n"
        reply += f"- **Paper sheets consumed**: **{copy_summary['total_copies']} sheets** (Paid: {copy_summary['paid_copies']}, Free Staff: {copy_summary['official_copies']})\n"
        reply += f"- **Paper Stock Reserve**: **{paper_stock:,} sheets** remaining\n\n"

        reply += "#### 🔍 Operational Health & Stock Status:\n"
        if out_of_stock_items:
            reply += f"- ⚠️ **{len(out_of_stock_items)} Product(s) Out of Stock**: {', '.join([it['name'] for it in out_of_stock_items])}\n"
        if low_stock_items:
            reply += f"- ⚡ **{len(low_stock_items)} Product(s) Running Low**: {', '.join([it['name'] for it in low_stock_items])}\n"
        if not out_of_stock_items and not low_stock_items:
            reply += "- ✅ **Catalog Health**: 100% of products are in healthy stock.\n"

        if official_audits:
            reply += f"- 🛡️ **Anti-Paper Loss**: {len(official_audits)} faculty free copy audit(s) recorded with documented reasons.\n"
        else:
            reply += "- 🛡️ **Anti-Paper Loss**: Zero free paper losses recorded today.\n"

        reply += "\n💡 *Tip: Ask me specifically about 'who printed paper', 'which items need restock', or 'payment breakdown'.*"

    return {
        "success": True,
        "reply": reply,
        "response": reply,
        "metrics": {
            "today_revenue": round(today_revenue, 2),
            "today_transactions": today_sales_count,
            "total_paper_sheets_today": copy_summary['total_copies'],
            "paper_stock_sheets": paper_stock,
            "out_of_stock_count": len(out_of_stock_items),
            "low_stock_count": len(low_stock_items)
        }
    }
