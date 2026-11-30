"""
Crosop Inventory - Web Server Runner
Runs the Flask application and serves both the Store Counter App and Detective Mobile App.
"""
import os
import sys
import socket

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from src.database import init_db, get_config
from src.time_sync import time_server
from src.server import app, get_lan_ip
from src.backup_manager import backup_manager


def _is_port_in_use(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.4):
            return True
    except OSError:
        return False


def main():
    init_db()
    time_server.sync()
    port = int(get_config("server_port", "5050"))
    if _is_port_in_use(port):
        print(f"Crosop Inventory Server is already running on port {port}. Skipping duplicate bind.")
        return
    backup_manager.start()
    port = int(get_config("server_port", "5050"))
    lan_ip = get_lan_ip()

    print("=" * 60)
    print("  CROSOP INVENTORY • ENTERPRISE WEB SAAS ENGINE")
    print("  Powered by Crosopide Technologies")
    print("=" * 60)
    print(f"  Store Counter Web App : http://localhost:{port}/")
    print(f"  LAN Access            : http://{lan_ip}:{port}/")
    print(f"  Chairman Detective App: http://{lan_ip}:{port}/detective")
    print("=" * 60)

    from werkzeug.serving import run_simple
    run_simple("0.0.0.0", port, app, threaded=True, use_reloader=False)

if __name__ == "__main__":
    main()

