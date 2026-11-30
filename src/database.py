"""
Crosop Inventory - Database Management
SQLite database schema, initialization, and per-institute separate database management.
"""
import sqlite3
import os
import sys
import hashlib
import secrets
from datetime import datetime

if getattr(sys, 'frozen', False):
    # Persistent database next to the .exe file
    DB_DIR = os.path.dirname(sys.executable)
else:
    DB_DIR = os.path.dirname(os.path.abspath(__file__))

DB_FILE = os.path.join(DB_DIR, "crosop_inventory.db")
INSTITUTES_DB_DIR = os.path.join(DB_DIR, "institutes_db")

_initialized_institute_dbs = set()


def get_connection():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def get_institute_db_path(institution_id: int) -> str:
    """Resolve the separate SQLite database file path for a given institute."""
    os.makedirs(INSTITUTES_DB_DIR, exist_ok=True)
    inst_id = int(institution_id)
    filename = f"inst_{inst_id}.db"
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT db_filename FROM institutions WHERE id = ?", (inst_id,))
        row = cur.fetchone()
        conn.close()
        if row and row['db_filename']:
            filename = row['db_filename']
    except Exception:
        pass
    return os.path.join(INSTITUTES_DB_DIR, filename)


def _create_institute_schema(cur):
    """Create all operational store tables inside an institute's separate database."""
    cur.execute("""
    CREATE TABLE IF NOT EXISTS system_config (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        category TEXT NOT NULL,
        unit_price REAL NOT NULL,
        cost_price REAL DEFAULT 0.0,
        stock_quantity INTEGER NOT NULL DEFAULT 0,
        min_alert_stock INTEGER NOT NULL DEFAULT 5,
        unit TEXT DEFAULT 'Pcs',
        updated_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS college_staff (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_id_code TEXT UNIQUE NOT NULL,
        full_name TEXT NOT NULL,
        department TEXT NOT NULL,
        phone TEXT,
        designation TEXT,
        created_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        receipt_no TEXT UNIQUE NOT NULL,
        sale_type TEXT NOT NULL CHECK(sale_type IN ('ITEM_SALE', 'COPY_PAID', 'COPY_OFFICIAL', 'STAFF_COLLEGE_ISSUE')),
        total_amount REAL NOT NULL,
        total_item_value REAL DEFAULT 0.0,
        payment_mode TEXT NOT NULL CHECK(payment_mode IN ('Cash', 'UPI', 'Card', 'College_Account', 'Free_Official', 'Free_Staff_College')),
        staff_id INTEGER,
        staff_name TEXT NOT NULL,
        customer_staff_id TEXT,
        customer_staff_name TEXT,
        department TEXT,
        purpose TEXT,
        timestamp TEXT NOT NULL,
        date_str TEXT NOT NULL,
        notes TEXT,
        institution_id INTEGER DEFAULT 1,
        institution_name TEXT DEFAULT ''
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS sale_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_id INTEGER NOT NULL,
        item_id INTEGER,
        item_name TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        cost_price REAL DEFAULT 0.0,
        subtotal REAL NOT NULL,
        FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
        FOREIGN KEY (item_id) REFERENCES inventory(id) ON DELETE SET NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS copy_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sale_id INTEGER,
        copy_type TEXT NOT NULL CHECK(copy_type IN ('PAID', 'OFFICIAL')),
        num_copies INTEGER NOT NULL,
        cost_per_copy REAL NOT NULL,
        total_amount REAL NOT NULL,
        payment_mode TEXT NOT NULL,
        operator_staff_name TEXT NOT NULL,
        official_staff_name TEXT,
        department TEXT,
        reason TEXT,
        paper_size TEXT DEFAULT 'A4',
        timestamp TEXT NOT NULL,
        date_str TEXT NOT NULL,
        staff_id_code TEXT,
        institution_id INTEGER DEFAULT 1,
        institution_name TEXT DEFAULT '',
        FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE SET NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS item_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        item_name TEXT NOT NULL,
        category TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        urgency TEXT NOT NULL CHECK(urgency IN ('Normal', 'High', 'Urgent', 'Critical')),
        reason TEXT NOT NULL,
        requested_by_staff_name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Pending' CHECK(status IN ('Pending', 'Approved', 'Restocked', 'Rejected')),
        admin_remarks TEXT,
        requested_at TEXT NOT NULL,
        updated_at TEXT NOT NULL DEFAULT ''
    )
    """)


def init_institute_db(institution_id: int, inst_name: str = "", contact_person: str = "", phone: str = "",
                      cost_per_copy: str = "1.50", paper_cost_sheet: str = "0.50", paper_stock_sheets: str = "5000"):
    """Initialize a separate SQLite database for a specific institute."""
    inst_id = int(institution_id)
    db_path = get_institute_db_path(inst_id)
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    cur = conn.cursor()

    _create_institute_schema(cur)

    # Ensure updated_at has safe default or column on existing item_requests
    cur.execute("PRAGMA table_info(item_requests)")
    req_cols = [c['name'] for c in cur.fetchall()]
    if 'updated_at' not in req_cols:
        try:
            cur.execute("ALTER TABLE item_requests ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
        except Exception:
            pass

    defaults = {
        'college_name': inst_name or f'Institute #{inst_id}',
        'cost_per_copy': str(cost_per_copy or '1.50'),
        'paper_cost_sheet': str(paper_cost_sheet or '0.50'),
        'paper_stock_sheets': str(paper_stock_sheets or '5000'),
        'store_keeper_name': contact_person or 'Store Keeper',
        'store_keeper_phone': phone or '',
    }
    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO system_config (key, value) VALUES (?, ?)", (k, v))

    conn.commit()
    conn.close()
    _initialized_institute_dbs.add(db_path)
    return db_path


def get_institute_connection(institution_id: int):
    """Get a connection to the separate SQLite database for a specific institute."""
    inst_id = int(institution_id)
    db_path = get_institute_db_path(inst_id)
    if db_path not in _initialized_institute_dbs or not os.path.exists(db_path):
        init_institute_db(inst_id)
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def get_institute_config(institution_id: int, key: str, default=None):
    conn = get_institute_connection(institution_id)
    try:
        cur = conn.cursor()
        cur.execute("SELECT value FROM system_config WHERE key = ?", (key,))
        row = cur.fetchone()
        return row['value'] if row else default
    finally:
        conn.close()


def set_institute_config(institution_id: int, key: str, value):
    conn = get_institute_connection(institution_id)
    try:
        cur = conn.cursor()
        cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)", (key, str(value)))
        conn.commit()
    finally:
        conn.close()


def get_active_institutions(organization_id=None, include_inactive=False):
    conn = get_connection()
    try:
        cur = conn.cursor()
        query = """
        SELECT i.id, i.organization_id, i.code, i.name, i.db_filename, i.contact_person, i.phone, i.created_at, i.is_active,
               COALESCE(o.name, '') as organization_name, COALESCE(o.code, '') as organization_code
        FROM institutions i
        LEFT JOIN organizations o ON i.organization_id = o.id
        WHERE 1=1
        """
        params = []
        if not include_inactive:
            query += " AND i.is_active = 1"
        if organization_id is not None:
            query += " AND i.organization_id = ?"
            params.append(int(organization_id))
        query += " ORDER BY i.id ASC"
        cur.execute(query, tuple(params))
        return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()


def get_institution_by_id(institution_id: int):
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
        SELECT i.id, i.organization_id, i.code, i.name, i.db_filename, i.contact_person, i.phone, i.created_at, i.is_active,
               COALESCE(o.name, '') as organization_name, COALESCE(o.code, '') as organization_code
        FROM institutions i
        LEFT JOIN organizations o ON i.organization_id = o.id
        WHERE i.id = ?
        """, (int(institution_id),))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def hash_password(password: str) -> str:
    """Hash password using SHA-256 with salt."""
    salt = "crosopide_secure_salt_2026"
    return hashlib.sha256((salt + password).encode('utf-8')).hexdigest()


def _migrate_legacy_to_institute_dbs(cur):
    """One-time migration of existing monolithic master tables into per-institute separate DBs."""
    cur.execute("SELECT value FROM system_config WHERE key = 'multi_db_migrated'")
    mig_row = cur.fetchone()
    if mig_row and mig_row['value'] == '1':
        return

    # Fetch master configs for initial institute seeding
    cfg_map = {}
    cur.execute("SELECT key, value FROM system_config")
    for r in cur.fetchall():
        cfg_map[r['key']] = r['value']

    cur.execute("SELECT * FROM institutions ORDER BY id ASC")
    insts = [dict(r) for r in cur.fetchall()]
    if not insts:
        cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('multi_db_migrated', '1')")
        return

    first_inst_id = insts[0]['id']

    for inst in insts:
        inst_id = inst['id']
        db_fn = inst.get('db_filename') or f"inst_{inst_id}.db"
        cur.execute("UPDATE institutions SET db_filename = ? WHERE id = ?", (db_fn, inst_id))

        init_institute_db(
            inst_id,
            inst_name=inst['name'],
            contact_person=inst.get('contact_person') or (cfg_map.get('store_keeper_name', 'Store Keeper') if inst_id == first_inst_id else 'Store Keeper'),
            phone=inst.get('phone') if inst.get('phone') is not None else (cfg_map.get('store_keeper_phone', '') if inst_id == first_inst_id else ''),
            cost_per_copy=cfg_map.get('cost_per_copy', '1.50'),
            paper_cost_sheet=cfg_map.get('paper_cost_sheet', '0.50'),
            paper_stock_sheets=cfg_map.get('paper_stock_sheets', '5000') if inst_id == first_inst_id else '5000',
        )

    # Migrate inventory & college_staff & item_requests to first institute DB (if empty there)
    first_conn = get_institute_connection(first_inst_id)
    try:
        fcur = first_conn.cursor()
        fcur.execute("SELECT COUNT(*) as c FROM inventory")
        if fcur.fetchone()['c'] == 0:
            cur.execute("SELECT * FROM inventory ORDER BY id ASC")
            for it in cur.fetchall():
                fcur.execute("""
                INSERT OR IGNORE INTO inventory (id, item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (it['id'], it['item_code'], it['name'], it['category'], it['unit_price'], it['cost_price'],
                      it['stock_quantity'], it['min_alert_stock'], it['unit'], it['updated_at']))

        fcur.execute("SELECT COUNT(*) as c FROM college_staff")
        if fcur.fetchone()['c'] == 0:
            cur.execute("SELECT * FROM college_staff ORDER BY id ASC")
            for st in cur.fetchall():
                fcur.execute("""
                INSERT OR IGNORE INTO college_staff (id, staff_id_code, full_name, department, phone, designation, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (st['id'], st['staff_id_code'], st['full_name'], st['department'], st['phone'], st['designation'], st['created_at']))

        fcur.execute("SELECT COUNT(*) as c FROM item_requests")
        if fcur.fetchone()['c'] == 0:
            cur.execute("SELECT * FROM item_requests ORDER BY id ASC")
            for rq in cur.fetchall():
                fcur.execute("""
                INSERT OR IGNORE INTO item_requests (id, item_name, category, quantity, urgency, reason, requested_by_staff_name, status, admin_remarks, requested_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (rq['id'], rq['item_name'], rq['category'], rq['quantity'], rq['urgency'], rq['reason'],
                      rq['requested_by_staff_name'], rq['status'], rq['admin_remarks'], rq['requested_at'], rq['updated_at']))
        first_conn.commit()
    finally:
        first_conn.close()

    # Migrate sales, sale_items, copy_transactions split by institution_id
    inst_id_set = {i['id'] for i in insts}
    inst_name_map = {i['id']: i['name'] for i in insts}

    cur.execute("SELECT * FROM sales ORDER BY id ASC")
    all_sales = [dict(r) for r in cur.fetchall()]
    cur.execute("SELECT * FROM sale_items ORDER BY id ASC")
    all_sale_items = {}
    for si in cur.fetchall():
        all_sale_items.setdefault(si['sale_id'], []).append(dict(si))
    cur.execute("SELECT * FROM copy_transactions ORDER BY id ASC")
    all_copies = [dict(r) for r in cur.fetchall()]

    conns_by_inst = {}
    try:
        for s in all_sales:
            target_inst = s.get('institution_id') or first_inst_id
            if target_inst not in inst_id_set:
                target_inst = first_inst_id
            iconn = conns_by_inst.setdefault(target_inst, get_institute_connection(target_inst))
            icur = iconn.cursor()
            icur.execute("SELECT id FROM sales WHERE receipt_no = ?", (s['receipt_no'],))
            if icur.fetchone():
                continue
            icur.execute("""
            INSERT INTO sales (receipt_no, sale_type, total_amount, total_item_value, payment_mode,
                               staff_id, staff_name, customer_staff_id, customer_staff_name, department,
                               purpose, timestamp, date_str, notes, institution_id, institution_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (s['receipt_no'], s['sale_type'], s['total_amount'], s.get('total_item_value', 0.0), s['payment_mode'],
                  s.get('staff_id'), s['staff_name'], s.get('customer_staff_id'), s.get('customer_staff_name'),
                  s.get('department'), s.get('purpose'), s['timestamp'], s['date_str'], s.get('notes'),
                  target_inst, s.get('institution_name') or inst_name_map.get(target_inst, '')))
            new_sale_id = icur.lastrowid

            for si in all_sale_items.get(s['id'], []):
                # Verify item_id exists in target DB inventory (null out FK if from another institute)
                icur.execute("SELECT id FROM inventory WHERE id = ?", (si['item_id'],))
                inv_match = icur.fetchone()
                safe_item_id = inv_match['id'] if inv_match else None
                icur.execute("""
                INSERT INTO sale_items (sale_id, item_id, item_name, quantity, unit_price, cost_price, subtotal)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (new_sale_id, safe_item_id, si['item_name'], si['quantity'], si['unit_price'], si.get('cost_price', 0.0), si['subtotal']))

            for ct in [c for c in all_copies if c.get('sale_id') == s['id']]:
                icur.execute("""
                INSERT INTO copy_transactions (sale_id, copy_type, num_copies, cost_per_copy, total_amount, payment_mode,
                                               operator_staff_name, official_staff_name, department, reason, paper_size,
                                               timestamp, date_str, staff_id_code, institution_id, institution_name)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (new_sale_id, ct['copy_type'], ct['num_copies'], ct['cost_per_copy'], ct['total_amount'],
                      ct['payment_mode'], ct['operator_staff_name'], ct.get('official_staff_name'), ct.get('department'),
                      ct.get('reason'), ct.get('paper_size', 'A4'), ct['timestamp'], ct['date_str'],
                      ct.get('staff_id_code'), target_inst, ct.get('institution_name') or inst_name_map.get(target_inst, '')))

        # Unlinked copy_transactions
        for ct in [c for c in all_copies if not c.get('sale_id')]:
            target_inst = ct.get('institution_id') or first_inst_id
            if target_inst not in inst_id_set:
                target_inst = first_inst_id
            iconn = conns_by_inst.setdefault(target_inst, get_institute_connection(target_inst))
            icur = iconn.cursor()
            icur.execute("""
            INSERT INTO copy_transactions (sale_id, copy_type, num_copies, cost_per_copy, total_amount, payment_mode,
                                           operator_staff_name, official_staff_name, department, reason, paper_size,
                                           timestamp, date_str, staff_id_code, institution_id, institution_name)
            VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (ct['copy_type'], ct['num_copies'], ct['cost_per_copy'], ct['total_amount'],
                  ct['payment_mode'], ct['operator_staff_name'], ct.get('official_staff_name'), ct.get('department'),
                  ct.get('reason'), ct.get('paper_size', 'A4'), ct['timestamp'], ct['date_str'],
                  ct.get('staff_id_code'), target_inst, ct.get('institution_name') or inst_name_map.get(target_inst, '')))

        for iconn in conns_by_inst.values():
            iconn.commit()
    finally:
        for iconn in conns_by_inst.values():
            iconn.close()

    # Assign any existing unassigned staff accounts to the first institute
    cur.execute("UPDATE users SET organization_id = ?, institution_id = ? WHERE role = 'staff' AND institution_id IS NULL",
                (insts[0].get('organization_id') or 1, first_inst_id))

    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('multi_db_migrated', '1')")


def init_db():
    os.makedirs(INSTITUTES_DB_DIR, exist_ok=True)
    conn = get_connection()
    cur = conn.cursor()

    # System Configuration Table
    cur.execute("""
    CREATE TABLE IF NOT EXISTS system_config (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """)

    # Organizations Table (Top-level Umbrella Organizations created by Admin)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS organizations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        description TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        is_active INTEGER DEFAULT 1
    )
    """)

    # Institutions Table (Institutes under Organizations, each backed by its own separate DB)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS institutions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        organization_id INTEGER NOT NULL DEFAULT 1,
        code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        db_filename TEXT NOT NULL DEFAULT '',
        contact_person TEXT,
        phone TEXT,
        created_at TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE
    )
    """)

    # Migrate existing institutions table columns if upgraded from older schema
    cur.execute("PRAGMA table_info(institutions)")
    inst_cols = [c['name'] for c in cur.fetchall()]
    if 'organization_id' not in inst_cols:
        try:
            cur.execute("ALTER TABLE institutions ADD COLUMN organization_id INTEGER NOT NULL DEFAULT 1")
        except Exception:
            pass
    if 'db_filename' not in inst_cols:
        try:
            cur.execute("ALTER TABLE institutions ADD COLUMN db_filename TEXT NOT NULL DEFAULT ''")
        except Exception:
            pass

    # Users Table (Admin & Staff assigned to Organization + Institute)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin', 'staff', 'chairman')),
        organization_id INTEGER,
        institution_id INTEGER,
        phone TEXT,
        created_at TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE SET NULL,
        FOREIGN KEY (institution_id) REFERENCES institutions(id) ON DELETE SET NULL
    )
    """)

    # Migrate existing users table CHECK constraint to allow 'chairman' role
    cur.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'")
    u_schema_row = cur.fetchone()
    if u_schema_row and "'chairman'" not in (u_schema_row['sql'] or ""):
        cur.execute("PRAGMA foreign_keys = OFF")
        cur.execute("DROP TABLE IF EXISTS users_migrated")
        cur.execute("""
        CREATE TABLE users_migrated (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'staff', 'chairman')),
            organization_id INTEGER,
            institution_id INTEGER,
            phone TEXT,
            created_at TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE SET NULL,
            FOREIGN KEY (institution_id) REFERENCES institutions(id) ON DELETE SET NULL
        )
        """)
        cur.execute("PRAGMA table_info(users)")
        u_cols = {c['name'] for c in cur.fetchall()}
        org_expr = "organization_id" if "organization_id" in u_cols else "NULL"
        inst_expr = "institution_id" if "institution_id" in u_cols else "NULL"
        phone_expr = "COALESCE(phone, '')" if "phone" in u_cols else "''"
        created_expr = "COALESCE(created_at, datetime('now'))" if "created_at" in u_cols else "datetime('now')"
        active_expr = "COALESCE(is_active, 1)" if "is_active" in u_cols else "1"
        cur.execute(f"""
        INSERT INTO users_migrated (id, username, password_hash, full_name, role, organization_id, institution_id, phone, created_at, is_active)
        SELECT id, username, password_hash, full_name, role, {org_expr}, {inst_expr}, {phone_expr}, {created_expr}, {active_expr}
        FROM users
        """)
        cur.execute("DROP TABLE users")
        cur.execute("ALTER TABLE users_migrated RENAME TO users")
        cur.execute("PRAGMA foreign_keys = ON")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS auth_tokens (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        client_type TEXT DEFAULT 'chairman_web',
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    )
    """)

    cur.execute("PRAGMA table_info(users)")
    user_cols = [c['name'] for c in cur.fetchall()]
    if 'organization_id' not in user_cols:
        try:
            cur.execute("ALTER TABLE users ADD COLUMN organization_id INTEGER")
        except Exception:
            pass
    if 'institution_id' not in user_cols:
        try:
            cur.execute("ALTER TABLE users ADD COLUMN institution_id INTEGER")
        except Exception:
            pass

    # Organizations and Institutions start empty for clean delivery;
    # Admin creates Organizations & Institutes in the Dedicated Admin Panel (or First-Time Setup).

    # Ensure legacy operational tables also remain in master DB for desktop PySide compatibility
    _create_institute_schema(cur)

    # Check and migrate sales table schema if needed
    cur.execute("PRAGMA table_info(sales)")
    sales_cols = [c['name'] for c in cur.fetchall()]
    if 'customer_staff_id' not in sales_cols or 'total_item_value' not in sales_cols:
        cur.execute("""
        CREATE TABLE IF NOT EXISTS sales_migrated (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            receipt_no TEXT UNIQUE NOT NULL,
            sale_type TEXT NOT NULL CHECK(sale_type IN ('ITEM_SALE', 'COPY_PAID', 'COPY_OFFICIAL', 'STAFF_COLLEGE_ISSUE')),
            total_amount REAL NOT NULL,
            total_item_value REAL DEFAULT 0.0,
            payment_mode TEXT NOT NULL CHECK(payment_mode IN ('Cash', 'UPI', 'Card', 'College_Account', 'Free_Official', 'Free_Staff_College')),
            staff_id INTEGER,
            staff_name TEXT NOT NULL,
            customer_staff_id TEXT,
            customer_staff_name TEXT,
            department TEXT,
            purpose TEXT,
            timestamp TEXT NOT NULL,
            date_str TEXT NOT NULL,
            notes TEXT,
            institution_id INTEGER DEFAULT 1,
            institution_name TEXT DEFAULT ''
        )
        """)
        cur.execute("""
        INSERT INTO sales_migrated (id, receipt_no, sale_type, total_amount, total_item_value, payment_mode, staff_id, staff_name, timestamp, date_str, notes)
        SELECT id, receipt_no, sale_type, total_amount, total_amount, payment_mode, staff_id, staff_name, timestamp, date_str, notes
        FROM sales
        """)
        cur.execute("DROP TABLE sales")
        cur.execute("ALTER TABLE sales_migrated RENAME TO sales")

    cur.execute("PRAGMA table_info(sale_items)")
    si_cols = [c['name'] for c in cur.fetchall()]
    if 'cost_price' not in si_cols:
        try:
            cur.execute("ALTER TABLE sale_items ADD COLUMN cost_price REAL DEFAULT 0.0")
        except Exception:
            pass

    cur.execute("PRAGMA table_info(sales)")
    s_cols = [c['name'] for c in cur.fetchall()]
    if 'institution_id' not in s_cols:
        try:
            cur.execute("ALTER TABLE sales ADD COLUMN institution_id INTEGER DEFAULT 1")
            cur.execute("ALTER TABLE sales ADD COLUMN institution_name TEXT DEFAULT ''")
        except Exception:
            pass

    cur.execute("PRAGMA table_info(copy_transactions)")
    copy_cols = [c['name'] for c in cur.fetchall()]
    if 'staff_id_code' not in copy_cols:
        try:
            cur.execute("ALTER TABLE copy_transactions ADD COLUMN staff_id_code TEXT")
        except Exception:
            pass
    if 'institution_id' not in copy_cols:
        try:
            cur.execute("ALTER TABLE copy_transactions ADD COLUMN institution_id INTEGER DEFAULT 1")
            cur.execute("ALTER TABLE copy_transactions ADD COLUMN institution_name TEXT DEFAULT ''")
        except Exception:
            pass

    # Insert Default Configs if not present (clean delivery defaults)
    defaults = {
        'organization_name': '',
        'college_name': '',
        'cost_per_copy': '1.50',
        'paper_cost_sheet': '0.50',
        'store_keeper_name': '',
        'store_keeper_phone': '',
        'server_port': '5050',
        'paper_stock_sheets': '5000',
        'admin_must_change_password': '1',
        'is_configured': '0'
    }

    for k, v in defaults.items():
        cur.execute("INSERT OR IGNORE INTO system_config (key, value) VALUES (?, ?)", (k, v))

    # Insert Default Admin if not present
    default_admin_hash = hash_password("Admin*26")
    cur.execute("SELECT id FROM users WHERE username = 'admin'")
    if not cur.fetchone():
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("""
        INSERT INTO users (username, password_hash, full_name, role, phone, created_at, is_active)
        VALUES ('admin', ?, 'Administrator', 'admin', '', ?, 1)
        """, (default_admin_hash, now_str))

    # Ensure every institution has its separate DB initialized & legacy data migrated once
    _migrate_legacy_to_institute_dbs(cur)

    cur.execute("SELECT id, name, db_filename, contact_person, phone FROM institutions")
    for inst in cur.fetchall():
        db_fn = inst['db_filename'] or f"inst_{inst['id']}.db"
        if not inst['db_filename']:
            cur.execute("UPDATE institutions SET db_filename = ? WHERE id = ?", (db_fn, inst['id']))
        init_institute_db(
            inst['id'],
            inst_name=inst['name'],
            contact_person=inst['contact_person'] or '',
            phone=inst['phone'] or ''
        )

    conn.commit()
    conn.close()


# Helper queries
def get_config(key, default=None):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT value FROM system_config WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row['value'] if row else default


def set_config(key, value):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def get_user_with_institute(user_id: int = None, username: str = None):
    """Fetch user joined with their assigned organization & institute metadata."""
    conn = get_connection()
    try:
        cur = conn.cursor()
        where = "u.id = ?" if user_id is not None else "u.username = ?"
        val = int(user_id) if user_id is not None else username
        cur.execute(f"""
        SELECT u.*,
               COALESCE(i.organization_id, u.organization_id) as resolved_org_id,
               o.name as organization_name,
               o.code as organization_code,
               i.name as institution_name,
               i.code as institution_code,
               i.db_filename as institution_db_filename,
               i.is_active as institution_is_active
        FROM users u
        LEFT JOIN institutions i ON u.institution_id = i.id
        LEFT JOIN organizations o ON COALESCE(i.organization_id, u.organization_id) = o.id
        WHERE {where} AND u.is_active = 1
        """, (val,))
        row = cur.fetchone()
        if not row:
            return None
        d = dict(row)
        if d.get('resolved_org_id') is not None:
            d['organization_id'] = d['resolved_org_id']
        d.pop('resolved_org_id', None)
        d.pop('password_hash', None)
        return d
    finally:
        conn.close()


def authenticate_user(username, password):
    conn = get_connection()
    cur = conn.cursor()
    p_hash = hash_password(password)
    cur.execute("SELECT id FROM users WHERE username = ? AND password_hash = ? AND is_active = 1", (username, p_hash))
    row = cur.fetchone()
    conn.close()
    if not row:
        return None
    return get_user_with_institute(user_id=row['id'])


def create_auth_token(user_id: int, client_type: str = "chairman_web") -> str:
    token = secrets.token_urlsafe(32)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    try:
        conn.execute(
            "INSERT INTO auth_tokens (token, user_id, client_type, created_at) VALUES (?, ?, ?, ?)",
            (token, int(user_id), client_type, now_str),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def get_user_by_token(token: str):
    if not token:
        return None
    conn = get_connection()
    try:
        row = conn.execute(
            """
            SELECT u.id FROM auth_tokens t
            JOIN users u ON t.user_id = u.id
            WHERE t.token = ? AND u.is_active = 1
            """,
            (token,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return None
    return get_user_with_institute(user_id=row['id'])


def revoke_auth_token(token: str):
    if not token:
        return
    conn = get_connection()
    try:
        conn.execute("DELETE FROM auth_tokens WHERE token = ?", (token,))
        conn.commit()
    finally:
        conn.close()


def reset_to_delivery_ready():
    """Wipes all sales, audits, requests, inventory, institutions, organizations, separate institute DBs, and test users."""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM sale_items")
    cur.execute("DELETE FROM sales")
    cur.execute("DELETE FROM copy_transactions")
    cur.execute("DELETE FROM item_requests")
    cur.execute("DELETE FROM inventory")
    cur.execute("DELETE FROM college_staff")
    cur.execute("DELETE FROM auth_tokens")
    cur.execute("DELETE FROM users WHERE username != 'admin'")
    cur.execute("DELETE FROM institutions")
    cur.execute("DELETE FROM organizations")
    cur.execute("DELETE FROM sqlite_sequence")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('is_configured', '0')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('admin_must_change_password', '1')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('multi_db_migrated', '1')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('paper_stock_sheets', '5000')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('cost_per_copy', '1.50')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('paper_cost_sheet', '0.50')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('organization_name', '')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('college_name', '')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('store_keeper_name', '')")
    cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('store_keeper_phone', '')")
    cur.execute("UPDATE users SET password_hash = ?, full_name = 'Administrator', organization_id = NULL, institution_id = NULL WHERE username = 'admin'", (hash_password("Admin*26"),))
    conn.commit()
    conn.close()

    # Delete all separate institute SQLite DB files
    _initialized_institute_dbs.clear()
    if os.path.exists(INSTITUTES_DB_DIR):
        for fn in os.listdir(INSTITUTES_DB_DIR):
            fp = os.path.join(INSTITUTES_DB_DIR, fn)
            if os.path.isfile(fp):
                try:
                    os.remove(fp)
                except Exception:
                    pass


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at:", DB_FILE)
