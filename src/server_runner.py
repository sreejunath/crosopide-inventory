"""
Crosop Inventory - Web Server Runner
Runs the Flask application and serves both the Store Counter App and Detective Mobile App.
"""
import os
import sys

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

def main():
    init_db()
    time_server.sync()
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

