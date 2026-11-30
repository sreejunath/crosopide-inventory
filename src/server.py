"""
Crosop Inventory - Enterprise Server & API Engine
Powers:
1. Desktop / Store Counter SaaS Web Application (http://localhost:5050/)
2. Chairman / Authority Surveillance Mobile App 'crosop-detective' (http://<lan-ip>:5050/detective)
3. Full REST APIs for Auth, Dedicated Admin Panel (Orgs, Institutes, Staff Assignment),
   Per-Institute Isolated Databases, POS, Inventory, Paper Loss Audit & Financial Profit Reports.
"""
import os
import sys
import io
import base64
import secrets
import socket
import threading
from datetime import datetime, timedelta
from flask import Flask, jsonify, request, send_from_directory, send_file, g
from flask_cors import CORS
import qrcode
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

from .database import (
    get_connection,
    get_config,
    set_config,
    hash_password,
    authenticate_user,
    create_auth_token,
    get_user_by_token,
    revoke_auth_token,
    get_user_with_institute,
    get_active_institutions,
    get_institution_by_id,
    get_institute_connection,
    get_institute_config,
    set_institute_config,
    init_institute_db,
)
from .time_sync import time_server
from .ai_assistant import query_store_ai
from .backup_manager import backup_manager, browse_computer_folder

if getattr(sys, 'frozen', False):
    base_dir = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    STATIC_DIR = os.path.join(base_dir, "src", "static")
    if not os.path.exists(STATIC_DIR):
        STATIC_DIR = os.path.join(base_dir, "static")
else:
    STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

STORE_DIR = os.path.join(STATIC_DIR, "store")
MOBILE_DIR = os.path.join(STATIC_DIR, "mobile")
ASSETS_DIR = os.path.join(STATIC_DIR, "assets")

app = Flask(__name__, static_folder=STATIC_DIR)
CORS(app)


@app.errorhandler(404)
def handle_404(e):
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "error": f"API endpoint not found: {request.path}"}), 404
    if os.path.exists(os.path.join(STORE_DIR, "index.html")):
        return send_from_directory(STORE_DIR, "index.html")
    return send_from_directory(MOBILE_DIR, "index.html")


@app.errorhandler(500)
def handle_500(e):
    if request.path.startswith("/api/"):
        return jsonify({"success": False, "error": "Internal server error: " + str(e)}), 500
    return "Internal server error", 500


@app.errorhandler(Exception)
def handle_global_exception(e):
    code = getattr(e, "code", 500)
    return jsonify({"success": False, "error": str(e)}), code


def get_lan_ip():
    """Detects primary local network IP address."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return '127.0.0.1'


def get_qr_code_base64(url: str) -> str:
    """Generates a QR code image as base64 string."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0066FF", back_color="white")
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    return base64.b64encode(buffered.getvalue()).decode("utf-8")


# ================= MULTI-INSTITUTE CONTEXT RESOLUTION =================

def _parse_optional_int(val):
    if val is None:
        return None
    s = str(val).strip().lower()
    if s in ["", "all", "0", "undefined", "null", "none"]:
        return None
    try:
        return int(s)
    except Exception:
        return None


def _extract_request_token() -> str:
    token = (request.headers.get("X-Auth-Token") or "").strip()
    if not token:
        auth_hdr = (request.headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            token = auth_hdr[7:].strip()
    if not token:
        token = (request.args.get("auth_token") or "").strip()
    return token


_PUBLIC_API_PATHS = {
    "/api/auth/login",
    "/api/auth/chairman-login",
    "/api/auth/chairman-logout",
    "/api/auth/chairman-verify",
    "/api/auth/change-password",
    "/api/auth/recover",
    "/api/app/version",
    "/api/app-version",
}


@app.before_request
def enforce_api_auth():
    if request.method == "OPTIONS":
        return None
    path = request.path or ""
    if not path.startswith("/api/") or path in _PUBLIC_API_PATHS:
        return None

    token = _extract_request_token()
    user = get_user_by_token(token) if token else None
    if not user:
        return jsonify({
            "success": False,
            "error": "Secured authentication required. Please sign in again."
        }), 401
    g.auth_user = user
    return None


def resolve_request_context(allow_all=True):
    """
    Resolves which institute separate database(s) a request should operate on.
    - If authenticated user is 'staff', strictly locks to their assigned institution_id.
    - If 'admin' or 'chairman', respects institution_id ('all' or specific id).
    Returns: (insts_list, is_all, user_dict, error_tuple_or_None)
    """
    user = getattr(g, "auth_user", None)
    if user is None:
        uid_header = request.headers.get("X-User-Id") or request.args.get("auth_user_id")
        uid = _parse_optional_int(uid_header)
        if uid is not None:
            user = get_user_with_institute(user_id=uid)

    json_body = request.get_json(silent=True) if request.method in ("POST", "PUT", "PATCH") else None
    raw_inst = (
        request.args.get("institution_id")
        or (json_body.get("institution_id") if isinstance(json_body, dict) else None)
        or request.headers.get("X-Institution-Id")
    )
    raw_org = (
        request.args.get("organization_id")
        or (json_body.get("organization_id") if isinstance(json_body, dict) else None)
    )
    req_inst_id = _parse_optional_int(raw_inst)
    req_org_id = _parse_optional_int(raw_org)

    # Enforce strict institute DB isolation for Staff accounts
    if user and user.get("role") == "staff":
        assigned_id = user.get("institution_id")
        if not assigned_id:
            return [], False, user, (jsonify({
                "success": False,
                "error": "Your staff account is not assigned to any institute. Please ask the Administrator to assign an institute."
            }), 403)
        inst = get_institution_by_id(assigned_id)
        if not inst or not inst.get("is_active"):
            return [], False, user, (jsonify({
                "success": False,
                "error": "Your assigned institute is inactive or unavailable."
            }), 403)
        return [inst], False, user, None

    # Admin or Chairman surveillance app
    if req_inst_id is not None:
        inst = get_institution_by_id(req_inst_id)
        if not inst:
            return [], False, user, (jsonify({"success": False, "error": f"Institute #{req_inst_id} not found"}), 404)
        return [inst], False, user, None

    if not allow_all:
        # For write operations without explicit institute, require selecting one (unless only 1 exists)
        active = get_active_institutions(organization_id=req_org_id)
        if len(active) == 1:
            return [active[0]], False, user, None
        return [], False, user, (jsonify({
            "success": False,
            "error": "Please select a specific institute from the top switcher before performing this operation."
        }), 400)

    insts = get_active_institutions(organization_id=req_org_id)
    return insts, True, user, None


def require_admin_user():
    """Returns (user, error_response) verifying administrator privileges."""
    u = getattr(g, "auth_user", None)
    if u is None:
        uid = _parse_optional_int(request.headers.get("X-User-Id"))
        if uid is not None:
            u = get_user_with_institute(user_id=uid)
    if not u or u.get("role") != "admin":
        return None, (jsonify({"success": False, "error": "Administrator privileges required"}), 403)
    return u, None


# ================= STATIC WEB APP ROUTES =================

@app.route("/")
def index_root():
    """Serves the full Enterprise College Store Management web application."""
    if os.path.exists(os.path.join(STORE_DIR, "index.html")):
        return send_from_directory(STORE_DIR, "index.html")
    return send_from_directory(MOBILE_DIR, "index.html")


@app.route("/store/<path:path>")
def store_static(path):
    return send_from_directory(STORE_DIR, path)


@app.route("/detective")
@app.route("/mobile")
def mobile_root():
    """Serves the mobile surveillance app 'crosop-detective' for Chairman and authorities."""
    return send_from_directory(MOBILE_DIR, "index.html")


@app.route("/mobile/<path:path>")
def mobile_static_assets(path):
    return send_from_directory(MOBILE_DIR, path)


@app.route("/assets/<path:path>")
def assets_static(path):
    return send_from_directory(ASSETS_DIR, path)


@app.route("/manifest.json")
def manifest():
    return send_from_directory(MOBILE_DIR, "manifest.json")


@app.route("/download/crosop-detective.apk")
def download_apk():
    apk_candidates = [
        os.path.join(STATIC_DIR, "mobile", "crosop-detective.apk"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "crosop_detective_mobile", "build", "app", "outputs", "flutter-apk", "app-debug.apk"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "crosop-detective.apk")
    ]
    for p in apk_candidates:
        if os.path.exists(p):
            return send_file(p, download_name="crosop-detective.apk", as_attachment=True, mimetype="application/vnd.android.package-archive")
    return "APK build in progress. Please refresh in a moment.", 404


def _read_mobile_pubspec_version():
    """Reads version & build_code from crosop_detective_mobile/pubspec.yaml if available."""
    default_ver, default_code = "2.6.0", 260
    try:
        pub_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "crosop_detective_mobile", "pubspec.yaml")
        if os.path.exists(pub_path):
            with open(pub_path, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if s.startswith("version:"):
                        val = s.split(":", 1)[1].strip()
                        if "+" in val:
                            v, c = val.split("+", 1)
                            return v.strip(), int(c.strip())
                        return val, default_code
    except Exception:
        pass
    return default_ver, default_code


@app.route("/api/app/version", methods=["GET"])
@app.route("/api/app-version", methods=["GET"])
def api_app_version():
    import hashlib
    latest_ver, build_code = _read_mobile_pubspec_version()
    apk_candidates = [
        os.path.join(STATIC_DIR, "mobile", "crosop-detective.apk"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "crosop_detective_mobile", "build", "app", "outputs", "flutter-apk", "app-debug.apk"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "crosop-detective.apk")
    ]
    size_mb = 0.0
    size_bytes = 0
    mod_time = datetime.now().strftime("%d-%b-%Y %I:%M %p")
    apk_sha256 = ""
    for p in apk_candidates:
        if os.path.exists(p):
            size_bytes = os.path.getsize(p)
            size_mb = round(size_bytes / (1024 * 1024), 1)
            mod_time = datetime.fromtimestamp(os.path.getmtime(p)).strftime("%d-%b-%Y %I:%M %p")
            try:
                h = hashlib.sha256()
                with open(p, "rb") as af:
                    for chunk in iter(lambda: af.read(65536), b""):
                        h.update(chunk)
                apk_sha256 = h.hexdigest()[:16]
            except Exception:
                apk_sha256 = str(int(os.path.getmtime(p)))
            break

    inst_code_arg = _parse_optional_int(request.args.get("installed_build_code"))
    update_available = (inst_code_arg is not None and build_code > inst_code_arg)

    return jsonify({
        "app_name": "Crosop Detective",
        "current_version": latest_ver,
        "latest_version": latest_ver,
        "build_code": build_code,
        "apk_sha256": apk_sha256,
        "apk_size_bytes": size_bytes,
        "apk_size_mb": size_mb,
        "update_available": update_available,
        "is_up_to_date": not update_available,
        "last_updated": mod_time,
        "download_url": "/download/crosop-detective.apk",
        "release_notes": "Crosopide Technologies startup animation, auto in-app update & install, per-institute keeper contact, and multi-DB support."
    })


# ================= AUTHENTICATION APIS =================

@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    data = request.json or {}
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()

    if not username or not password:
        return jsonify({"success": False, "error": "Username and password required"}), 400

    user = authenticate_user(username, password)
    if not user:
        return jsonify({"success": False, "error": "Invalid username or password"}), 401

    if user['role'] == 'chairman':
        return jsonify({
            "success": False,
            "error": "Chairman accounts must sign in via Crosop Detective (/detective or Mobile App)."
        }), 403

    if user['role'] == 'staff' and not user.get('institution_id'):
        return jsonify({
            "success": False,
            "error": "Your staff account is not assigned to any institute yet. Please contact the Administrator."
        }), 403

    must_change = False
    if user['role'] == 'admin' and (password == 'Admin*26' or get_config("admin_must_change_password") == "1"):
        must_change = True

    token = create_auth_token(user['id'], client_type="store_web")
    return jsonify({
        "success": True,
        "token": token,
        "user": user,
        "must_change_password": must_change,
        "is_configured": get_config("is_configured", "0") == "1"
    })


@app.route("/api/auth/chairman-login", methods=["POST"])
def api_auth_chairman_login():
    data = request.json or {}
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()
    client_type = (data.get("client_type") or "chairman_web").strip()

    if not username or not password:
        return jsonify({"success": False, "error": "Username and password required"}), 400

    user = authenticate_user(username, password)
    if not user:
        return jsonify({"success": False, "error": "Invalid username or password"}), 401

    if user.get("role") not in ("chairman", "admin"):
        return jsonify({
            "success": False,
            "error": "Access Denied: Chairman or Administrator account required for Crosop Detective."
        }), 403

    token = create_auth_token(user["id"], client_type=client_type)
    return jsonify({
        "success": True,
        "token": token,
        "user": user
    })


@app.route("/api/auth/chairman-verify", methods=["GET"])
def api_auth_chairman_verify():
    token = _extract_request_token()
    user = get_user_by_token(token) if token else None
    if not user or user.get("role") not in ("chairman", "admin"):
        return jsonify({"success": False, "authenticated": False, "error": "Session expired or invalid"}), 401
    return jsonify({"success": True, "authenticated": True, "user": user})


@app.route("/api/auth/chairman-logout", methods=["POST"])
def api_auth_chairman_logout():
    token = _extract_request_token()
    if token:
        revoke_auth_token(token)
    return jsonify({"success": True})


@app.route("/api/auth/chairman-change-password", methods=["POST"])
def api_auth_chairman_change_password():
    user = getattr(g, "auth_user", None)
    if not user or user.get("role") not in ("chairman", "admin"):
        return jsonify({"success": False, "error": "Chairman or Administrator sign-in required"}), 401

    data = request.json or {}
    current_password = (data.get("current_password") or "").strip()
    new_password = (data.get("new_password") or "").strip()

    if not current_password or not new_password:
        return jsonify({"success": False, "error": "Current password and new password are required"}), 400
    if len(new_password) < 4:
        return jsonify({"success": False, "error": "New password must be at least 4 characters"}), 400
    if new_password == "Admin*26" or new_password.lower() == "admin":
        return jsonify({"success": False, "error": "Please choose a secure password other than the default."}), 400

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT password_hash FROM users WHERE id = ?", (user['id'],))
        row = cur.fetchone()
        if not row or row['password_hash'] != hash_password(current_password):
            return jsonify({"success": False, "error": "Current password is incorrect"}), 400

        cur.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_password), user['id']))
        if user.get("username") == "admin":
            cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('admin_must_change_password', '0')")
        conn.commit()
    finally:
        conn.close()

    return jsonify({"success": True, "message": "Password changed successfully"})


@app.route("/api/auth/change-password", methods=["POST"])
def api_auth_change_password():
    data = request.json or {}
    username = data.get("username", "").strip()
    new_password = data.get("new_password", "").strip()

    if not username or not new_password or len(new_password) < 4:
        return jsonify({"success": False, "error": "Password must be at least 4 characters"}), 400
    if new_password == "Admin*26" or new_password.lower() == "admin":
        return jsonify({"success": False, "error": "Please choose a secure password other than the default."}), 400

    new_hash = hash_password(new_password)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE users SET password_hash = ? WHERE username = ?", (new_hash, username))
        if username == "admin":
            cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('admin_must_change_password', '0')")
        conn.commit()
    finally:
        conn.close()

    return jsonify({"success": True, "message": "Password updated successfully"})


_HOST_RECOVERY_CODE = f"{secrets.randbelow(900000) + 100000}"


def get_host_recovery_code(rotate: bool = False) -> str:
    """Return the active 6-digit Host Recovery Key for local account recovery."""
    global _HOST_RECOVERY_CODE
    if rotate or not _HOST_RECOVERY_CODE:
        _HOST_RECOVERY_CODE = f"{secrets.randbelow(900000) + 100000}"
    return _HOST_RECOVERY_CODE


@app.route("/api/auth/recover", methods=["POST"])
def api_auth_recover():
    data = request.json or {}
    action = (data.get("action") or "lookup").strip().lower()
    recovery_code = (data.get("recovery_code") or "").strip()

    if not recovery_code or not secrets.compare_digest(recovery_code, get_host_recovery_code()):
        return jsonify({
            "success": False,
            "error": "Invalid Host Recovery Key. Open the Crosop Inventory Server Hub window or tray icon on the host PC to view the current 6-digit Recovery Key."
        }), 403

    conn = get_connection()
    try:
        cur = conn.cursor()
        if action == "lookup":
            cur.execute("""
            SELECT u.id, u.username, u.full_name, u.role, u.is_active,
                   COALESCE(i.code, '') as institution_code,
                   COALESCE(i.name, '') as institution_name
            FROM users u
            LEFT JOIN institutions i ON u.institution_id = i.id
            ORDER BY u.id ASC
            """)
            accounts = [dict(r) for r in cur.fetchall()]
            return jsonify({"success": True, "accounts": accounts})

        if action == "reset":
            username = (data.get("username") or "").strip()
            new_password = (data.get("new_password") or "").strip()
            if not username:
                return jsonify({"success": False, "error": "Please select or enter a username"}), 400
            if len(new_password) < 4:
                return jsonify({"success": False, "error": "New password must be at least 4 characters"}), 400
            if new_password == "Admin*26" or new_password.lower() == "admin":
                return jsonify({"success": False, "error": "Please choose a secure password other than the default."}), 400

            cur.execute("SELECT id, username FROM users WHERE username = ?", (username,))
            row = cur.fetchone()
            if not row:
                return jsonify({"success": False, "error": f"Account '{username}' not found"}), 404

            cur.execute("UPDATE users SET password_hash = ?, is_active = 1 WHERE id = ?", (hash_password(new_password), row['id']))
            if username == "admin":
                cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('admin_must_change_password', '0')")
            conn.commit()
            get_host_recovery_code(rotate=True)
            return jsonify({
                "success": True,
                "username": username,
                "message": f"Password reset successfully for '{username}'. Please sign in now."
            })

        return jsonify({"success": False, "error": "Invalid recovery action"}), 400
    finally:
        conn.close()


# ================= STATUS & TIME APIS =================

def _get_institute_keeper(inst: dict) -> tuple:
    """
    Resolve the assigned Store Keeper name and phone for an individual institute.
    Priority:
      1. Assigned active staff member's name & phone (if staff has a phone)
      2. Explicitly configured store_keeper_phone in institute DB (non-placeholder)
      3. Institute's contact_person & phone from institutions table
    """
    iid = inst['id']
    cfg_name = get_institute_config(iid, "store_keeper_name", "") or ""
    cfg_phone = get_institute_config(iid, "store_keeper_phone", "") or ""
    if cfg_phone.strip() == "+91 9876543210" and (inst.get("phone") or "").strip() != "+91 9876543210":
        cfg_phone = ""

    staff_name = ""
    staff_phone = ""
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
        SELECT full_name, phone FROM users
        WHERE institution_id = ? AND role = 'staff' AND is_active = 1
        ORDER BY id ASC
        """, (iid,))
        rows = cur.fetchall()
        for r in rows:
            if not staff_name and (r['full_name'] or "").strip():
                staff_name = r['full_name'].strip()
            if not staff_phone and (r['phone'] or "").strip():
                staff_phone = r['phone'].strip()
                if (r['full_name'] or "").strip():
                    staff_name = r['full_name'].strip()
                break
    finally:
        conn.close()

    final_name = staff_name or cfg_name or inst.get('contact_person') or "Store Keeper"
    final_phone = staff_phone or cfg_phone or (inst.get('phone') or "").strip()
    return final_name, final_phone


@app.route("/api/status", methods=["GET"])
def api_status():
    insts, is_all, user, err = resolve_request_context(allow_all=True)
    if err:
        return err

    out_of_stock = 0
    low_stock = 0
    pending_requests = 0
    paper_stock_total = 0

    for inst in insts:
        iconn = get_institute_connection(inst['id'])
        try:
            icur = iconn.cursor()
            icur.execute("SELECT COUNT(*) as count FROM inventory WHERE stock_quantity <= 0")
            out_of_stock += icur.fetchone()['count']
            icur.execute("SELECT COUNT(*) as count FROM inventory WHERE stock_quantity > 0 AND stock_quantity <= min_alert_stock")
            low_stock += icur.fetchone()['count']
            icur.execute("SELECT COUNT(*) as count FROM item_requests WHERE status = 'Pending'")
            pending_requests += icur.fetchone()['count']
            icur.execute("SELECT value FROM system_config WHERE key = 'paper_stock_sheets'")
            prow = icur.fetchone()
            paper_stock_total += int(prow['value']) if prow else 5000
        finally:
            iconn.close()

    if not is_all and len(insts) == 1:
        inst = insts[0]
        iid = inst['id']
        college_name = get_institute_config(iid, "college_name", inst['name'])
        org_name = inst.get('organization_name') or get_config("organization_name", "CHMM Group of Institutions")
        keeper_name, keeper_phone = _get_institute_keeper(inst)
        cost_per_copy = float(get_institute_config(iid, "cost_per_copy", "1.50"))
    else:
        org_name = get_config("organization_name", "CHMM Group of Institutions")
        college_name = f"{org_name} (All {len(insts)} Institutes)"
        keeper_name = None
        keeper_phone = None
        cost_per_copy = float(get_config("cost_per_copy", "1.50"))

    time_info = time_server.get_status_info()
    lan_ip = get_lan_ip()
    port = int(get_config("server_port", "5050"))
    url = f"http://{lan_ip}:{port}"

    return jsonify({
        "status": "online",
        "app_name": "crosop-detective",
        "organization_name": org_name,
        "college_name": college_name,
        "institution_id": insts[0]['id'] if (not is_all and len(insts) == 1) else None,
        "institution_code": insts[0]['code'] if (not is_all and len(insts) == 1) else None,
        "store_keeper_name": keeper_name,
        "store_keeper_phone": keeper_phone,
        "paper_stock_sheets": paper_stock_total,
        "cost_per_copy": cost_per_copy,
        "is_configured": get_config("is_configured", "0") == "1",
        "admin_must_change_password": get_config("admin_must_change_password", "1") == "1",
        "time_info": time_info,
        "out_of_stock_count": out_of_stock,
        "low_stock_count": low_stock,
        "pending_requests_count": pending_requests,
        "server_url": url,
        "detective_url": f"{url}/detective"
    })


# ================= FIRST TIME SETUP & ONBOARDING API =================

@app.route("/api/setup/first-time", methods=["POST"])
def api_setup_first_time():
    data = request.json or {}
    org_name = (data.get("organization_name") or "").strip()
    college_code = (data.get("college_code") or "").strip().upper() or "INST-01"
    college_name = data.get("college_name", "").strip()
    store_keeper_name = data.get("store_keeper_name", "").strip()
    store_keeper_phone = data.get("store_keeper_phone", "").strip()
    paper_stock = data.get("paper_stock_sheets", 5000)
    copy_cost = data.get("cost_per_copy", 1.50)
    admin_password = (data.get("admin_password") or data.get("new_password") or "").strip()

    staff_fullname = data.get("staff_fullname", "").strip()
    staff_username = data.get("staff_username", "").strip()
    staff_password = data.get("staff_password", "").strip()
    staff_phone = data.get("staff_phone", "").strip()

    conn = get_connection()
    first_inst_id = 1
    first_org_id = 1
    try:
        cur = conn.cursor()

        configs = [
            ("is_configured", "1"),
            ("paper_stock_sheets", str(paper_stock)),
            ("cost_per_copy", str(copy_cost))
        ]
        if org_name:
            configs.append(("organization_name", org_name))
        if college_name:
            configs.append(("college_name", college_name))
        if store_keeper_name:
            configs.append(("store_keeper_name", store_keeper_name))
        if store_keeper_phone:
            configs.append(("store_keeper_phone", store_keeper_phone))

        if admin_password and admin_password not in ("admin", "Admin*26"):
            p_hash = hash_password(admin_password)
            cur.execute("UPDATE users SET password_hash = ? WHERE username = 'admin'", (p_hash,))
            configs.append(("admin_must_change_password", "0"))

        for k, v in configs:
            cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES (?, ?)", (k, v))

        now_str = time_server.get_current_time_str()
        cur.execute("SELECT id FROM organizations ORDER BY id ASC LIMIT 1")
        org_row = cur.fetchone()
        if org_row:
            first_org_id = org_row['id']
            if org_name:
                cur.execute("UPDATE organizations SET name = ? WHERE id = ?", (org_name, first_org_id))
        else:
            cur.execute("""
            INSERT INTO organizations (code, name, description, created_at, is_active)
            VALUES ('ORG-01', ?, 'Primary Umbrella Organization', ?, 1)
            """, (org_name or "Primary Organization", now_str))
            first_org_id = cur.lastrowid

        cur.execute("SELECT id FROM institutions ORDER BY id ASC LIMIT 1")
        inst_row = cur.fetchone()
        if inst_row:
            first_inst_id = inst_row['id']
            if college_name:
                cur.execute("""
                UPDATE institutions SET organization_id = ?, code = ?, name = ?, contact_person = ?, phone = ? WHERE id = ?
                """, (first_org_id, college_code, college_name, store_keeper_name, store_keeper_phone, first_inst_id))
        else:
            cur.execute("""
            INSERT INTO institutions (organization_id, code, name, db_filename, contact_person, phone, created_at, is_active)
            VALUES (?, ?, ?, '', ?, ?, ?, 1)
            """, (first_org_id, college_code, college_name or "Main Store Institute", store_keeper_name, store_keeper_phone, now_str))
            first_inst_id = cur.lastrowid
            cur.execute("UPDATE institutions SET db_filename = ? WHERE id = ?", (f"inst_{first_inst_id}.db", first_inst_id))

        # Register first staff account assigned to first institute
        if staff_username and staff_password:
            s_hash = hash_password(staff_password)
            now_str = time_server.get_current_time_str()
            cur.execute("SELECT id FROM users WHERE username = ?", (staff_username,))
            existing = cur.fetchone()
            if existing:
                cur.execute("""
                UPDATE users SET password_hash = ?, full_name = ?, phone = ?, organization_id = ?, institution_id = ?, is_active = 1
                WHERE id = ?
                """, (s_hash, staff_fullname or staff_username, staff_phone or store_keeper_phone, first_org_id, first_inst_id, existing['id']))
            else:
                cur.execute("""
                INSERT INTO users (username, password_hash, full_name, role, organization_id, institution_id, phone, created_at, is_active)
                VALUES (?, ?, ?, 'staff', ?, ?, ?, ?, 1)
                """, (staff_username, s_hash, staff_fullname or staff_username, first_org_id, first_inst_id, staff_phone or store_keeper_phone, now_str))

        conn.commit()
    finally:
        conn.close()

    # Sync settings into first institute's separate database
    init_institute_db(
        first_inst_id,
        inst_name=college_name,
        contact_person=store_keeper_name,
        phone=store_keeper_phone,
        cost_per_copy=str(copy_cost),
        paper_stock_sheets=str(paper_stock),
    )
    if college_name:
        set_institute_config(first_inst_id, "college_name", college_name)
    set_institute_config(first_inst_id, "paper_stock_sheets", str(paper_stock))
    set_institute_config(first_inst_id, "cost_per_copy", str(copy_cost))
    if store_keeper_name:
        set_institute_config(first_inst_id, "store_keeper_name", store_keeper_name)
    if store_keeper_phone:
        set_institute_config(first_inst_id, "store_keeper_phone", store_keeper_phone)

    return jsonify({"success": True, "message": "Organization, Institute DB, and Staff credentials saved successfully!"})


# ================= STAFF NAMES & AUTOCOMPLETE API =================

@app.route("/api/staff-names", methods=["GET"])
@app.route("/api/staff/names", methods=["GET"])
def api_staff_names():
    insts, is_all, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    conn = get_connection()
    try:
        cur = conn.cursor()
        if not is_all and len(insts) == 1:
            cur.execute("SELECT id, username, full_name, phone FROM users WHERE is_active = 1 AND (institution_id = ? OR role = 'admin')", (insts[0]['id'],))
        else:
            cur.execute("SELECT id, username, full_name, phone FROM users WHERE is_active = 1")
        users = [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()

    registered_staff = []
    beneficiaries = []
    for inst in insts:
        iconn = get_institute_connection(inst['id'])
        try:
            icur = iconn.cursor()
            icur.execute("SELECT staff_id_code, full_name, department, phone, designation FROM college_staff ORDER BY full_name ASC")
            registered_staff.extend([dict(r) for r in icur.fetchall()])

            icur.execute("""
            SELECT DISTINCT customer_staff_id as staff_id, customer_staff_name as full_name, department
            FROM sales
            WHERE customer_staff_name IS NOT NULL AND customer_staff_name != ''
            UNION
            SELECT DISTINCT staff_id_code as staff_id, official_staff_name as full_name, department
            FROM copy_transactions
            WHERE official_staff_name IS NOT NULL AND official_staff_name != ''
            """)
            beneficiaries.extend([dict(r) for r in icur.fetchall()])
        finally:
            iconn.close()

    return jsonify({"staff": users, "registered_staff": registered_staff, "beneficiaries": beneficiaries})


# ================= CROSOP STORE AI ASSISTANT APIS =================

@app.route("/api/ai/query", methods=["POST"])
def api_ai_query():
    insts, is_all, _, err = resolve_request_context(allow_all=True)
    if err:
        return err
    data = request.json or {}
    prompt = data.get("prompt", "")
    target_id = None if is_all else (insts[0]['id'] if insts else None)
    return jsonify(query_store_ai(prompt, institution_id=target_id))


@app.route("/api/ai/insights", methods=["GET"])
def api_ai_insights():
    insts, is_all, _, err = resolve_request_context(allow_all=True)
    if err:
        return err
    target_id = None if is_all else (insts[0]['id'] if insts else None)
    return jsonify(query_store_ai("briefing", institution_id=target_id))


@app.route("/api/qr", methods=["GET"])
def api_qr():
    lan_ip = get_lan_ip()
    port = int(get_config("server_port", "5050"))
    url = f"http://{lan_ip}:{port}/detective"
    b64 = get_qr_code_base64(url)
    return jsonify({"url": url, "qr_base64": b64})


# ================= DASHBOARD & MULTI-DB AGGREGATION =================

def _compute_institute_dashboard_metrics(inst: dict, today: str) -> dict:
    iid = inst['id']
    iname = inst['name']
    icode = inst['code']
    iconn = get_institute_connection(iid)
    try:
        cur = iconn.cursor()

        cur.execute("SELECT COALESCE(SUM(total_amount), 0) as total, COUNT(*) as cnt FROM sales WHERE date_str = ?", (today,))
        s_row = cur.fetchone()
        sales_total = float(s_row['total'] or 0)
        trans_count = int(s_row['cnt'] or 0)

        cur.execute("""
        SELECT COUNT(*) as count, COALESCE(SUM(total_item_value), 0) as total_val
        FROM sales WHERE date_str = ? AND sale_type = 'STAFF_COLLEGE_ISSUE'
        """, (today,))
        stf_row = cur.fetchone()
        staff_issues_count = int(stf_row['count'] or 0)
        staff_issues_value = float(stf_row['total_val'] or 0)

        cur.execute("""
        SELECT COALESCE(SUM(num_copies), 0) as copies, COALESCE(SUM(total_amount), 0) as revenue
        FROM copy_transactions WHERE date_str = ? AND copy_type = 'PAID'
        """, (today,))
        paid_row = cur.fetchone()
        paid_copies = int(paid_row['copies'] or 0)
        paid_copy_rev = float(paid_row['revenue'] or 0)

        cur.execute("""
        SELECT COALESCE(SUM(num_copies), 0) as copies
        FROM copy_transactions WHERE date_str = ? AND copy_type = 'OFFICIAL'
        """, (today,))
        official_copies = int(cur.fetchone()['copies'] or 0)

        cur.execute("SELECT value FROM system_config WHERE key = 'paper_cost_sheet'")
        pcs_row = cur.fetchone()
        paper_cost_sheet = float(pcs_row['value']) if pcs_row else 0.50

        cur.execute("""
        SELECT COALESCE(SUM(si.quantity * COALESCE(si.cost_price, 0)), 0) as cost
        FROM sale_items si
        JOIN sales s ON si.sale_id = s.id
        WHERE s.date_str = ? AND s.sale_type = 'ITEM_SALE'
        """, (today,))
        cogs_today = float(cur.fetchone()['cost'] or 0)

        cur.execute("SELECT COALESCE(SUM(total_amount), 0) as item_rev FROM sales WHERE date_str = ? AND sale_type = 'ITEM_SALE'", (today,))
        item_rev_today = float(cur.fetchone()['item_rev'] or 0)

        store_profit = max(0.0, item_rev_today - cogs_today)
        copy_paper_cost = paid_copies * paper_cost_sheet
        copy_profit = max(0.0, paid_copy_rev - copy_paper_cost)
        profit_today = round(store_profit + copy_profit, 2)
        cost_today = round(cogs_today + copy_paper_cost, 2)
        margin_pct = round((profit_today / sales_total * 100) if sales_total > 0 else 0.0, 1)

        cur.execute("SELECT COUNT(*) as count FROM inventory WHERE stock_quantity <= 0")
        out_of_stock = int(cur.fetchone()['count'])
        cur.execute("SELECT COUNT(*) as count FROM inventory WHERE stock_quantity > 0 AND stock_quantity <= min_alert_stock")
        low_stock = int(cur.fetchone()['count'])
        cur.execute("SELECT COUNT(*) as count FROM inventory")
        total_products = int(cur.fetchone()['count'])

        cur.execute("SELECT COUNT(*) as count FROM item_requests WHERE status = 'Pending'")
        pending_req = int(cur.fetchone()['count'])

        cur.execute("SELECT value FROM system_config WHERE key = 'paper_stock_sheets'")
        ps_row = cur.fetchone()
        paper_stock = int(ps_row['value']) if ps_row else 5000

        cur.execute("""
        SELECT s.id, s.receipt_no, s.sale_type, s.total_amount, s.total_item_value, s.payment_mode,
               s.timestamp, s.date_str, s.staff_name, s.notes,
               s.customer_staff_id, s.customer_staff_name, s.department, s.purpose,
               COALESCE(
                   (SELECT GROUP_CONCAT(si.item_name || ' (x' || si.quantity || ')', ', ') FROM sale_items si WHERE si.sale_id = s.id),
                   s.notes,
                   'Store Transaction'
               ) as items,
               ct.official_staff_name,
               ct.department as copy_department,
               ct.reason,
               ct.num_copies
        FROM sales s
        LEFT JOIN copy_transactions ct ON ct.sale_id = s.id
        ORDER BY s.id DESC LIMIT 40
        """)
        recent = []
        for r in cur.fetchall():
            d = dict(r)
            d['institution_id'] = iid
            d['institution_name'] = iname
            d['institution_code'] = icode
            recent.append(d)

        return {
            "institution_id": iid,
            "code": icode,
            "name": iname,
            "organization_id": inst.get('organization_id'),
            "organization_name": inst.get('organization_name', ''),
            "revenue": round(sales_total, 2),
            "cost": cost_today,
            "profit": profit_today,
            "margin_pct": margin_pct,
            "transactions": trans_count,
            "staff_issues_count": staff_issues_count,
            "staff_issues_value": round(staff_issues_value, 2),
            "copies_paid_count": paid_copies,
            "copies_paid_revenue": round(paid_copy_rev, 2),
            "copies_official_count": official_copies,
            "paper_stock_sheets": paper_stock,
            "out_of_stock_count": out_of_stock,
            "low_stock_count": low_stock,
            "total_products": total_products,
            "pending_requests_count": pending_req,
            "recent_sales": recent,
        }
    finally:
        iconn.close()


@app.route("/api/dashboard", methods=["GET"])
def api_dashboard():
    insts, is_all, user, err = resolve_request_context(allow_all=True)
    if err:
        return err

    today = time_server.get_date_str()
    all_active = get_active_institutions()

    per_inst = [_compute_institute_dashboard_metrics(inst, today) for inst in insts]

    sales_total = sum(m['revenue'] for m in per_inst)
    total_cost_today = sum(m['cost'] for m in per_inst)
    total_profit_today = sum(m['profit'] for m in per_inst)
    trans_count = sum(m['transactions'] for m in per_inst)
    staff_issues_count = sum(m['staff_issues_count'] for m in per_inst)
    staff_issues_value = sum(m['staff_issues_value'] for m in per_inst)
    copies_paid_count = sum(m['copies_paid_count'] for m in per_inst)
    copies_paid_rev = sum(m['copies_paid_revenue'] for m in per_inst)
    copies_official_count = sum(m['copies_official_count'] for m in per_inst)
    paper_stock = sum(m['paper_stock_sheets'] for m in per_inst)
    out_of_stock = sum(m['out_of_stock_count'] for m in per_inst)
    low_stock = sum(m['low_stock_count'] for m in per_inst)
    total_products = sum(m['total_products'] for m in per_inst)
    pending_req = sum(m['pending_requests_count'] for m in per_inst)

    merged_recent = []
    for m in per_inst:
        merged_recent.extend(m['recent_sales'])
    merged_recent.sort(key=lambda x: x.get('timestamp') or '', reverse=True)
    merged_recent = merged_recent[:60]

    breakdown = []
    for m in per_inst:
        inst_obj = next((x for x in insts if x['id'] == m['institution_id']), None)
        k_name, k_phone = _get_institute_keeper(inst_obj) if inst_obj else ("Store Keeper", "")
        breakdown.append({
            "institution_id": m['institution_id'],
            "code": m['code'],
            "name": m['name'],
            "organization_id": m['organization_id'],
            "organization_name": m['organization_name'],
            "revenue": m['revenue'],
            "cost": m['cost'],
            "profit": m['profit'],
            "margin_pct": m['margin_pct'],
            "transactions": m['transactions'],
            "staff_issues_value": m['staff_issues_value'],
            "paper_stock_sheets": m['paper_stock_sheets'],
            "out_of_stock_count": m['out_of_stock_count'],
            "low_stock_count": m['low_stock_count'],
            "store_keeper_name": k_name,
            "store_keeper_phone": k_phone,
        })

    if not is_all and len(insts) == 1:
        keeper_name, keeper_phone = _get_institute_keeper(insts[0])
        org_name = insts[0].get('organization_name') or get_config("organization_name", "CHMM Group of Institutions")
    else:
        keeper_phone = None
        keeper_name = None
        org_name = get_config("organization_name", "CHMM Group of Institutions")

    return jsonify({
        "date": today,
        "today_revenue": round(sales_total, 2),
        "today_cost": round(total_cost_today, 2),
        "today_profit": round(total_profit_today, 2),
        "today_transactions": trans_count,
        "today_staff_issues_count": staff_issues_count,
        "today_staff_issues_value": round(staff_issues_value, 2),
        "copies_paid_count": copies_paid_count,
        "copies_paid_revenue": round(copies_paid_rev, 2),
        "copies_official_count": copies_official_count,
        "total_paper_sheets_today": copies_paid_count + copies_official_count,
        "paper_stock_sheets": paper_stock,
        "out_of_stock_count": out_of_stock,
        "low_stock_count": low_stock,
        "total_products": total_products,
        "pending_requests_count": pending_req,
        "recent_sales": merged_recent,
        "institute_breakdown": breakdown,
        "organization_name": org_name,
        "institutions": all_active,
        "active_institution_id": None if is_all else insts[0]['id'],
        "store_keeper_phone": keeper_phone,
        "store_keeper_name": keeper_name,
    })


# ================= POS & SALES APIS =================

def normalize_payment_mode(mode: str) -> str:
    m = (mode or "").strip().lower()
    if "staff" in m or "college_free" in m or "free_staff" in m:
        return "Free_Staff_College"
    elif "upi" in m or "qr" in m:
        return "UPI"
    elif "college" in m or "account" in m:
        return "College_Account"
    elif "free" in m or "official" in m:
        return "Free_Official"
    return "Cash"


@app.route("/api/pos/checkout", methods=["POST"])
def api_pos_checkout():
    insts, _, user, err = resolve_request_context(allow_all=False)
    if err:
        return err
    inst = insts[0]
    inst_id = inst['id']
    inst_name = inst['name']

    data = request.json or {}
    items = data.get("items", [])
    sale_type = data.get("sale_type", "ITEM_SALE")
    payment_mode = data.get("payment_mode", "Cash")
    notes = data.get("notes", "")
    staff_name = data.get("staff_name") or (user['full_name'] if user else "Store Operator")
    staff_user_id = user['id'] if user else None

    customer_staff_id = (data.get("customer_staff_id") or data.get("staff_id") or "").strip().upper()
    customer_staff_name = (data.get("customer_staff_name") or data.get("staff_name_beneficiary") or "").strip()
    customer_staff_phone = (data.get("customer_staff_phone") or data.get("staff_phone") or data.get("phone") or "").strip()
    department = (data.get("department") or "").strip()
    purpose = (data.get("purpose") or data.get("reason") or "").strip()

    if not items:
        return jsonify({"success": False, "error": "Cart is empty"}), 400

    is_staff_issue = (sale_type == "STAFF_COLLEGE_ISSUE") or (payment_mode in ["Free_Staff_College", "Free_Official", "Free", "College_Free"])

    if is_staff_issue:
        if not customer_staff_name:
            return jsonify({"success": False, "error": "Staff Full Name is required for Institutional Issue"}), 400
        if not department:
            department = "General Administration"
        if not purpose:
            purpose = "Official College Use"
        sale_type = "STAFF_COLLEGE_ISSUE"
        norm_mode = "Free_Staff_College"
    else:
        if "card" in (payment_mode or "").strip().lower():
            return jsonify({"success": False, "error": "Card payments are disabled. Only Cash and UPI are supported."}), 400
        sale_type = "ITEM_SALE"
        norm_mode = normalize_payment_mode(payment_mode)

    conn = get_institute_connection(inst_id)
    created_new_staff = False
    try:
        cur = conn.cursor()

        # Check stock for items in this institute's separate DB
        for it in items:
            cur.execute("SELECT stock_quantity, name FROM inventory WHERE id = ?", (it['id'],))
            inv_row = cur.fetchone()
            if not inv_row:
                return jsonify({"success": False, "error": f"Item '{it.get('name', it['id'])}' does not exist in {inst_name} catalog."}), 400
            if inv_row['stock_quantity'] < int(it['qty']):
                return jsonify({
                    "success": False,
                    "error": f"Insufficient stock for '{inv_row['name']}'. Available: {inv_row['stock_quantity']}, Requested: {it['qty']}"
                }), 400

        catalog_value = sum(float(it['qty']) * float(it['price']) for it in items)
        total_amount = 0.0 if is_staff_issue else catalog_value
        total_item_value = catalog_value

        timestamp = time_server.get_current_time_str()
        date_str = time_server.get_date_str()
        time_info = time_server.get_status_info()

        if is_staff_issue:
            customer_staff_id, customer_staff_phone, created_new_staff = _upsert_institute_staff(
                cur, inst['code'], customer_staff_id, customer_staff_name, department, customer_staff_phone, timestamp
            )

        cur.execute("SELECT COUNT(*) as count FROM sales")
        sale_count = cur.fetchone()['count'] + 1
        prefix = "STF" if is_staff_issue else "REC"
        receipt_no = f"{prefix}-{inst['code']}-{date_str.replace('-', '')}-{sale_count:04d}"

        if is_staff_issue and not notes:
            notes = f"Staff Institutional Issue: {customer_staff_name} ({customer_staff_id} • {department}) - {purpose}"

        cur.execute("""
        INSERT INTO sales (
            receipt_no, sale_type, total_amount, total_item_value, payment_mode,
            staff_id, staff_name, customer_staff_id, customer_staff_name, department, purpose,
            timestamp, date_str, notes, institution_id, institution_name
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            receipt_no, sale_type, total_amount, total_item_value, norm_mode,
            staff_user_id, staff_name, customer_staff_id, customer_staff_name, department, purpose,
            timestamp, date_str, notes, inst_id, inst_name
        ))
        sale_id = cur.lastrowid

        receipt_items = []
        for it in items:
            cur.execute("SELECT cost_price FROM inventory WHERE id = ?", (it['id'],))
            c_row = cur.fetchone()
            cost_price = float(c_row['cost_price']) if (c_row and c_row['cost_price'] is not None) else 0.0

            cur.execute("""
            INSERT INTO sale_items (sale_id, item_id, item_name, quantity, unit_price, cost_price, subtotal)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (sale_id, it['id'], it['name'], it['qty'], it['price'], cost_price, it['qty'] * it['price']))

            cur.execute("UPDATE inventory SET stock_quantity = stock_quantity - ? WHERE id = ?", (it['qty'], it['id']))
            receipt_items.append({
                "name": it['name'],
                "qty": it['qty'],
                "price": it['price'],
                "cost_price": cost_price,
                "subtotal": it['qty'] * it['price']
            })

        conn.commit()
    finally:
        conn.close()

    return jsonify({
        "success": True,
        "is_staff_issue": is_staff_issue,
        "created_new_staff": created_new_staff,
        "receipt": {
            "receipt_no": receipt_no,
            "sale_type": sale_type,
            "timestamp": timestamp,
            "date": date_str,
            "total_amount": round(total_amount, 2),
            "catalog_value": round(total_item_value, 2),
            "payment_mode": norm_mode,
            "staff_operator": staff_name,
            "institution_id": inst_id,
            "institution_name": inst_name,
            "institution_code": inst['code'],
            "customer_staff_id": customer_staff_id if is_staff_issue else None,
            "customer_staff_name": customer_staff_name if is_staff_issue else None,
            "customer_staff_phone": customer_staff_phone if is_staff_issue else None,
            "department": department if is_staff_issue else None,
            "purpose": purpose if is_staff_issue else None,
            "items": receipt_items,
            "time_source": "Google Time Synced" if time_info['synced'] else "Clock"
        }
    })


def _upsert_institute_staff(cur, inst_code: str, staff_id_code: str, full_name: str, department: str, phone: str, timestamp: str):
    """Find or create a staff beneficiary in college_staff (auto-generating Staff ID on first visit)."""
    code = (staff_id_code or "").strip().upper()
    name = (full_name or "").strip()
    dept = (department or "").strip() or "General Administration"
    ph = (phone or "").strip()

    existing = None
    if code:
        cur.execute("SELECT id, staff_id_code, phone FROM college_staff WHERE UPPER(staff_id_code) = ?", (code,))
        existing = cur.fetchone()
    if not existing and name:
        cur.execute("SELECT id, staff_id_code, phone FROM college_staff WHERE LOWER(full_name) = ? ORDER BY id ASC LIMIT 1", (name.lower(),))
        existing = cur.fetchone()

    if existing:
        resolved_code = existing['staff_id_code']
        resolved_phone = ph or (existing['phone'] or '')
        cur.execute(
            "UPDATE college_staff SET full_name = ?, department = ?, phone = ? WHERE id = ?",
            (name, dept, resolved_phone, existing['id']),
        )
        return resolved_code, resolved_phone, False

    if not code:
        cur.execute("SELECT COUNT(*) as c FROM college_staff")
        next_num = cur.fetchone()['c'] + 1
        prefix = f"STF-{inst_code}" if inst_code else "STF"
        code = f"{prefix}-{next_num:03d}"
        while True:
            cur.execute("SELECT id FROM college_staff WHERE UPPER(staff_id_code) = ?", (code,))
            if not cur.fetchone():
                break
            next_num += 1
            code = f"{prefix}-{next_num:03d}"

    cur.execute("""
    INSERT INTO college_staff (staff_id_code, full_name, department, phone, designation, created_at)
    VALUES (?, ?, ?, ?, 'Staff Member', ?)
    """, (code, name, dept, ph, timestamp))
    return code, ph, True


# ================= PAPER LOSS AUDIT APIS =================

@app.route("/api/paper/record", methods=["POST"])
@app.route("/api/paper-record", methods=["POST"])
def api_paper_record():
    insts, _, user, err = resolve_request_context(allow_all=False)
    if err:
        return err
    inst = insts[0]
    inst_id = inst['id']
    inst_name = inst['name']

    data = request.json or {}
    copy_type = data.get("copy_type", "PAID")
    num_copies = int(data.get("num_copies", 0))
    staff_name = data.get("operator_staff_name") or (user['full_name'] if user else "Store Staff")

    if num_copies <= 0:
        return jsonify({"success": False, "error": "Copy count must be greater than 0"}), 400

    conn = get_institute_connection(inst_id)
    try:
        cur = conn.cursor()

        cur.execute("SELECT value FROM system_config WHERE key = 'paper_stock_sheets'")
        row = cur.fetchone()
        current_sheets = int(row['value']) if row else 5000
        if current_sheets < num_copies:
            return jsonify({"success": False, "error": f"Insufficient paper stock in {inst_name}. Remaining: {current_sheets} sheets"}), 400

        timestamp = time_server.get_current_time_str()
        date_str = time_server.get_date_str()

        if copy_type == "PAID":
            cur.execute("SELECT value FROM system_config WHERE key = 'cost_per_copy'")
            c_row = cur.fetchone()
            rate = float(c_row['value']) if c_row else 1.50
            payment_mode = data.get("payment_mode", "Cash")
            if "card" in (payment_mode or "").strip().lower():
                return jsonify({"success": False, "error": "Card payments are disabled. Only Cash and UPI are supported."}), 400
            norm_mode = normalize_payment_mode(payment_mode)
            total_amount = round(num_copies * rate, 2)

            cur.execute("""
            INSERT INTO copy_transactions (
                copy_type, num_copies, cost_per_copy, total_amount, payment_mode,
                operator_staff_name, timestamp, date_str, institution_id, institution_name
            ) VALUES ('PAID', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (num_copies, rate, total_amount, norm_mode, staff_name, timestamp, date_str, inst_id, inst_name))
            copy_tr_id = cur.lastrowid

            cur.execute("SELECT COUNT(*) as count FROM sales")
            receipt_no = f"PPR-{inst['code']}-{date_str.replace('-', '')}-{cur.fetchone()['count']+1:04d}"
            cur.execute("""
            INSERT INTO sales (receipt_no, sale_type, total_amount, payment_mode, staff_name, timestamp, date_str, notes, institution_id, institution_name)
            VALUES (?, 'COPY_PAID', ?, ?, ?, ?, ?, ?, ?, ?)
            """, (receipt_no, total_amount, norm_mode, staff_name, timestamp, date_str, f"Paid Photocopies: {num_copies} sheets", inst_id, inst_name))
            sale_id = cur.lastrowid
            cur.execute("UPDATE copy_transactions SET sale_id = ? WHERE id = ?", (sale_id, copy_tr_id))

        else:
            official_staff = data.get("official_staff_name", "").strip()
            staff_id_code = (data.get("staff_id_code") or data.get("staff_id") or "").strip().upper()
            staff_phone = (data.get("staff_phone") or data.get("phone") or "").strip()
            department = data.get("department", "").strip()
            reason = data.get("reason", "").strip()

            if not official_staff:
                return jsonify({"success": False, "error": "Staff Full Name is required for Official Free Copies"}), 400
            if not reason or reason.lower() == "null":
                reason = "Official College Use"
            if not department:
                department = "General Administration"

            staff_id_code, staff_phone, created_new_staff = _upsert_institute_staff(
                cur, inst['code'], staff_id_code, official_staff, department, staff_phone, timestamp
            )

            cur.execute("""
            INSERT INTO copy_transactions (
                copy_type, num_copies, cost_per_copy, total_amount, payment_mode,
                official_staff_name, department, reason,
                operator_staff_name, timestamp, date_str, staff_id_code, institution_id, institution_name
            ) VALUES ('OFFICIAL', ?, 0.0, 0.0, 'FREE_COLLEGE', ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (num_copies, official_staff, department, reason, staff_name, timestamp, date_str, staff_id_code, inst_id, inst_name))
            copy_tr_id = cur.lastrowid

            cur.execute("SELECT COUNT(*) as count FROM sales")
            receipt_no = f"AUD-{inst['code']}-{date_str.replace('-', '')}-{cur.fetchone()['count']+1:04d}"
            cur.execute("""
            INSERT INTO sales (
                receipt_no, sale_type, total_amount, total_item_value, payment_mode,
                staff_name, timestamp, date_str, notes,
                customer_staff_id, customer_staff_name, department, purpose, institution_id, institution_name
            ) VALUES (?, 'COPY_OFFICIAL', 0.0, 0.0, 'Free_Official', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                receipt_no, staff_name, timestamp, date_str,
                f"Official Free Copy ({num_copies} sheets): {official_staff} ({staff_id_code} • {department}) - {reason}",
                staff_id_code, official_staff, department, reason, inst_id, inst_name
            ))
            sale_id = cur.lastrowid
            cur.execute("UPDATE copy_transactions SET sale_id = ? WHERE id = ?", (sale_id, copy_tr_id))

        new_paper_stock = max(0, current_sheets - num_copies)
        cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('paper_stock_sheets', ?)", (str(new_paper_stock),))

        conn.commit()
        resp_payload = {
            "success": True,
            "message": f"Successfully logged {num_copies} photocopy sheets in {inst_name}",
            "remaining_sheets": new_paper_stock,
            "institution_id": inst_id,
            "institution_name": inst_name
        }
        if copy_type != "PAID":
            resp_payload["staff_id"] = staff_id_code
            resp_payload["staff_phone"] = staff_phone
            resp_payload["created_new_staff"] = created_new_staff
        return jsonify(resp_payload)
    finally:
        conn.close()


@app.route("/api/paper-audit", methods=["GET"])
@app.route("/api/paper/audit", methods=["GET"])
def api_paper_audit():
    insts, is_all, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    date_filter = request.args.get("date", time_server.get_date_str())
    type_filter = request.args.get("type", "ALL")
    sort_filter = request.args.get("sort", "newest")
    search = request.args.get("search", "").strip().lower()

    summary = {"paid_copies": 0, "paid_revenue": 0.0, "official_copies": 0, "total_copies": 0}
    logs = []
    current_sheets = 0

    for inst in insts:
        iid = inst['id']
        iconn = get_institute_connection(iid)
        try:
            cur = iconn.cursor()
            cur.execute("""
            SELECT 
                COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN num_copies ELSE 0 END), 0) as paid_copies,
                COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN total_amount ELSE 0 END), 0) as paid_revenue,
                COALESCE(SUM(CASE WHEN copy_type = 'OFFICIAL' THEN num_copies ELSE 0 END), 0) as official_copies,
                COALESCE(SUM(num_copies), 0) as total_copies
            FROM copy_transactions
            WHERE (? = 'ALL' OR date_str = ?)
            """, (date_filter, date_filter))
            s = dict(cur.fetchone())
            summary['paid_copies'] += s['paid_copies']
            summary['paid_revenue'] = round(summary['paid_revenue'] + float(s['paid_revenue'] or 0), 2)
            summary['official_copies'] += s['official_copies']
            summary['total_copies'] += s['total_copies']

            query = """
            SELECT id, copy_type, num_copies, cost_per_copy, total_amount, payment_mode,
                   official_staff_name, department, reason, operator_staff_name, timestamp, date_str
            FROM copy_transactions
            WHERE 1=1
            """
            params = []
            if date_filter and date_filter != "ALL":
                query += " AND date_str = ?"
                params.append(date_filter)
            if type_filter != "ALL":
                query += " AND copy_type = ?"
                params.append(type_filter)
            if search:
                query += " AND (LOWER(COALESCE(official_staff_name, '')) LIKE ? OR LOWER(COALESCE(department, '')) LIKE ? OR LOWER(COALESCE(reason, '')) LIKE ? OR LOWER(operator_staff_name) LIKE ?)"
                params.extend([f"%{search}%", f"%{search}%", f"%{search}%", f"%{search}%"])

            cur.execute(query, tuple(params))
            for r in cur.fetchall():
                d = dict(r)
                d['institution_id'] = iid
                d['institution_name'] = inst['name']
                d['institution_code'] = inst['code']
                logs.append(d)

            cur.execute("SELECT value FROM system_config WHERE key = 'paper_stock_sheets'")
            prow = cur.fetchone()
            current_sheets += int(prow['value']) if prow else 5000
        finally:
            iconn.close()

    if sort_filter == "oldest":
        logs.sort(key=lambda x: x.get('timestamp') or '')
    elif sort_filter == "copies_desc":
        logs.sort(key=lambda x: x.get('num_copies', 0), reverse=True)
    elif sort_filter == "staff_asc":
        logs.sort(key=lambda x: (x.get('official_staff_name') or '').lower())
    elif sort_filter == "dept_asc":
        logs.sort(key=lambda x: (x.get('department') or '').lower())
    else:
        logs.sort(key=lambda x: x.get('timestamp') or '', reverse=True)

    official_logs = [l for l in logs if l['copy_type'] == 'OFFICIAL']
    paid_logs = [l for l in logs if l['copy_type'] == 'PAID']
    cost_per_copy = float(get_institute_config(insts[0]['id'], "cost_per_copy", "1.50")) if (not is_all and insts) else float(get_config("cost_per_copy", "1.50"))

    return jsonify({
        "date": date_filter,
        "summary": summary,
        "current_paper_stock_sheets": current_sheets,
        "cost_per_copy": cost_per_copy,
        "logs": logs,
        "count": len(logs),
        "official_logs": official_logs,
        "paid_logs": paid_logs,
        "institution_id": None if is_all else (insts[0]['id'] if insts else None)
    })


@app.route("/api/paper-audit/export", methods=["GET"])
@app.route("/api/paper/audit/export", methods=["GET"])
def api_paper_audit_export():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    date_filter = request.args.get("date", time_server.get_date_str())
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Photocopy Audit"

    headers = ["Institute", "Audit ID", "Timestamp", "Type", "Copies", "Staff / Beneficiary", "Department", "Reason / Purpose", "Amount (₹)", "Payment", "Operator"]
    ws.append(headers)

    header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="B45309", end_color="B45309", fill_type="solid")
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = header_font
        cell.fill = header_fill

    for inst in insts:
        iconn = get_institute_connection(inst['id'])
        try:
            cur = iconn.cursor()
            cur.execute("""
            SELECT id, timestamp, copy_type, num_copies, official_staff_name, department, reason, total_amount, payment_mode, operator_staff_name
            FROM copy_transactions
            WHERE (? = 'ALL' OR date_str = ?)
            ORDER BY id ASC
            """, (date_filter, date_filter))
            for r in cur.fetchall():
                ws.append([
                    inst['name'],
                    r['id'],
                    r['timestamp'],
                    "OFFICIAL FREE" if r['copy_type'] == 'OFFICIAL' else "PAID PERSONAL",
                    r['num_copies'],
                    r['official_staff_name'] or 'Student/Staff',
                    r['department'] or '-',
                    r['reason'] or 'Personal copy',
                    r['total_amount'],
                    r['payment_mode'],
                    r['operator_staff_name']
                ])
        finally:
            iconn.close()

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f"crosop_photocopy_audit_{date_filter}.xlsx"
    return send_file(output, as_attachment=True, download_name=filename, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ================= STAFF INSTITUTIONAL USAGE & REQUISITION TRACKER APIS =================

@app.route("/api/staff-usage", methods=["GET"])
@app.route("/api/staff/usage", methods=["GET"])
def api_staff_usage():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    staff_id_filter = request.args.get("staff_id", "").strip().lower()
    dept_filter = request.args.get("department", "").strip().lower()
    search = request.args.get("search", "").strip().lower()
    sort_by = request.args.get("sort_by", "value_desc").strip().lower()

    if not start_date and not end_date:
        now_dt = datetime.now()
        start_date = (now_dt - timedelta(days=30)).strftime("%Y-%m-%d")
        end_date = now_dt.strftime("%Y-%m-%d")
    elif start_date and not end_date:
        end_date = start_date
    elif end_date and not start_date:
        start_date = end_date

    staff_dict = {}

    for inst in insts:
        iid = inst['id']
        iname = inst['name']
        iconn = get_institute_connection(iid)
        try:
            cur = iconn.cursor()

            s_query = """
            SELECT s.id, s.receipt_no, s.sale_type, s.total_amount, s.total_item_value,
                   s.customer_staff_id, s.customer_staff_name, s.department, s.purpose,
                   s.timestamp, s.date_str, s.staff_name as operator_name
            FROM sales s
            WHERE s.sale_type = 'STAFF_COLLEGE_ISSUE'
              AND s.date_str BETWEEN ? AND ?
            """
            s_params = [start_date, end_date]
            if staff_id_filter:
                s_query += " AND (LOWER(COALESCE(s.customer_staff_id, '')) = ? OR LOWER(COALESCE(s.customer_staff_id, '')) LIKE ?)"
                s_params.extend([staff_id_filter, f"%{staff_id_filter}%"])
            s_query += " ORDER BY s.id DESC"
            cur.execute(s_query, tuple(s_params))
            sales_rows = [dict(r) for r in cur.fetchall()]

            sale_ids = [r['id'] for r in sales_rows]
            items_by_sale = {}
            if sale_ids:
                placeholders = ','.join('?' for _ in sale_ids)
                cur.execute(f"SELECT sale_id, item_id, item_name, quantity, unit_price, subtotal FROM sale_items WHERE sale_id IN ({placeholders})", tuple(sale_ids))
                for it in cur.fetchall():
                    items_by_sale.setdefault(it['sale_id'], []).append(dict(it))

            c_query = """
            SELECT ct.id, ct.staff_id_code, ct.official_staff_name, ct.department, ct.reason,
                   ct.num_copies, ct.cost_per_copy, ct.total_amount, ct.timestamp, ct.date_str, ct.operator_staff_name
            FROM copy_transactions ct
            WHERE ct.copy_type = 'OFFICIAL'
              AND ct.date_str BETWEEN ? AND ?
            """
            c_params = [start_date, end_date]
            if staff_id_filter:
                c_query += " AND (LOWER(COALESCE(ct.staff_id_code, '')) = ? OR LOWER(COALESCE(ct.staff_id_code, '')) LIKE ?)"
                c_params.extend([staff_id_filter, f"%{staff_id_filter}%"])
            c_query += " ORDER BY ct.id DESC"
            cur.execute(c_query, tuple(c_params))
            copy_rows = [dict(r) for r in cur.fetchall()]

            cur.execute("SELECT staff_id_code, full_name, department, phone FROM college_staff")
            registry_map = {r['staff_id_code'].upper(): dict(r) for r in cur.fetchall()}

            for s in sales_rows:
                s_items = items_by_sale.get(s['id'], [])
                code = (s['customer_staff_id'] or 'STF-GEN').strip().upper()
                reg = registry_map.get(code, {})
                name = (s['customer_staff_name'] or reg.get('full_name') or 'Staff Member').strip()
                dept = (s['department'] or reg.get('department') or 'General').strip()
                phone = (reg.get('phone') or '').strip()
                key = f"{iid}:{code or name.lower()}"
                if key not in staff_dict:
                    staff_dict[key] = {
                        "staff_id": code,
                        "staff_name": name,
                        "staff_phone": phone,
                        "department": dept,
                        "institution_id": iid,
                        "institution_name": iname,
                        "total_items_count": 0,
                        "total_items_value": 0.0,
                        "total_copies_sheets": 0,
                        "total_issues_count": 0,
                        "latest_timestamp": s['timestamp'] or '',
                        "items_breakdown": {},
                        "activity": []
                    }
                st = staff_dict[key]
                if not st["staff_phone"] and phone:
                    st["staff_phone"] = phone
                if (s['timestamp'] or '') > st["latest_timestamp"]:
                    st["latest_timestamp"] = s['timestamp'] or ''
                st["total_issues_count"] += 1
                st["total_items_value"] += float(s['total_item_value'] or 0)
                item_names_str = []
                for it in s_items:
                    st["total_items_count"] += it['quantity']
                    inm = it['item_name']
                    item_names_str.append(f"{inm} (x{it['quantity']})")
                    if inm not in st["items_breakdown"]:
                        st["items_breakdown"][inm] = {
                            "item_name": inm,
                            "quantity": 0,
                            "unit_price": it['unit_price'],
                            "total_value": 0.0
                        }
                    st["items_breakdown"][inm]["quantity"] += it['quantity']
                    st["items_breakdown"][inm]["total_value"] += it['subtotal']

                st["activity"].append({
                    "id": s['id'],
                    "receipt_no": s['receipt_no'],
                    "type": "ITEM_ISSUE",
                    "timestamp": s['timestamp'],
                    "date": s['date_str'],
                    "summary": ', '.join(item_names_str) or 'Store Items',
                    "quantity": sum(it['quantity'] for it in s_items),
                    "value": round(float(s['total_item_value'] or 0), 2),
                    "purpose": s['purpose'] or 'College Institutional Use',
                    "operator": s['operator_name'],
                    "institution_name": iname
                })

            for c in copy_rows:
                code = (c['staff_id_code'] or 'STF-PPR').strip().upper()
                reg = registry_map.get(code, {})
                name = (c['official_staff_name'] or reg.get('full_name') or 'Staff Member').strip()
                dept = (c['department'] or reg.get('department') or 'General').strip()
                phone = (reg.get('phone') or '').strip()
                key = f"{iid}:{code or name.lower()}"
                if key not in staff_dict:
                    staff_dict[key] = {
                        "staff_id": code,
                        "staff_name": name,
                        "staff_phone": phone,
                        "department": dept,
                        "institution_id": iid,
                        "institution_name": iname,
                        "total_items_count": 0,
                        "total_items_value": 0.0,
                        "total_copies_sheets": 0,
                        "total_issues_count": 0,
                        "latest_timestamp": c['timestamp'] or '',
                        "items_breakdown": {},
                        "activity": []
                    }
                st = staff_dict[key]
                if not st["staff_phone"] and phone:
                    st["staff_phone"] = phone
                if (c['timestamp'] or '') > st["latest_timestamp"]:
                    st["latest_timestamp"] = c['timestamp'] or ''
                st["total_issues_count"] += 1
                st["total_copies_sheets"] += c['num_copies']
                st["activity"].append({
                    "id": c['id'],
                    "receipt_no": f"AUD-PPR-{c['id']:04d}",
                    "type": "COPY_AUDIT",
                    "timestamp": c['timestamp'],
                    "date": c['date_str'],
                    "summary": f"Photocopy Audit ({c['num_copies']} sheets)",
                    "quantity": c['num_copies'],
                    "value": 0.0,
                    "purpose": c['reason'] or 'Official College Photocopy',
                    "operator": c['operator_staff_name'],
                    "institution_name": iname
                })
        finally:
            iconn.close()

    all_departments = sorted({v['department'] for v in staff_dict.values() if v.get('department')})

    staff_list = []
    grand_items_val = 0.0
    grand_items_qty = 0
    grand_copies = 0
    grand_trans = 0

    for v in staff_dict.values():
        if dept_filter and v['department'].lower() != dept_filter:
            continue
        if search:
            haystack = " ".join([
                v['staff_id'],
                v['staff_name'],
                v.get('staff_phone', ''),
                v['department'],
                v.get('institution_name', ''),
                " ".join(a.get('summary', '') + " " + a.get('purpose', '') for a in v['activity'])
            ]).lower()
            if search not in haystack:
                continue

        v["total_items_value"] = round(v["total_items_value"], 2)
        v["items_breakdown"] = list(v["items_breakdown"].values())
        v["activity"].sort(key=lambda x: x['timestamp'], reverse=True)
        staff_list.append(v)

        grand_items_val += v["total_items_value"]
        grand_items_qty += v["total_items_count"]
        grand_copies += v["total_copies_sheets"]
        grand_trans += v["total_issues_count"]

    if sort_by == "value_asc":
        staff_list.sort(key=lambda x: (x['total_items_value'], x['total_copies_sheets']))
    elif sort_by == "name_asc":
        staff_list.sort(key=lambda x: x['staff_name'].lower())
    elif sort_by == "name_desc":
        staff_list.sort(key=lambda x: x['staff_name'].lower(), reverse=True)
    elif sort_by == "id_asc":
        staff_list.sort(key=lambda x: x['staff_id'].lower())
    elif sort_by == "dept_asc":
        staff_list.sort(key=lambda x: (x['department'].lower(), x['staff_name'].lower()))
    elif sort_by == "copies_desc":
        staff_list.sort(key=lambda x: (x['total_copies_sheets'], x['total_items_value']), reverse=True)
    elif sort_by == "visits_desc":
        staff_list.sort(key=lambda x: (x['total_issues_count'], x['total_items_value']), reverse=True)
    elif sort_by == "recent_desc":
        staff_list.sort(key=lambda x: x.get('latest_timestamp', ''), reverse=True)
    else:
        staff_list.sort(key=lambda x: (x['total_items_value'], x['total_copies_sheets']), reverse=True)

    return jsonify({
        "success": True,
        "start_date": start_date,
        "end_date": end_date,
        "departments": all_departments,
        "summary": {
            "total_staff_count": len(staff_list),
            "grand_total_items_value": round(grand_items_val, 2),
            "grand_total_items_count": grand_items_qty,
            "grand_total_copies_sheets": grand_copies,
            "grand_total_transactions": grand_trans
        },
        "staff_list": staff_list
    })


@app.route("/api/staff-usage/export", methods=["GET"])
@app.route("/api/staff/usage/export", methods=["GET"])
def api_staff_usage_export():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    if not start_date and not end_date:
        now_dt = datetime.now()
        start_date = (now_dt - timedelta(days=30)).strftime("%Y-%m-%d")
        end_date = now_dt.strftime("%Y-%m-%d")
    elif start_date and not end_date:
        end_date = start_date
    elif end_date and not start_date:
        start_date = end_date

    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Staff Summary"
    headers1 = ["Institute", "Staff ID", "Staff Full Name", "Department", "Store Items Taken (Qty)", "Total Items Value (₹)", "Photocopy Sheets Consumed", "Total Issue Events"]
    ws1.append(headers1)

    h_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    h_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    for col in range(1, len(headers1) + 1):
        cell = ws1.cell(row=1, column=col)
        cell.font = h_font
        cell.fill = h_fill

    ws2 = wb.create_sheet(title="Items Issued Detail")
    headers2 = ["Institute", "Date & Time", "Receipt Ref", "Staff ID", "Staff Name", "Department", "Item Name", "Quantity", "Unit Price (₹)", "Total Value (₹)", "Purpose / Reason", "Store Operator"]
    ws2.append(headers2)
    h_fill2 = PatternFill(start_color="0D9488", end_color="0D9488", fill_type="solid")
    for col in range(1, len(headers2) + 1):
        cell = ws2.cell(row=1, column=col)
        cell.font = h_font
        cell.fill = h_fill2

    ws3 = wb.create_sheet(title="Photocopy Audits")
    headers3 = ["Institute", "Date & Time", "Staff ID", "Staff Name", "Department", "Number of Sheets", "Purpose / Reason", "Store Operator"]
    ws3.append(headers3)
    h_fill3 = PatternFill(start_color="D97706", end_color="D97706", fill_type="solid")
    for col in range(1, len(headers3) + 1):
        cell = ws3.cell(row=1, column=col)
        cell.font = h_font
        cell.fill = h_fill3

    for inst in insts:
        iconn = get_institute_connection(inst['id'])
        try:
            cur = iconn.cursor()
            cur.execute("""
            SELECT s.id, s.receipt_no, s.customer_staff_id, s.customer_staff_name, s.department, s.purpose,
                   s.total_item_value, s.timestamp, s.date_str, s.staff_name as operator_name
            FROM sales s
            WHERE s.sale_type = 'STAFF_COLLEGE_ISSUE' AND s.date_str BETWEEN ? AND ?
            ORDER BY s.id ASC
            """, (start_date, end_date))
            sales = [dict(r) for r in cur.fetchall()]

            cur.execute("""
            SELECT ct.id, ct.staff_id_code, ct.official_staff_name, ct.department, ct.reason,
                   ct.num_copies, ct.timestamp, ct.date_str, ct.operator_staff_name
            FROM copy_transactions ct
            WHERE ct.copy_type = 'OFFICIAL' AND ct.date_str BETWEEN ? AND ?
            ORDER BY ct.id ASC
            """, (start_date, end_date))
            copies = [dict(r) for r in cur.fetchall()]

            staff_summary = {}
            items_map = {}
            if sales:
                s_ids = [s['id'] for s in sales]
                cur.execute(f"SELECT sale_id, item_name, quantity, unit_price, subtotal FROM sale_items WHERE sale_id IN ({','.join('?' for _ in s_ids)})", tuple(s_ids))
                for it in cur.fetchall():
                    items_map.setdefault(it['sale_id'], []).append(dict(it))

            for s in sales:
                code = s['customer_staff_id'] or 'STF-GEN'
                st = staff_summary.setdefault(code, {
                    "inst": inst['name'], "id": code, "name": s['customer_staff_name'], "dept": s['department'],
                    "items_qty": 0, "val": 0.0, "copies": 0, "events": 0
                })
                st["val"] += float(s['total_item_value'] or 0)
                st["events"] += 1
                for it in items_map.get(s['id'], []):
                    st["items_qty"] += it['quantity']
                    ws2.append([
                        inst['name'], s['timestamp'], s['receipt_no'], s['customer_staff_id'], s['customer_staff_name'],
                        s['department'], it['item_name'], it['quantity'], it['unit_price'], it['subtotal'],
                        s['purpose'], s['operator_name']
                    ])

            for c in copies:
                code = c['staff_id_code'] or 'STF-GEN'
                st = staff_summary.setdefault(code, {
                    "inst": inst['name'], "id": code, "name": c['official_staff_name'], "dept": c['department'],
                    "items_qty": 0, "val": 0.0, "copies": 0, "events": 0
                })
                st["copies"] += c['num_copies']
                st["events"] += 1
                ws3.append([
                    inst['name'], c['timestamp'], c['staff_id_code'], c['official_staff_name'],
                    c['department'], c['num_copies'], c['reason'], c['operator_staff_name']
                ])

            for st in staff_summary.values():
                ws1.append([st['inst'], st['id'], st['name'], st['dept'], st['items_qty'], round(st['val'], 2), st['copies'], st['events']])
        finally:
            iconn.close()

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f"crosop_staff_institutional_usage_{start_date}_to_{end_date}.xlsx"
    return send_file(output, download_name=filename, as_attachment=True, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ================= INVENTORY CATALOG APIS =================

@app.route("/api/inventory", methods=["GET"])
def api_inventory():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    filter_type = request.args.get("filter", "ALL")
    search = request.args.get("search", "").strip().lower()
    category = request.args.get("category", "ALL")

    items = []
    for inst in insts:
        iconn = get_institute_connection(inst['id'])
        try:
            cur = iconn.cursor()
            query = "SELECT id, item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit, updated_at FROM inventory WHERE 1=1"
            params = []

            if filter_type == "OUT":
                query += " AND stock_quantity <= 0"
            elif filter_type == "LOW":
                query += " AND stock_quantity > 0 AND stock_quantity <= min_alert_stock"
            elif filter_type == "IN":
                query += " AND stock_quantity > min_alert_stock"

            if category != "ALL" and category:
                query += " AND LOWER(category) = LOWER(?)"
                params.append(category)

            if search:
                query += " AND (LOWER(name) LIKE ? OR LOWER(item_code) LIKE ?)"
                params.extend([f"%{search}%", f"%{search}%"])

            cur.execute(query, tuple(params))
            for r in cur.fetchall():
                d = dict(r)
                d['institution_id'] = inst['id']
                d['institution_name'] = inst['name']
                d['institution_code'] = inst['code']
                items.append(d)
        finally:
            iconn.close()

    items.sort(key=lambda it: (1 if it['stock_quantity'] <= 0 else (2 if it['stock_quantity'] <= it['min_alert_stock'] else 3), it['name'].lower()))
    return jsonify({"items": items, "count": len(items)})


def _generate_item_code(cur, category: str = "General", name: str = "") -> str:
    """Generate a unique uppercase product code (e.g., STA-001) automatically."""
    raw = "".join(ch for ch in (category or name or "ITM").upper() if ch.isalnum())
    prefix = (raw[:3] or "ITM").ljust(3, "X")
    cur.execute("SELECT COUNT(*) as c FROM inventory")
    next_num = cur.fetchone()['c'] + 1
    while True:
        candidate = f"{prefix}-{next_num:03d}"
        cur.execute("SELECT id FROM inventory WHERE UPPER(item_code) = ?", (candidate,))
        if not cur.fetchone():
            return candidate
        next_num += 1


@app.route("/api/inventory/next-code", methods=["GET"])
def api_inventory_next_code():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err
    category = request.args.get("category", "General").strip()
    name = request.args.get("name", "").strip()
    if not insts:
        raw = "".join(ch for ch in (category or name or "ITM").upper() if ch.isalnum())
        return jsonify({"success": True, "item_code": f"{(raw[:3] or 'ITM')}-001"})
    conn = get_institute_connection(insts[0]['id'])
    try:
        cur = conn.cursor()
        code = _generate_item_code(cur, category, name)
    finally:
        conn.close()
    return jsonify({"success": True, "item_code": code})


@app.route("/api/inventory/save", methods=["POST"])
def api_inventory_save():
    insts, _, _, err = resolve_request_context(allow_all=False)
    if err:
        return err
    inst = insts[0]

    data = request.json or {}
    item_id = data.get("id")
    code = data.get("item_code", "").strip().upper()
    name = data.get("name", "").strip()
    category = data.get("category", "General").strip()
    price = float(data.get("unit_price", 0))
    cost = float(data.get("cost_price", 0))
    qty = int(data.get("stock_quantity", 0))
    min_alert = int(data.get("min_alert_stock", 5))
    unit = data.get("unit", "pcs").strip()

    if not name:
        return jsonify({"success": False, "error": "Item Name is required"}), 400

    conn = get_institute_connection(inst['id'])
    try:
        cur = conn.cursor()
        now_str = time_server.get_current_time_str()

        if not code:
            code = _generate_item_code(cur, category, name)

        if item_id:
            cur.execute("""
            UPDATE inventory SET item_code = ?, name = ?, category = ?, unit_price = ?, cost_price = ?,
                                 stock_quantity = ?, min_alert_stock = ?, unit = ?, updated_at = ?
            WHERE id = ?
            """, (code, name, category, price, cost, qty, min_alert, unit, now_str, item_id))
        else:
            cur.execute("SELECT id FROM inventory WHERE UPPER(item_code) = ?", (code,))
            if cur.fetchone():
                return jsonify({"success": False, "error": f"Item code '{code}' already exists in {inst['name']}"}), 400

            cur.execute("""
            INSERT INTO inventory (item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (code, name, category, price, cost, qty, min_alert, unit, now_str))

        conn.commit()
    finally:
        conn.close()
    return jsonify({"success": True, "item_code": code, "message": f"Item '{name}' ({code}) saved in {inst['name']} database"})


@app.route("/api/inventory/delete", methods=["POST"])
def api_inventory_delete():
    insts, _, _, err = resolve_request_context(allow_all=False)
    if err:
        return err
    inst = insts[0]

    data = request.json or {}
    item_id = data.get("id")
    if not item_id:
        return jsonify({"success": False, "error": "Item ID required"}), 400

    conn = get_institute_connection(inst['id'])
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM inventory WHERE id = ?", (item_id,))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"success": True, "message": "Item deleted successfully"})


@app.route("/api/inventory/template", methods=["GET"])
def api_inventory_template():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Inventory Bulk Import"

    headers = ["Item Code", "Item Name", "Category", "Selling Price", "Cost Price", "Stock Quantity", "Alert Threshold", "Unit"]
    ws.append(headers)

    header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")

    sample_rows = [
        ["STN-020", "Pilot G2 Gel Pen (Blue)", "Stationery", 45.0, 32.0, 100, 20, "pcs"],
        ["NB-008", "Classmate Graph Book (60 Pages)", "Notebooks", 35.0, 24.0, 50, 15, "pcs"],
        ["PPR-005", "A3 Chart Paper Sheets", "Paper", 10.0, 6.0, 200, 40, "sheets"]
    ]
    for r in sample_rows:
        ws.append(r)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, download_name="crosop_inventory_template.xlsx", as_attachment=True, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/api/inventory/export-excel", methods=["GET"])
def api_inventory_export():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Store Catalog"

    headers = ["Institute", "Code", "Item Name", "Category", "Selling Price (₹)", "Cost Price (₹)", "Current Stock", "Min Alert", "Status", "Unit"]
    ws.append(headers)

    header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="C2410C", end_color="C2410C", fill_type="solid")
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = header_font
        cell.fill = header_fill

    for inst in insts:
        conn = get_institute_connection(inst['id'])
        try:
            cur = conn.cursor()
            cur.execute("SELECT item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit FROM inventory ORDER BY name ASC")
            for r in cur.fetchall():
                stk = r['stock_quantity']
                status = "Out of Stock" if stk <= 0 else ("Low Stock" if stk <= r['min_alert_stock'] else "In Stock")
                ws.append([inst['name'], r['item_code'], r['name'], r['category'], r['unit_price'], r['cost_price'], stk, r['min_alert_stock'], status, r['unit']])
        finally:
            conn.close()

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"crosop_inventory_catalog_{time_server.get_date_str()}.xlsx"
    return send_file(buf, download_name=filename, as_attachment=True, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/api/inventory/import-excel", methods=["POST"])
def api_inventory_import():
    insts, _, _, err = resolve_request_context(allow_all=False)
    if err:
        return err
    inst = insts[0]

    if 'file' not in request.files:
        return jsonify({"success": False, "error": "No file uploaded"}), 400
    file = request.files['file']
    if not file.filename.endswith(('.xlsx', '.xls')):
        return jsonify({"success": False, "error": "Please upload an Excel .xlsx file"}), 400

    try:
        wb = openpyxl.load_workbook(file)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        if len(rows) < 2:
            return jsonify({"success": False, "error": "Excel sheet is empty"}), 400

        conn = get_institute_connection(inst['id'])
        try:
            cur = conn.cursor()
            now_str = time_server.get_current_time_str()
            inserted, updated = 0, 0

            for row in rows[1:]:
                if not row or not row[0] or not row[1]:
                    continue
                code = str(row[0]).strip()
                name = str(row[1]).strip()
                cat = str(row[2]).strip() if len(row) > 2 and row[2] else "General"
                price = float(row[3]) if len(row) > 3 and row[3] is not None else 0.0
                cost = float(row[4]) if len(row) > 4 and row[4] is not None else 0.0
                qty = int(row[5]) if len(row) > 5 and row[5] is not None else 0
                alert = int(row[6]) if len(row) > 6 and row[6] is not None else 5
                unit = str(row[7]).strip() if len(row) > 7 and row[7] else "pcs"

                cur.execute("SELECT id FROM inventory WHERE item_code = ?", (code,))
                existing = cur.fetchone()
                if existing:
                    cur.execute("""
                    UPDATE inventory SET name = ?, category = ?, unit_price = ?, cost_price = ?,
                                         stock_quantity = ?, min_alert_stock = ?, unit = ?, updated_at = ?
                    WHERE id = ?
                    """, (name, cat, price, cost, qty, alert, unit, now_str, existing['id']))
                    updated += 1
                else:
                    cur.execute("""
                    INSERT INTO inventory (item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (code, name, cat, price, cost, qty, alert, unit, now_str))
                    inserted += 1

            conn.commit()
        finally:
            conn.close()
        return jsonify({"success": True, "message": f"Bulk import complete in {inst['name']}: {inserted} added, {updated} updated."})
    except Exception as e:
        return jsonify({"success": False, "error": f"Import failed: {str(e)}"}), 500


# ================= STAFF PROCUREMENT REQUESTS APIS =================

@app.route("/api/requests", methods=["GET"])
def api_requests_list():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    requests_list = []
    for inst in insts:
        conn = get_institute_connection(inst['id'])
        try:
            cur = conn.cursor()
            cur.execute("""
            SELECT id, item_name, category, quantity, urgency, reason, requested_by_staff_name, status, admin_remarks, requested_at
            FROM item_requests
            ORDER BY CASE WHEN status = 'Pending' THEN 1 ELSE 2 END, id DESC
            """)
            for r in cur.fetchall():
                d = dict(r)
                d['institution_id'] = inst['id']
                d['institution_name'] = inst['name']
                d['institution_code'] = inst['code']
                requests_list.append(d)
        finally:
            conn.close()

    requests_list.sort(key=lambda r: (0 if r['status'] == 'Pending' else 1, -(r['id'])))
    return jsonify({"requests": requests_list})


@app.route("/api/requests/create", methods=["POST"])
def api_requests_create():
    insts, _, user, err = resolve_request_context(allow_all=False)
    if err:
        return err
    inst = insts[0]

    data = request.json or {}
    item_name = data.get("item_name", "").strip()
    category = data.get("category", "General").strip()
    quantity = int(data.get("quantity", 1))
    urgency = data.get("urgency", "Normal")
    reason = data.get("reason", "").strip()
    staff_name = data.get("staff_name") or (user['full_name'] if user else "Staff Member")

    if not item_name or not reason:
        return jsonify({"success": False, "error": "Item Name and Reason are required"}), 400

    conn = get_institute_connection(inst['id'])
    try:
        cur = conn.cursor()
        now_str = time_server.get_current_time_str()
        cur.execute("""
        INSERT INTO item_requests (item_name, category, quantity, urgency, reason, requested_by_staff_name, requested_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (item_name, category, quantity, urgency, reason, staff_name, now_str, now_str))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"success": True, "message": f"Restock request submitted for {inst['name']}"})


@app.route("/api/requests/update-status", methods=["POST"])
def api_requests_update_status():
    insts, _, _, err = resolve_request_context(allow_all=False)
    if err:
        return err
    inst = insts[0]

    data = request.json or {}
    req_id = data.get("id")
    status = data.get("status", "Approved")
    remarks = data.get("admin_remarks", "")

    conn = get_institute_connection(inst['id'])
    try:
        cur = conn.cursor()
        now_str = time_server.get_current_time_str()
        cur.execute("UPDATE item_requests SET status = ?, admin_remarks = ?, updated_at = ? WHERE id = ?", (status, remarks, now_str, req_id))
        conn.commit()
    finally:
        conn.close()
    return jsonify({"success": True, "message": f"Request marked as {status}"})


# ================= FINANCIAL LEDGER & EXPORTS =================

@app.route("/api/transactions", methods=["GET"])
def api_transactions():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    date_filter = request.args.get("date")
    type_filter = request.args.get("type", "ALL")

    results = []
    for inst in insts:
        conn = get_institute_connection(inst['id'])
        try:
            cur = conn.cursor()
            query = """
            SELECT s.id, s.receipt_no, s.sale_type, s.total_amount, s.total_item_value, s.payment_mode,
                   s.staff_name, s.customer_staff_id, s.customer_staff_name, s.department, s.purpose,
                   s.timestamp, s.date_str, s.notes,
                   COALESCE(
                       (SELECT GROUP_CONCAT(si.item_name || ' (x' || si.quantity || ')', ', ') FROM sale_items si WHERE si.sale_id = s.id),
                       s.notes,
                       s.sale_type
                   ) as items_summary,
                   ct.official_staff_name,
                   ct.department as copy_dept,
                   ct.reason,
                   ct.num_copies
            FROM sales s
            LEFT JOIN copy_transactions ct ON ct.sale_id = s.id
            WHERE 1=1
            """
            params = []

            if start_date and end_date:
                query += " AND s.date_str BETWEEN ? AND ?"
                params.extend([start_date, end_date])
            elif date_filter:
                query += " AND s.date_str = ?"
                params.append(date_filter)

            if type_filter != "ALL":
                query += " AND s.sale_type = ?"
                params.append(type_filter)

            query += " ORDER BY s.id DESC"
            cur.execute(query, tuple(params))
            for r in cur.fetchall():
                d = dict(r)
                d['institution_id'] = inst['id']
                d['institution_name'] = inst['name']
                d['institution_code'] = inst['code']
                results.append(d)
        finally:
            conn.close()

    results.sort(key=lambda x: x.get('timestamp') or '', reverse=True)
    limit = request.args.get("limit")
    if limit:
        try:
            results = results[:int(limit)]
        except ValueError:
            pass

    total_rev = sum(float(r['total_amount'] or 0) for r in results)
    return jsonify({"transactions": results, "count": len(results), "total_revenue": round(total_rev, 2)})


@app.route("/api/financial/cash-upi", methods=["GET"])
def api_financial_cash_upi():
    insts, is_all, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()
    preset = request.args.get("preset", "").strip().lower()
    if preset == "all":
        start_date = "2000-01-01"
        end_date = "2099-12-31"
    elif not start_date and not end_date:
        today_str = time_server.get_date_str()
        start_date = today_str
        end_date = today_str
    elif start_date and not end_date:
        end_date = start_date
    elif end_date and not start_date:
        start_date = end_date

    cash_total = 0.0
    upi_total = 0.0
    cash_items_total = 0.0
    cash_copies_total = 0.0
    upi_items_total = 0.0
    upi_copies_total = 0.0
    cash_txs = []
    upi_txs = []
    institute_breakdown = []

    for inst in insts:
        iid = inst['id']
        iname = inst['name']
        icode = inst['code']
        inst_cash = 0.0
        inst_upi = 0.0
        inst_cash_cnt = 0
        inst_upi_cnt = 0

        conn = get_institute_connection(iid)
        try:
            cur = conn.cursor()
            cur.execute("""
            SELECT s.id, s.receipt_no, s.sale_type, s.total_amount, s.payment_mode,
                   s.staff_name, s.timestamp, s.date_str, s.notes,
                   COALESCE(
                       (SELECT GROUP_CONCAT(si.item_name || ' (x' || si.quantity || ')', ', ') FROM sale_items si WHERE si.sale_id = s.id),
                       s.notes,
                       s.sale_type
                   ) as items_summary
            FROM sales s
            WHERE s.payment_mode IN ('Cash', 'UPI')
              AND s.date_str BETWEEN ? AND ?
            ORDER BY s.id DESC
            """, (start_date, end_date))
            for r in cur.fetchall():
                d = dict(r)
                d['institution_id'] = iid
                d['institution_name'] = iname
                d['institution_code'] = icode
                amt = float(d['total_amount'] or 0)
                if d['payment_mode'] == 'UPI':
                    upi_total += amt
                    inst_upi += amt
                    inst_upi_cnt += 1
                    if d['sale_type'] == 'COPY_PAID':
                        upi_copies_total += amt
                    else:
                        upi_items_total += amt
                    upi_txs.append(d)
                else:
                    cash_total += amt
                    inst_cash += amt
                    inst_cash_cnt += 1
                    if d['sale_type'] == 'COPY_PAID':
                        cash_copies_total += amt
                    else:
                        cash_items_total += amt
                    cash_txs.append(d)
        finally:
            conn.close()

        institute_breakdown.append({
            "institution_id": iid,
            "institution_code": icode,
            "institution_name": iname,
            "cash_total": round(inst_cash, 2),
            "cash_count": inst_cash_cnt,
            "upi_total": round(inst_upi, 2),
            "upi_count": inst_upi_cnt,
            "total": round(inst_cash + inst_upi, 2),
        })

    cash_txs.sort(key=lambda x: x.get('timestamp') or '', reverse=True)
    upi_txs.sort(key=lambda x: x.get('timestamp') or '', reverse=True)
    grand_total = cash_total + upi_total
    cash_pct = round((cash_total / grand_total) * 100, 1) if grand_total > 0 else 0.0
    upi_pct = round((upi_total / grand_total) * 100, 1) if grand_total > 0 else 0.0

    return jsonify({
        "success": True,
        "start_date": start_date,
        "end_date": end_date,
        "grand_total": round(grand_total, 2),
        "cash_total": round(cash_total, 2),
        "cash_count": len(cash_txs),
        "cash_items_total": round(cash_items_total, 2),
        "cash_copies_total": round(cash_copies_total, 2),
        "cash_pct": cash_pct,
        "upi_total": round(upi_total, 2),
        "upi_count": len(upi_txs),
        "upi_items_total": round(upi_items_total, 2),
        "upi_copies_total": round(upi_copies_total, 2),
        "upi_pct": upi_pct,
        "is_all_institutes": is_all,
        "institute_breakdown": institute_breakdown,
        "cash_transactions": cash_txs[:150],
        "upi_transactions": upi_txs[:150],
    })


@app.route("/api/transactions/export", methods=["GET"])
def api_transactions_export():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    start_date = request.args.get("start_date", time_server.get_date_str())
    end_date = request.args.get("end_date", time_server.get_date_str())

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sales Report"

    headers = ["Institute", "Receipt No", "Date & Time", "Type", "Items Summary", "Total (₹)", "Payment Mode", "Staff Operator", "Notes"]
    ws.append(headers)

    header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col)
        cell.font = header_font
        cell.fill = header_fill

    for inst in insts:
        conn = get_institute_connection(inst['id'])
        try:
            cur = conn.cursor()
            cur.execute("""
            SELECT s.receipt_no, s.timestamp, s.sale_type, s.total_amount, s.payment_mode, s.staff_name, s.notes,
                   (SELECT GROUP_CONCAT(si.item_name || ' (x' || si.quantity || ')', ', ') FROM sale_items si WHERE si.sale_id = s.id) as items
            FROM sales s
            WHERE s.date_str BETWEEN ? AND ?
            ORDER BY s.id ASC
            """, (start_date, end_date))
            for r in cur.fetchall():
                ws.append([inst['name'], r['receipt_no'], r['timestamp'], r['sale_type'], r['items'] or r['notes'], r['total_amount'], r['payment_mode'], r['staff_name'], r['notes']])
        finally:
            conn.close()

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"crosop_sales_{start_date}_to_{end_date}.xlsx"
    return send_file(buf, download_name=filename, as_attachment=True, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def _build_corporate_pdf(title: str, subtitle: str, kpis: list, headers: list, rows: list, col_widths=None, landscape_mode: bool = True) -> io.BytesIO:
    """Build a crisp Corporate Orange & White PDF report using ReportLab."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.units import mm
    from xml.sax.saxutils import escape

    buf = io.BytesIO()
    page_size = landscape(A4) if landscape_mode else A4
    doc = SimpleDocTemplate(
        buf,
        pagesize=page_size,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )

    styles = getSampleStyleSheet()
    banner_title_st = ParagraphStyle(
        "BannerTitle", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=14, leading=17, textColor=colors.white
    )
    banner_sub_st = ParagraphStyle(
        "BannerSub", parent=styles["Normal"], fontName="Helvetica", fontSize=8.5, leading=11, textColor=colors.HexColor("#FFEDD5")
    )
    th_st = ParagraphStyle(
        "TableHdr", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=colors.white
    )
    td_st = ParagraphStyle(
        "TableCell", parent=styles["Normal"], fontName="Helvetica", fontSize=7.5, leading=9.5, textColor=colors.HexColor("#0F172A")
    )
    kpi_lbl_st = ParagraphStyle(
        "KpiLbl", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=colors.HexColor("#9A3412")
    )
    kpi_val_st = ParagraphStyle(
        "KpiVal", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=colors.HexColor("#0F172A")
    )

    usable_w = page_size[0] - 24 * mm
    story = []

    banner_tbl = Table(
        [[
            Paragraph(f"CROSOP INVENTORY • {escape(title.upper())}", banner_title_st),
            Paragraph(escape(subtitle), banner_sub_st),
        ]],
        colWidths=[usable_w * 0.62, usable_w * 0.38],
    )
    banner_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#C2410C")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(banner_tbl)
    story.append(Spacer(1, 5 * mm))

    if kpis:
        k_cells = [
            Paragraph(f"<b>{escape(str(lbl))}</b><br/>{escape(str(val))}", kpi_val_st)
            for lbl, val in kpis
        ]
        k_tbl = Table([k_cells], colWidths=[usable_w / len(k_cells)] * len(k_cells))
        k_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF7ED")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#FDBA74")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#FED7AA")),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(k_tbl)
        story.append(Spacer(1, 4 * mm))

    tbl_data = [[Paragraph(escape(str(h)), th_st) for h in headers]]
    if rows:
        for r in rows:
            tbl_data.append([Paragraph(escape(str(c if c is not None else "-")), td_st) for c in r])
    else:
        tbl_data.append([Paragraph("No records found for the selected filter.", td_st)] + [Paragraph("", td_st)] * (len(headers) - 1))

    if col_widths and len(col_widths) == len(headers):
        widths = col_widths
    else:
        widths = [usable_w / len(headers)] * len(headers)

    data_tbl = Table(tbl_data, colWidths=widths, repeatRows=1)
    data_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EA580C")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAF9F7")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(data_tbl)
    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        escape(f"Generated on {time_server.get_current_time_str()} • Powered by Crosopide Technologies"),
        kpi_lbl_st,
    ))

    doc.build(story)
    buf.seek(0)
    return buf


@app.route("/api/transactions/export-pdf", methods=["GET"])
def api_transactions_export_pdf():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    start_date = request.args.get("start_date", time_server.get_date_str())
    end_date = request.args.get("end_date", time_server.get_date_str())
    rows = []
    total_rev = 0.0
    for inst in insts:
        conn = get_institute_connection(inst['id'])
        try:
            cur = conn.cursor()
            cur.execute("""
            SELECT s.receipt_no, s.timestamp, s.sale_type, s.total_amount, s.payment_mode, s.staff_name, s.notes,
                   (SELECT GROUP_CONCAT(si.item_name || ' (x' || si.quantity || ')', ', ') FROM sale_items si WHERE si.sale_id = s.id) as items
            FROM sales s
            WHERE s.date_str BETWEEN ? AND ?
            ORDER BY s.id DESC
            """, (start_date, end_date))
            for r in cur.fetchall():
                amt = float(r['total_amount'] or 0)
                total_rev += amt
                rows.append([
                    inst['code'],
                    r['receipt_no'],
                    r['timestamp'],
                    r['sale_type'],
                    r['items'] or r['notes'] or '-',
                    f"Rs.{amt:.2f}",
                    r['payment_mode'],
                    r['staff_name'],
                ])
        finally:
            conn.close()

    scope_lbl = "All Institutes" if len(insts) != 1 else insts[0]['name']
    pdf_buf = _build_corporate_pdf(
        title="Sales & Financial Ledger Report",
        subtitle=f"{scope_lbl} | {start_date} to {end_date}",
        kpis=[
            ("Total Transactions", len(rows)),
            ("Total Revenue", f"Rs.{total_rev:.2f}"),
            ("Scope", scope_lbl),
        ],
        headers=["Inst", "Receipt No", "Date & Time", "Type", "Items / Notes", "Amount", "Payment", "Operator"],
        rows=rows,
    )
    return send_file(pdf_buf, download_name=f"crosop_sales_{start_date}_to_{end_date}.pdf", as_attachment=True, mimetype="application/pdf")


@app.route("/api/financial/cash-upi/export", methods=["GET"])
def api_cash_upi_export_excel():
    resp = api_financial_cash_upi()
    if isinstance(resp, tuple):
        return resp
    d = resp.get_json()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Cash vs UPI Summary"
    h_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    ws.append(["Metric", "Cash Drawer", "UPI / QR", "Combined Total"])
    for col in range(1, 5):
        c = ws.cell(row=1, column=col)
        c.font = h_font
        c.fill = PatternFill(start_color="EA580C", end_color="EA580C", fill_type="solid")
    ws.append(["Total Amount (Rs.)", d['cash_total'], d['upi_total'], d['grand_total']])
    ws.append(["Share (%)", f"{d['cash_pct']}%", f"{d['upi_pct']}%", "100%"])
    ws.append(["Bill Count", d['cash_count'], d['upi_count'], d['cash_count'] + d['upi_count']])
    ws.append(["Store Item Sales (Rs.)", d['cash_items_total'], d['upi_items_total'], round(d['cash_items_total'] + d['upi_items_total'], 2)])
    ws.append(["Paid Copies (Rs.)", d['cash_copies_total'], d['upi_copies_total'], round(d['cash_copies_total'] + d['upi_copies_total'], 2)])

    for sheet_name, list_key, color_hex in [
        ("Cash Bills", "cash_transactions", "15803D"),
        ("UPI Bills", "upi_transactions", "C2410C"),
    ]:
        s_ws = wb.create_sheet(title=sheet_name)
        s_ws.append(["Institute", "Receipt No", "Date & Time", "Type", "Items / Notes", "Amount (Rs.)", "Operator"])
        for col in range(1, 8):
            c = s_ws.cell(row=1, column=col)
            c.font = h_font
            c.fill = PatternFill(start_color=color_hex, end_color=color_hex, fill_type="solid")
        for t in d.get(list_key, []):
            s_ws.append([t.get('institution_name', ''), t.get('receipt_no', ''), t.get('timestamp', ''), t.get('sale_type', ''), t.get('items_summary', ''), t.get('total_amount', 0), t.get('staff_name', '')])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, download_name=f"crosop_cash_vs_upi_{d['start_date']}_to_{d['end_date']}.xlsx", as_attachment=True, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/api/financial/cash-upi/export-pdf", methods=["GET"])
def api_cash_upi_export_pdf():
    resp = api_financial_cash_upi()
    if isinstance(resp, tuple):
        return resp
    d = resp.get_json()

    rows = []
    for t in d.get("cash_transactions", []) + d.get("upi_transactions", []):
        rows.append([
            "CASH" if t.get("payment_mode") == "Cash" else "UPI",
            t.get("institution_code", ""),
            t.get("receipt_no", ""),
            t.get("timestamp", ""),
            t.get("items_summary", ""),
            f"Rs.{float(t.get('total_amount') or 0):.2f}",
            t.get("staff_name", ""),
        ])
    rows.sort(key=lambda r: r[3], reverse=True)

    pdf_buf = _build_corporate_pdf(
        title="Cash vs UPI Reconciliation Report",
        subtitle=f"{d['start_date']} to {d['end_date']}",
        kpis=[
            ("Cash Total", f"Rs.{d['cash_total']:.2f} ({d['cash_pct']}%)"),
            ("UPI Total", f"Rs.{d['upi_total']:.2f} ({d['upi_pct']}%)"),
            ("Total Paid", f"Rs.{d['grand_total']:.2f}"),
            ("Bills (Cash / UPI)", f"{d['cash_count']} / {d['upi_count']}"),
        ],
        headers=["Mode", "Inst", "Receipt No", "Date & Time", "Items / Notes", "Amount", "Operator"],
        rows=rows,
    )
    return send_file(pdf_buf, download_name=f"crosop_cash_vs_upi_{d['start_date']}_to_{d['end_date']}.pdf", as_attachment=True, mimetype="application/pdf")


@app.route("/api/staff-usage/export-pdf", methods=["GET"])
def api_staff_usage_export_pdf():
    resp = api_staff_usage()
    if isinstance(resp, tuple):
        return resp
    d = resp.get_json()
    sum_d = d.get("summary", {})
    rows = []
    for st in d.get("staff_list", []):
        items_str = ", ".join(f"{it['item_name']} (x{it['quantity']})" for it in st.get("items_breakdown", [])) or "-"
        hist_str = " | ".join(f"{a['date']} {a['receipt_no']}: {a['summary']} ({a['purpose']})" for a in st.get("activity", [])[:8])
        rows.append([
            st.get("staff_id", ""),
            st.get("staff_name", ""),
            st.get("staff_phone", "") or "-",
            st.get("department", ""),
            f"{st.get('total_items_count', 0)} units / Rs.{st.get('total_items_value', 0):.2f}",
            f"{st.get('total_copies_sheets', 0)} sheets",
            items_str,
            hist_str or "-",
        ])

    pdf_buf = _build_corporate_pdf(
        title="Staff Official Free Purchase & Copy History",
        subtitle=f"{d['start_date']} to {d['end_date']}",
        kpis=[
            ("Staff Beneficiaries", sum_d.get("total_staff_count", 0)),
            ("Items Catalog Value", f"Rs.{sum_d.get('grand_total_items_value', 0):.2f}"),
            ("Total Units", sum_d.get("grand_total_items_count", 0)),
            ("Official Copies", f"{sum_d.get('grand_total_copies_sheets', 0)} sheets"),
        ],
        headers=["Staff ID", "Staff Name", "Phone", "Dept", "Items & Value", "Free Copies", "Items Breakdown", "Visit History"],
        rows=rows,
    )
    return send_file(pdf_buf, download_name=f"crosop_staff_history_{d['start_date']}_to_{d['end_date']}.pdf", as_attachment=True, mimetype="application/pdf")


@app.route("/api/paper-audit/export-pdf", methods=["GET"])
@app.route("/api/paper/audit/export-pdf", methods=["GET"])
def api_paper_audit_export_pdf():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    date_filter = request.args.get("date", time_server.get_date_str())
    rows = []
    paid_sheets = 0
    off_sheets = 0
    for inst in insts:
        iconn = get_institute_connection(inst['id'])
        try:
            cur = iconn.cursor()
            cur.execute("""
            SELECT timestamp, copy_type, num_copies, official_staff_name, department, reason, total_amount, payment_mode, operator_staff_name
            FROM copy_transactions
            WHERE (? = 'ALL' OR date_str = ?)
            ORDER BY id DESC
            """, (date_filter, date_filter))
            for r in cur.fetchall():
                n = int(r['num_copies'] or 0)
                if r['copy_type'] == 'OFFICIAL':
                    off_sheets += n
                else:
                    paid_sheets += n
                rows.append([
                    inst['code'],
                    "OFFICIAL FREE" if r['copy_type'] == 'OFFICIAL' else "PAID",
                    str(n),
                    r['official_staff_name'] or 'Paid Walk-in',
                    r['department'] or '-',
                    r['reason'] or 'Personal copy',
                    f"Rs.{float(r['total_amount'] or 0):.2f}",
                    r['payment_mode'],
                    r['timestamp'],
                ])
        finally:
            iconn.close()

    pdf_buf = _build_corporate_pdf(
        title="Photocopy & Anti-Paper Loss Audit",
        subtitle=f"Date: {date_filter}",
        kpis=[
            ("Paid Copies", f"{paid_sheets} sheets"),
            ("Official Free", f"{off_sheets} sheets"),
            ("Total Sheets", f"{paid_sheets + off_sheets} sheets"),
        ],
        headers=["Inst", "Type", "Sheets", "Beneficiary", "Dept", "Reason", "Amount", "Payment", "Timestamp"],
        rows=rows,
    )
    return send_file(pdf_buf, download_name=f"crosop_photocopy_audit_{date_filter}.pdf", as_attachment=True, mimetype="application/pdf")


@app.route("/api/inventory/export-pdf", methods=["GET"])
def api_inventory_export_pdf():
    insts, _, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    rows = []
    total_stock_val = 0.0
    low_or_out = 0
    for inst in insts:
        conn = get_institute_connection(inst['id'])
        try:
            cur = conn.cursor()
            cur.execute("SELECT item_code, name, category, unit_price, cost_price, stock_quantity, min_alert_stock, unit FROM inventory ORDER BY name ASC")
            for r in cur.fetchall():
                stk = int(r['stock_quantity'] or 0)
                price = float(r['unit_price'] or 0)
                total_stock_val += max(0, stk) * price
                status = "Out of Stock" if stk <= 0 else ("Low Stock" if stk <= r['min_alert_stock'] else "In Stock")
                if stk <= r['min_alert_stock']:
                    low_or_out += 1
                rows.append([
                    inst['code'],
                    r['item_code'],
                    r['name'],
                    r['category'],
                    f"Rs.{price:.2f}",
                    f"Rs.{float(r['cost_price'] or 0):.2f}",
                    f"{stk} {r['unit']}",
                    status,
                ])
        finally:
            conn.close()

    pdf_buf = _build_corporate_pdf(
        title="Inventory Stock & Valuation Catalog",
        subtitle=f"Date: {time_server.get_date_str()}",
        kpis=[
            ("Total Items", len(rows)),
            ("Low / Out of Stock", low_or_out),
            ("Catalog Stock Value", f"Rs.{total_stock_val:.2f}"),
        ],
        headers=["Inst", "Code", "Item Name", "Category", "Selling Price", "Cost Price", "Stock", "Status"],
        rows=rows,
    )
    return send_file(pdf_buf, download_name=f"crosop_inventory_catalog_{time_server.get_date_str()}.pdf", as_attachment=True, mimetype="application/pdf")


# ================= DEDICATED ADMIN PANEL APIS (ORGS, INSTITUTES, STAFF ASSIGNMENT, CONFIG) =================

@app.route("/api/admin/organizations", methods=["GET"])
def api_admin_organizations():
    _, err = require_admin_user()
    if err:
        return err

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
        SELECT o.id, o.code, o.name, o.description, o.created_at, o.is_active,
               (SELECT COUNT(*) FROM institutions i WHERE i.organization_id = o.id) as institute_count,
               (SELECT COUNT(*) FROM users u WHERE u.organization_id = o.id AND u.role = 'staff') as staff_count
        FROM organizations o
        ORDER BY o.id ASC
        """)
        orgs = [dict(r) for r in cur.fetchall()]
        return jsonify({"success": True, "organizations": orgs})
    finally:
        conn.close()


@app.route("/api/admin/organizations/save", methods=["POST"])
def api_admin_organizations_save():
    _, err = require_admin_user()
    if err:
        return err

    data = request.json or {}
    org_id = _parse_optional_int(data.get("id"))
    code = (data.get("code") or "").strip().upper()
    name = (data.get("name") or "").strip()
    description = (data.get("description") or "").strip()

    if not name:
        return jsonify({"success": False, "error": "Organization Name is required"}), 400

    conn = get_connection()
    try:
        cur = conn.cursor()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if org_id:
            cur.execute("UPDATE organizations SET code = ?, name = ?, description = ? WHERE id = ?",
                        (code or f"ORG-{org_id:02d}", name, description, org_id))
            if org_id == 1:
                cur.execute("INSERT OR REPLACE INTO system_config (key, value) VALUES ('organization_name', ?)", (name,))
        else:
            if not code:
                cur.execute("SELECT COUNT(*) as c FROM organizations")
                code = f"ORG-{cur.fetchone()['c']+1:02d}"
            cur.execute("SELECT id FROM organizations WHERE code = ?", (code,))
            if cur.fetchone():
                return jsonify({"success": False, "error": f"Organization code '{code}' already exists"}), 400
            cur.execute("""
            INSERT INTO organizations (code, name, description, created_at, is_active)
            VALUES (?, ?, ?, ?, 1)
            """, (code, name, description, now_str))
            org_id = cur.lastrowid
        conn.commit()
        return jsonify({"success": True, "id": org_id, "message": f"Organization '{name}' saved successfully"})
    finally:
        conn.close()


@app.route("/api/admin/organizations/toggle", methods=["POST"])
def api_admin_organizations_toggle():
    _, err = require_admin_user()
    if err:
        return err

    data = request.json or {}
    org_id = _parse_optional_int(data.get("id"))
    if not org_id:
        return jsonify({"success": False, "error": "Organization ID required"}), 400

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT is_active FROM organizations WHERE id = ?", (org_id,))
        row = cur.fetchone()
        if not row:
            return jsonify({"success": False, "error": "Organization not found"}), 404
        new_state = 0 if row['is_active'] else 1
        cur.execute("UPDATE organizations SET is_active = ? WHERE id = ?", (new_state, org_id))
        conn.commit()
        return jsonify({"success": True, "is_active": new_state})
    finally:
        conn.close()


@app.route("/api/institutions", methods=["GET"])
def api_institutions():
    org_id = _parse_optional_int(request.args.get("organization_id"))
    include_inactive = request.args.get("include_inactive") == "1"

    conn = get_connection()
    try:
        cur = conn.cursor()
        query = """
        SELECT i.id, i.organization_id, i.code, i.name, i.db_filename, i.contact_person, i.phone, i.created_at, i.is_active,
               COALESCE(o.name, '') as organization_name, COALESCE(o.code, '') as organization_code,
               (SELECT COUNT(*) FROM users u WHERE u.institution_id = i.id AND u.is_active = 1) as staff_count
        FROM institutions i
        LEFT JOIN organizations o ON i.organization_id = o.id
        WHERE 1=1
        """
        params = []
        if not include_inactive:
            query += " AND i.is_active = 1"
        if org_id is not None:
            query += " AND i.organization_id = ?"
            params.append(org_id)
        query += " ORDER BY i.id ASC"
        cur.execute(query, tuple(params))
        institutions = [dict(r) for r in cur.fetchall()]
        org_name = get_config("organization_name", "CHMM Group of Institutions")
        return jsonify({
            "success": True,
            "organization_name": org_name,
            "institutions": institutions
        })
    finally:
        conn.close()


@app.route("/api/institutions/save", methods=["POST"])
def api_institutions_save():
    _, err = require_admin_user()
    if err:
        return err

    data = request.json or {}
    inst_id = _parse_optional_int(data.get("id"))
    org_id = _parse_optional_int(data.get("organization_id")) or 1
    code = (data.get("code") or "").strip().upper()
    name = (data.get("name") or "").strip()
    contact_person = (data.get("contact_person") or "").strip()
    phone = (data.get("phone") or "").strip()

    if not name:
        return jsonify({"success": False, "error": "Institution Name is required"}), 400

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM organizations WHERE id = ?", (org_id,))
        if not cur.fetchone():
            return jsonify({"success": False, "error": f"Parent organization #{org_id} not found"}), 400

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if inst_id:
            cur.execute("""
            UPDATE institutions SET organization_id = ?, code = ?, name = ?, contact_person = ?, phone = ?
            WHERE id = ?
            """, (org_id, code, name, contact_person, phone, inst_id))
            conn.commit()
            init_institute_db(inst_id, inst_name=name, contact_person=contact_person, phone=phone)
            set_institute_config(inst_id, "college_name", name)
            if contact_person:
                set_institute_config(inst_id, "store_keeper_name", contact_person)
            if phone:
                set_institute_config(inst_id, "store_keeper_phone", phone)
        else:
            if not code:
                cur.execute("SELECT COUNT(*) as c FROM institutions")
                code = f"INST-{cur.fetchone()['c']+1:02d}"
            cur.execute("SELECT id FROM institutions WHERE code = ?", (code,))
            if cur.fetchone():
                return jsonify({"success": False, "error": f"Institution code '{code}' already exists"}), 400

            cur.execute("""
            INSERT INTO institutions (organization_id, code, name, db_filename, contact_person, phone, created_at, is_active)
            VALUES (?, ?, ?, '', ?, ?, ?, 1)
            """, (org_id, code, name, contact_person, phone, now_str))
            inst_id = cur.lastrowid
            db_fn = f"inst_{inst_id}.db"
            cur.execute("UPDATE institutions SET db_filename = ? WHERE id = ?", (db_fn, inst_id))
            conn.commit()

            # Immediately initialize its own separate isolated SQLite database
            init_institute_db(inst_id, inst_name=name, contact_person=contact_person, phone=phone)

        return jsonify({
            "success": True,
            "id": inst_id,
            "db_filename": f"inst_{inst_id}.db",
            "message": f"Institute '{name}' saved with dedicated database inst_{inst_id}.db"
        })
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        conn.close()


@app.route("/api/institutions/toggle", methods=["POST"])
def api_institutions_toggle():
    _, err = require_admin_user()
    if err:
        return err

    data = request.json or {}
    inst_id = _parse_optional_int(data.get("id"))
    if not inst_id:
        return jsonify({"success": False, "error": "Institution ID required"}), 400

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT is_active FROM institutions WHERE id = ?", (inst_id,))
        row = cur.fetchone()
        if not row:
            return jsonify({"success": False, "error": "Institute not found"}), 404
        new_state = 0 if row['is_active'] else 1
        cur.execute("UPDATE institutions SET is_active = ? WHERE id = ?", (new_state, inst_id))
        conn.commit()
        return jsonify({"success": True, "is_active": new_state})
    finally:
        conn.close()


@app.route("/api/admin/users", methods=["GET"])
def api_admin_users():
    _, err = require_admin_user()
    if err:
        return err

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
        SELECT u.id, u.username, u.full_name, u.role, u.phone, u.is_active, u.created_at,
               COALESCE(i.organization_id, u.organization_id) as organization_id,
               o.name as organization_name,
               u.institution_id,
               i.name as institution_name,
               i.code as institution_code,
               i.db_filename as institution_db_filename
        FROM users u
        LEFT JOIN institutions i ON u.institution_id = i.id
        LEFT JOIN organizations o ON COALESCE(i.organization_id, u.organization_id) = o.id
        ORDER BY u.id ASC
        """)
        users = [dict(r) for r in cur.fetchall()]
        return jsonify({"users": users})
    finally:
        conn.close()


@app.route("/api/admin/users/create", methods=["POST"])
def api_admin_users_create():
    _, err = require_admin_user()
    if err:
        return err

    data = request.json or {}
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()
    full_name = data.get("full_name", "").strip()
    role = data.get("role", "staff").strip().lower()
    phone = data.get("phone", "").strip()
    inst_id = _parse_optional_int(data.get("institution_id"))
    org_id = _parse_optional_int(data.get("organization_id"))

    if not username or not password or not full_name:
        return jsonify({"success": False, "error": "Username, Password, and Full Name are required"}), 400
    if role not in ("staff", "admin", "chairman"):
        return jsonify({"success": False, "error": "Role must be 'staff', 'chairman', or 'admin'"}), 400
    if role == "staff" and not inst_id:
        return jsonify({"success": False, "error": "Please assign an Institute for this staff member"}), 400
    if role != "staff":
        inst_id = None

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id FROM users WHERE username = ?", (username,))
        if cur.fetchone():
            return jsonify({"success": False, "error": f"Username '{username}' is already taken"}), 400

        if inst_id:
            cur.execute("SELECT id, organization_id FROM institutions WHERE id = ?", (inst_id,))
            irow = cur.fetchone()
            if not irow:
                return jsonify({"success": False, "error": f"Assigned institute #{inst_id} not found"}), 400
            org_id = irow['organization_id']

        pwd_hash = hash_password(password)
        now_str = time_server.get_current_time_str()
        cur.execute("""
        INSERT INTO users (username, password_hash, full_name, role, organization_id, institution_id, phone, created_at, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
        """, (username, pwd_hash, full_name, role, org_id, inst_id, phone, now_str))
        conn.commit()

        # Sync assigned staff keeper info into institute DB if institute has no keeper phone yet
        if role == "staff" and inst_id and phone:
            cur_k_phone = (get_institute_config(inst_id, "store_keeper_phone", "") or "").strip()
            if not cur_k_phone or cur_k_phone == "+91 9876543210":
                set_institute_config(inst_id, "store_keeper_name", full_name)
                set_institute_config(inst_id, "store_keeper_phone", phone)
    finally:
        conn.close()
    return jsonify({"success": True, "message": f"User '{username}' created and assigned successfully"})


@app.route("/api/admin/users/update", methods=["POST"])
def api_admin_users_update():
    """Update user details and assign/reassign staff to an organization & institute."""
    _, err = require_admin_user()
    if err:
        return err

    data = request.json or {}
    user_id = _parse_optional_int(data.get("id"))
    if not user_id:
        return jsonify({"success": False, "error": "User ID required"}), 400

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        u = cur.fetchone()
        if not u:
            return jsonify({"success": False, "error": "User not found"}), 404

        full_name = (data.get("full_name") or u['full_name']).strip()
        phone = data.get("phone") if data.get("phone") is not None else (u['phone'] or "")
        role = (data.get("role") or u['role']).strip().lower()
        if u['username'] == 'admin':
            role = 'admin'
        if role not in ("staff", "admin", "chairman"):
            return jsonify({"success": False, "error": "Role must be 'staff', 'chairman', or 'admin'"}), 400

        inst_id = _parse_optional_int(data.get("institution_id")) if "institution_id" in data else u['institution_id']
        org_id = _parse_optional_int(data.get("organization_id")) if "organization_id" in data else u['organization_id']

        if role == "staff" and not inst_id:
            return jsonify({"success": False, "error": "Staff user must be assigned to an Institute"}), 400

        if inst_id and role == "staff":
            cur.execute("SELECT id, organization_id FROM institutions WHERE id = ?", (inst_id,))
            irow = cur.fetchone()
            if not irow:
                return jsonify({"success": False, "error": f"Institute #{inst_id} not found"}), 400
            org_id = irow['organization_id']
        elif role in ("admin", "chairman"):
            inst_id = None

        cur.execute("""
        UPDATE users SET full_name = ?, phone = ?, role = ?, organization_id = ?, institution_id = ?
        WHERE id = ?
        """, (full_name, phone.strip(), role, org_id, inst_id, user_id))

        new_pwd = (data.get("new_password") or "").strip()
        if new_pwd:
            if len(new_pwd) < 4:
                return jsonify({"success": False, "error": "Password must be at least 4 characters"}), 400
            cur.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new_pwd), user_id))

        conn.commit()

        # Sync assigned staff keeper info into institute DB if staff has phone and institute has blank/placeholder
        if role == "staff" and inst_id and phone.strip():
            cur_k_phone = (get_institute_config(inst_id, "store_keeper_phone", "") or "").strip()
            if not cur_k_phone or cur_k_phone == "+91 9876543210":
                set_institute_config(inst_id, "store_keeper_name", full_name)
                set_institute_config(inst_id, "store_keeper_phone", phone.strip())

        return jsonify({"success": True, "message": f"User '{u['username']}' updated successfully"})
    finally:
        conn.close()


@app.route("/api/admin/users/toggle", methods=["POST"])
def api_admin_users_toggle():
    _, err = require_admin_user()
    if err:
        return err

    data = request.json or {}
    user_id = _parse_optional_int(data.get("id"))
    if not user_id:
        return jsonify({"success": False, "error": "User ID required"}), 400

    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT username, is_active FROM users WHERE id = ?", (user_id,))
        u = cur.fetchone()
        if not u:
            return jsonify({"success": False, "error": "User not found"}), 404
        if u['username'] == 'admin':
            return jsonify({"success": False, "error": "Super admin cannot be deactivated"}), 400

        new_state = 0 if u['is_active'] else 1
        cur.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_state, user_id))
        conn.commit()
        return jsonify({"success": True, "is_active": new_state})
    finally:
        conn.close()


@app.route("/api/admin/config", methods=["GET", "POST"])
def api_admin_config():
    inst_id = _parse_optional_int(request.args.get("institution_id") or (request.get_json(silent=True) or {}).get("institution_id"))

    if request.method == "POST":
        _, err = require_admin_user()
        if err:
            return err
        data = request.json or {}
        if inst_id:
            for k in ("cost_per_copy", "paper_cost_sheet", "paper_stock_sheets", "store_keeper_name", "store_keeper_phone", "college_name"):
                if k in data and data[k] is not None:
                    set_institute_config(inst_id, k, str(data[k]))
            return jsonify({"success": True, "message": f"Configuration updated for Institute #{inst_id}"})
        else:
            for k, v in data.items():
                if k != "institution_id":
                    set_config(k, str(v))
            return jsonify({"success": True, "message": "Global configuration updated"})
    else:
        if inst_id:
            inst = get_institution_by_id(inst_id)
            return jsonify({
                "institution_id": inst_id,
                "cost_per_copy": float(get_institute_config(inst_id, "cost_per_copy", "1.50")),
                "paper_cost_sheet": float(get_institute_config(inst_id, "paper_cost_sheet", "0.50")),
                "paper_stock_sheets": int(get_institute_config(inst_id, "paper_stock_sheets", "5000")),
                "store_keeper_name": get_institute_config(inst_id, "store_keeper_name", inst['contact_person'] if inst else "Senior Store Keeper"),
                "store_keeper_phone": get_institute_config(inst_id, "store_keeper_phone", inst['phone'] if inst else "+91 9876543210"),
                "college_name": get_institute_config(inst_id, "college_name", inst['name'] if inst else "Crosop College Central Store"),
                "organization_name": inst['organization_name'] if inst else get_config("organization_name", "CHMM Group of Institutions"),
                "server_port": int(get_config("server_port", "5050"))
            })
        return jsonify({
            "cost_per_copy": float(get_config("cost_per_copy", "1.50")),
            "paper_cost_sheet": float(get_config("paper_cost_sheet", "0.50")),
            "paper_stock_sheets": int(get_config("paper_stock_sheets", "5000")),
            "organization_name": get_config("organization_name", "CHMM Group of Institutions"),
            "store_keeper_name": get_config("store_keeper_name", "Senior Store Keeper"),
            "store_keeper_phone": get_config("store_keeper_phone", "+91 9876543210"),
            "college_name": get_config("college_name", "Crosop College Central Store"),
            "server_port": int(get_config("server_port", "5050"))
        })


@app.route("/api/admin/backup/config", methods=["GET", "POST"])
def api_admin_backup_config():
    _, err = require_admin_user()
    if err:
        return err

    if request.method == "POST":
        data = request.json or {}
        enabled = bool(data.get("enabled", False))
        folder_path = (data.get("folder_path") or "").strip()
        try:
            interval_sec = max(1, int(data.get("interval_seconds", 1)))
        except Exception:
            interval_sec = 1

        ok, msg = backup_manager.save_config(enabled, folder_path, interval_sec)
        state = backup_manager.get_config_and_status()
        if not ok:
            return jsonify({"success": False, "error": msg, **state}), 400
        return jsonify({"success": True, "message": msg, **state})

    state = backup_manager.get_config_and_status()
    return jsonify({"success": True, **state})


@app.route("/api/admin/backup/run-now", methods=["POST"])
def api_admin_backup_run_now():
    _, err = require_admin_user()
    if err:
        return err

    data = request.get_json(silent=True) or {}
    folder_override = (data.get("folder_path") or "").strip()
    if folder_override and not backup_manager.get_config_and_status().get("folder_path"):
        ok_save, save_msg = backup_manager.save_config(False, folder_override, 1)
        if not ok_save:
            return jsonify({"success": False, "error": save_msg}), 400

    ok, msg = backup_manager.run_once(force=True)
    state = backup_manager.get_config_and_status()
    if not ok:
        return jsonify({"success": False, "error": msg, **state}), 400
    return jsonify({"success": True, "message": msg, **state})


@app.route("/api/admin/backup/browse-folder", methods=["POST"])
def api_admin_backup_browse_folder():
    _, err = require_admin_user()
    if err:
        return err

    data = request.get_json(silent=True) or {}
    initial_dir = (data.get("initial_dir") or backup_manager.get_config_and_status().get("folder_path") or "").strip()
    ok, selected, b_err = browse_computer_folder(initial_dir)
    if not ok:
        return jsonify({"success": False, "error": b_err}), 500
    if not selected:
        return jsonify({"success": True, "cancelled": True, "folder_path": ""})
    return jsonify({"success": True, "cancelled": False, "folder_path": selected})


# ================= MULTI-INSTITUTE PROFIT & LOSS IQ APIS =================

def _compute_institute_profit_metrics(inst: dict, start_date: str, end_date: str) -> dict:
    iid = inst['id']
    iconn = get_institute_connection(iid)
    try:
        cur = iconn.cursor()
        cur.execute("SELECT value FROM system_config WHERE key = 'paper_cost_sheet'")
        pcs_row = cur.fetchone()
        paper_cost_sheet = float(pcs_row['value']) if pcs_row else 0.50

        cur.execute("""
        SELECT COALESCE(SUM(total_amount), 0) as store_revenue, COUNT(id) as total_sales_count
        FROM sales WHERE sale_type = 'ITEM_SALE' AND date_str BETWEEN ? AND ?
        """, (start_date, end_date))
        sr = cur.fetchone()
        store_revenue = float(sr['store_revenue'] or 0)
        sales_count = int(sr['total_sales_count'] or 0)

        cur.execute("""
        SELECT COALESCE(SUM(si.quantity * COALESCE(si.cost_price, 0)), 0) as store_cogs
        FROM sale_items si JOIN sales s ON si.sale_id = s.id
        WHERE s.sale_type = 'ITEM_SALE' AND s.date_str BETWEEN ? AND ?
        """, (start_date, end_date))
        store_cogs = float(cur.fetchone()['store_cogs'] or 0)
        store_profit = round(max(0.0, store_revenue - store_cogs), 2)

        cur.execute("""
        SELECT COALESCE(SUM(num_copies), 0) as paid_copies, COALESCE(SUM(total_amount), 0) as copy_revenue
        FROM copy_transactions WHERE copy_type = 'PAID' AND date_str BETWEEN ? AND ?
        """, (start_date, end_date))
        cr = cur.fetchone()
        paid_copies = int(cr['paid_copies'] or 0)
        copy_revenue = float(cr['copy_revenue'] or 0)
        copy_cost = round(paid_copies * paper_cost_sheet, 2)
        copy_profit = round(max(0.0, copy_revenue - copy_cost), 2)

        cur.execute("""
        SELECT COUNT(id) as staff_issue_count, COALESCE(SUM(total_item_value), 0) as staff_issue_value
        FROM sales WHERE sale_type = 'STAFF_COLLEGE_ISSUE' AND date_str BETWEEN ? AND ?
        """, (start_date, end_date))
        strw = cur.fetchone()
        staff_issue_count = int(strw['staff_issue_count'] or 0)
        staff_issue_value = float(strw['staff_issue_value'] or 0)

        cur.execute("""
        SELECT COALESCE(SUM(num_copies), 0) as official_copies
        FROM copy_transactions WHERE copy_type = 'OFFICIAL' AND date_str BETWEEN ? AND ?
        """, (start_date, end_date))
        official_copies = int(cur.fetchone()['official_copies'] or 0)
        official_copy_cost = round(official_copies * paper_cost_sheet, 2)

        # Daily maps
        cur.execute("""
        SELECT date_str, COALESCE(SUM(CASE WHEN sale_type = 'ITEM_SALE' THEN total_amount ELSE 0 END), 0) as daily_store_rev, COUNT(id) as trans_count
        FROM sales WHERE date_str BETWEEN ? AND ? GROUP BY date_str
        """, (start_date, end_date))
        daily_sales = {r['date_str']: dict(r) for r in cur.fetchall()}

        cur.execute("""
        SELECT s.date_str, COALESCE(SUM(si.quantity * COALESCE(si.cost_price, 0)), 0) as daily_cogs
        FROM sale_items si JOIN sales s ON si.sale_id = s.id
        WHERE s.sale_type = 'ITEM_SALE' AND s.date_str BETWEEN ? AND ? GROUP BY s.date_str
        """, (start_date, end_date))
        daily_cogs = {r['date_str']: float(r['daily_cogs'] or 0) for r in cur.fetchall()}

        cur.execute("""
        SELECT date_str,
               COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN total_amount ELSE 0 END), 0) as daily_copy_rev,
               COALESCE(SUM(CASE WHEN copy_type = 'PAID' THEN num_copies ELSE 0 END), 0) as daily_paid_copies
        FROM copy_transactions WHERE date_str BETWEEN ? AND ? GROUP BY date_str
        """, (start_date, end_date))
        daily_copies = {r['date_str']: dict(r) for r in cur.fetchall()}

        cur.execute("""
        SELECT si.item_name, SUM(si.quantity) as qty_sold, SUM(si.subtotal) as total_revenue,
               SUM(si.quantity * COALESCE(si.cost_price, 0)) as total_cost,
               SUM(si.subtotal - (si.quantity * COALESCE(si.cost_price, 0))) as total_profit
        FROM sale_items si JOIN sales s ON si.sale_id = s.id
        WHERE s.sale_type = 'ITEM_SALE' AND s.date_str BETWEEN ? AND ?
        GROUP BY si.item_name
        """, (start_date, end_date))
        top_items = [dict(r) for r in cur.fetchall()]

        total_rev = round(store_revenue + copy_revenue, 2)
        total_cogs = round(store_cogs + copy_cost, 2)
        total_prof = round(store_profit + copy_profit, 2)

        return {
            "institution_id": iid,
            "code": inst['code'],
            "name": inst['name'],
            "organization_id": inst.get('organization_id'),
            "organization_name": inst.get('organization_name', ''),
            "store_revenue": store_revenue,
            "store_cogs": store_cogs,
            "store_profit": store_profit,
            "copy_revenue": copy_revenue,
            "copy_cost": copy_cost,
            "copy_profit": copy_profit,
            "paid_copies": paid_copies,
            "total_revenue": total_rev,
            "total_cogs": total_cogs,
            "total_net_profit": total_prof,
            "margin_pct": round((total_prof / total_rev * 100) if total_rev > 0 else 0.0, 1),
            "transactions": sales_count + paid_copies,
            "sales_count": sales_count,
            "staff_issue_count": staff_issue_count,
            "staff_issue_value": round(staff_issue_value, 2),
            "official_copies": official_copies,
            "official_copy_cost": official_copy_cost,
            "paper_cost_sheet": paper_cost_sheet,
            "daily_sales": daily_sales,
            "daily_cogs": daily_cogs,
            "daily_copies": daily_copies,
            "top_items": top_items,
        }
    finally:
        iconn.close()


@app.route("/api/financial/profit", methods=["GET"])
def api_financial_profit():
    insts, is_all, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    now_dt = datetime.now()
    if not start_date and not end_date:
        start_date = (now_dt - timedelta(days=30)).strftime("%Y-%m-%d")
        end_date = now_dt.strftime("%Y-%m-%d")
    elif start_date and not end_date:
        end_date = start_date
    elif end_date and not start_date:
        start_date = end_date

    per_inst = [_compute_institute_profit_metrics(inst, start_date, end_date) for inst in insts]

    store_revenue = round(sum(m['store_revenue'] for m in per_inst), 2)
    store_cogs = round(sum(m['store_cogs'] for m in per_inst), 2)
    store_profit = round(sum(m['store_profit'] for m in per_inst), 2)
    store_margin_pct = round((store_profit / store_revenue * 100) if store_revenue > 0 else 0.0, 1)

    copy_revenue = round(sum(m['copy_revenue'] for m in per_inst), 2)
    copy_cost = round(sum(m['copy_cost'] for m in per_inst), 2)
    copy_profit = round(sum(m['copy_profit'] for m in per_inst), 2)
    copy_margin_pct = round((copy_profit / copy_revenue * 100) if copy_revenue > 0 else 0.0, 1)

    total_revenue = round(store_revenue + copy_revenue, 2)
    total_cogs = round(store_cogs + copy_cost, 2)
    total_net_profit = round(store_profit + copy_profit, 2)
    overall_margin_pct = round((total_net_profit / total_revenue * 100) if total_revenue > 0 else 0.0, 1)

    staff_issue_value = round(sum(m['staff_issue_value'] for m in per_inst), 2)
    staff_issue_count = sum(m['staff_issue_count'] for m in per_inst)
    official_copies = sum(m['official_copies'] for m in per_inst)
    official_copy_cost = round(sum(m['official_copy_cost'] for m in per_inst), 2)

    # Aggregate daily breakdown across selected institutes
    daily_agg = {}
    for m in per_inst:
        pcs = m['paper_cost_sheet']
        dates = set(m['daily_sales'].keys()) | set(m['daily_copies'].keys())
        for d in dates:
            sr = m['daily_sales'].get(d, {})
            cr = m['daily_copies'].get(d, {})
            d_store_rev = float(sr.get('daily_store_rev', 0.0))
            d_cogs = float(m['daily_cogs'].get(d, 0.0))
            d_store_prof = max(0.0, d_store_rev - d_cogs)
            d_copy_rev = float(cr.get('daily_copy_rev', 0.0))
            d_copy_cost = int(cr.get('daily_paid_copies', 0)) * pcs
            d_copy_prof = max(0.0, d_copy_rev - d_copy_cost)

            agg = daily_agg.setdefault(d, {
                "date": d,
                "store_revenue": 0.0,
                "store_cogs": 0.0,
                "store_profit": 0.0,
                "copy_revenue": 0.0,
                "copy_cost": 0.0,
                "copy_profit": 0.0,
                "total_profit": 0.0,
                "total_revenue": 0.0,
                "transactions": 0,
            })
            agg["store_revenue"] = round(agg["store_revenue"] + d_store_rev, 2)
            agg["store_cogs"] = round(agg["store_cogs"] + d_cogs, 2)
            agg["store_profit"] = round(agg["store_profit"] + d_store_prof, 2)
            agg["copy_revenue"] = round(agg["copy_revenue"] + d_copy_rev, 2)
            agg["copy_cost"] = round(agg["copy_cost"] + d_copy_cost, 2)
            agg["copy_profit"] = round(agg["copy_profit"] + d_copy_prof, 2)
            agg["total_profit"] = round(agg["total_profit"] + d_store_prof + d_copy_prof, 2)
            agg["total_revenue"] = round(agg["total_revenue"] + d_store_rev + d_copy_rev, 2)
            agg["transactions"] += int(sr.get('trans_count', 0))

    daily_breakdown = [daily_agg[d] for d in sorted(daily_agg.keys())]

    # Aggregate top items across selected institutes
    item_agg = {}
    for m in per_inst:
        for it in m['top_items']:
            nm = it['item_name']
            entry = item_agg.setdefault(nm, {"name": nm, "qty": 0, "revenue": 0.0, "cost": 0.0, "profit": 0.0})
            entry["qty"] += int(it['qty_sold'] or 0)
            entry["revenue"] += float(it['total_revenue'] or 0)
            entry["cost"] += float(it['total_cost'] or 0)
            entry["profit"] += float(it['total_profit'] or 0)

    top_items = []
    for entry in sorted(item_agg.values(), key=lambda x: x['profit'], reverse=True)[:8]:
        rev = entry['revenue']
        prof = entry['profit']
        top_items.append({
            "name": entry['name'],
            "qty": entry['qty'],
            "revenue": round(rev, 2),
            "cost": round(entry['cost'], 2),
            "profit": round(prof, 2),
            "margin_pct": round((prof / rev * 100) if rev > 0 else 0.0, 1)
        })

    institute_breakdown = [
        {
            "institution_id": m['institution_id'],
            "code": m['code'],
            "name": m['name'],
            "organization_id": m['organization_id'],
            "organization_name": m['organization_name'],
            "store_revenue": round(m['store_revenue'], 2),
            "copy_revenue": round(m['copy_revenue'], 2),
            "total_revenue": m['total_revenue'],
            "total_cogs": m['total_cogs'],
            "total_net_profit": m['total_net_profit'],
            "margin_pct": m['margin_pct'],
            "sales_count": m['sales_count'],
            "staff_issue_value": m['staff_issue_value'],
        }
        for m in per_inst
    ]

    return jsonify({
        "success": True,
        "date_range": {"start": start_date, "end": end_date},
        "store_revenue": store_revenue,
        "store_cogs": store_cogs,
        "store_profit": store_profit,
        "store_margin_pct": store_margin_pct,
        "copy_revenue": copy_revenue,
        "copy_cost": copy_cost,
        "copy_profit": copy_profit,
        "copy_margin_pct": copy_margin_pct,
        "total_revenue": total_revenue,
        "total_cogs": total_cogs,
        "total_net_profit": total_net_profit,
        "overall_margin_pct": overall_margin_pct,
        "staff_issue_value": staff_issue_value,
        "staff_issue_count": staff_issue_count,
        "official_copies": official_copies,
        "official_copy_cost": official_copy_cost,
        "daily_breakdown": daily_breakdown,
        "top_profitable_items": top_items,
        "institute_breakdown": institute_breakdown,
        "institution_id": None if is_all else (insts[0]['id'] if insts else None)
    })


@app.route("/api/audit/loss-intelligence", methods=["GET"])
def api_audit_loss_intelligence():
    insts, is_all, _, err = resolve_request_context(allow_all=True)
    if err:
        return err

    current_db_stock = 0
    official_free_copies = 0
    official_free_copies_cost = 0.0
    paper_rupee_loss = 0.0
    paper_leakage_sheets = 0
    free_reqs_count = 0
    tot_val = 0.0
    top_staff_free_issues = []
    margin_flaws = []

    for inst in insts:
        iid = inst['id']
        iconn = get_institute_connection(iid)
        try:
            cur = iconn.cursor()

            cur.execute("SELECT value FROM system_config WHERE key = 'paper_stock_sheets'")
            srow = cur.fetchone()
            current_db_stock += int(srow['value']) if srow else 5000

            cur.execute("SELECT value FROM system_config WHERE key = 'cost_per_copy'")
            crow = cur.fetchone()
            cost_per_copy = float(crow['value']) if crow else 1.50

            cur.execute("SELECT value FROM system_config WHERE key = 'paper_cost_sheet'")
            prow = cur.fetchone()
            paper_cost_sheet = float(prow['value']) if prow else 0.50

            cur.execute("""
            SELECT COALESCE(SUM(CASE WHEN copy_type = 'OFFICIAL' THEN num_copies ELSE 0 END), 0) as total_official_copies
            FROM copy_transactions
            """)
            off_copies = int(cur.fetchone()['total_official_copies'] or 0)
            official_free_copies += off_copies
            official_free_copies_cost += off_copies * paper_cost_sheet
            shrink = max(0, int(off_copies * 0.05))
            paper_leakage_sheets += shrink
            paper_rupee_loss += shrink * cost_per_copy

            cur.execute("""
            SELECT COALESCE(customer_staff_name, 'Unknown Staff') as staff_name,
                   COALESCE(customer_staff_id, 'N/A') as staff_id,
                   COALESCE(department, 'General') as department,
                   COUNT(id) as requisition_count,
                   COALESCE(SUM(total_item_value), 0) as total_value
            FROM sales WHERE sale_type = 'STAFF_COLLEGE_ISSUE'
            GROUP BY customer_staff_name, customer_staff_id, department
            ORDER BY total_value DESC LIMIT 10
            """)
            for r in cur.fetchall():
                d = dict(r)
                d['institution_name'] = inst['name']
                top_staff_free_issues.append(d)

            cur.execute("SELECT COUNT(id) as cnt, COALESCE(SUM(total_item_value), 0) as val FROM sales WHERE sale_type = 'STAFF_COLLEGE_ISSUE'")
            fr = cur.fetchone()
            free_reqs_count += int(fr['cnt'] or 0)
            tot_val += float(fr['val'] or 0)

            cur.execute("""
            SELECT id, item_code, name, category, unit_price, cost_price, stock_quantity,
                   (unit_price - COALESCE(cost_price, 0)) as profit_per_unit
            FROM inventory
            WHERE cost_price IS NULL OR cost_price = 0 OR cost_price >= unit_price
            ORDER BY profit_per_unit ASC LIMIT 12
            """)
            for r in cur.fetchall():
                up = float(r['unit_price'])
                cp = float(r['cost_price'] or 0)
                issue = "Selling at Loss / Zero Margin" if cp >= up else "Cost Price Untracked (₹0.00)"
                margin_flaws.append({
                    "id": r['id'],
                    "name": r['name'],
                    "code": r['item_code'],
                    "category": r['category'],
                    "unit_price": up,
                    "cost_price": cp,
                    "stock": r['stock_quantity'],
                    "issue": issue,
                    "institution_name": inst['name']
                })
        finally:
            iconn.close()

    top_staff_free_issues.sort(key=lambda x: x['total_value'], reverse=True)
    top_staff_free_issues = top_staff_free_issues[:10]
    margin_flaws = margin_flaws[:12]

    staff_anomalies = []
    for st in top_staff_free_issues:
        val = float(st['total_value'])
        pct = (val / tot_val * 100) if tot_val > 0 else 0
        if pct > 35 and tot_val > 500:
            staff_anomalies.append({
                "staff_name": st['staff_name'],
                "department": st['department'],
                "percentage": round(pct, 1),
                "value": round(val, 2),
                "message": f"High Requisition Concentration: {st['staff_name']} accounts for {round(pct, 1)}% (₹{round(val, 2)}) of total institutional free issues."
            })

    risk_points = 0
    recommendations = []

    if len(margin_flaws) > 0:
        loss_items_cnt = sum(1 for m in margin_flaws if "Loss" in m['issue'])
        if loss_items_cnt > 0:
            risk_points += 35
            recommendations.append(f"Price Bleed Detected: {loss_items_cnt} inventory product(s) are priced at or below purchase cost. Adjust selling prices immediately.")
        untracked_cnt = sum(1 for m in margin_flaws if "Untracked" in m['issue'])
        if untracked_cnt > 0:
            risk_points += 15
            recommendations.append(f"Untracked Margins: {untracked_cnt} product(s) have ₹0 cost price. Enter supplier cost to enable accurate profit calculation.")

    if staff_anomalies:
        risk_points += 25
        for a in staff_anomalies:
            recommendations.append(a['message'])
    elif tot_val > 5000:
        risk_points += 15
        recommendations.append(f"High Free Requisitions: Total ₹{round(tot_val, 2)} issued free to college staff. Ensure monthly HOD counter-signatures.")

    if current_db_stock < 500:
        risk_points += 15
        recommendations.append(f"Photocopy Paper Depleted: Only {current_db_stock} sheets left. Reorder fresh reams to prevent store counter stoppage.")

    if not recommendations:
        recommendations.append("Healthy Store Operations: Profit margins, paper stock, and staff requisitions are balanced within normal parameters.")

    risk_score = min(100, risk_points)
    if risk_score <= 20:
        iq_status, iq_color = "HEALTHY & SECURE", "#10b981"
    elif risk_score <= 50:
        iq_status, iq_color = "MODERATE REQUISITION ATTENTION", "#f59e0b"
    else:
        iq_status, iq_color = "CRITICAL LEAKAGE DETECTED", "#ef4444"

    return jsonify({
        "success": True,
        "iq_status": iq_status,
        "iq_color": iq_color,
        "iq_risk_score": risk_score,
        "paper_stock_remaining": current_db_stock,
        "paper_shrinkage_sheets": paper_leakage_sheets,
        "estimated_paper_loss_rupees": round(paper_rupee_loss, 2),
        "free_requisitions_total_value": round(tot_val, 2),
        "free_requisitions_count": free_reqs_count,
        "official_free_copies": official_free_copies,
        "official_free_copies_cost": round(official_free_copies_cost, 2),
        "top_staff_beneficiaries": top_staff_free_issues,
        "staff_anomalies": staff_anomalies,
        "margin_flaws_count": len(margin_flaws),
        "margin_flaws": margin_flaws,
        "actionable_recommendations": recommendations,
        "institution_id": None if is_all else (insts[0]['id'] if insts else None)
    })


# ================= SERVER RUNNER =================

class EmbeddedServerManager:
    _instance = None

    def __init__(self):
        self.server_thread = None
        self.is_running = False
        self.port = 5050
        self.ip = get_lan_ip()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = EmbeddedServerManager()
        return cls._instance

    def start(self, port=None):
        if self.is_running:
            return
        if port:
            self.port = port
        else:
            try:
                self.port = int(get_config("server_port", 5050))
            except Exception:
                self.port = 5050

        self.ip = get_lan_ip()

        def run_server():
            try:
                from werkzeug.serving import make_server
                self.server = make_server("0.0.0.0", self.port, app, threaded=True)
                self.server.serve_forever()
            except Exception as e:
                print(f"Server bind notice: {e}")

        self.server_thread = threading.Thread(target=run_server, daemon=True)
        self.server_thread.start()
        self.is_running = True
        backup_manager.start()

    def stop(self):
        if self.is_running and hasattr(self, 'server'):
            try:
                self.server.shutdown()
            except Exception:
                pass
            self.is_running = False

    def get_server_url(self):
        return f"http://{self.ip}:{self.port}"

    def get_qr_code_data(self):
        return get_qr_code_base64(f"{self.get_server_url()}/detective")


if __name__ == "__main__":
    from .database import init_db
    init_db()
    time_server.sync()
    port = int(get_config("server_port", "5050"))
    print(f"Crosop Inventory API Server running on http://0.0.0.0:{port}")
    app.run(host="0.0.0.0", port=port, debug=False)
