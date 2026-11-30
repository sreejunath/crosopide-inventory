"""
Build script for Crosop Inventory Executable using PyInstaller
Packages into a standalone single-file production Windows application.
"""
import os
import subprocess
import sys
import shutil

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAIN_SCRIPT = os.path.join(BASE_DIR, "src", "main.py")
ICON_FILE = os.path.join(BASE_DIR, "crosop_inventory.ico")
STATIC_SRC = os.path.join(BASE_DIR, "src", "static")
LOGO_JPG = os.path.join(BASE_DIR, "src", "static", "assets", "crosopide_logo.jpg")
LOGO_PNG = os.path.join(BASE_DIR, "src", "static", "assets", "crosopide_logo.png")

def build():
    print("=" * 60)
    print("Building standalone single-file 'crosop inventory.exe'...")
    print("=" * 60)

    # Prepare PyInstaller command
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", "crosop inventory",
        "--icon", ICON_FILE,
        "--add-data", f"{STATIC_SRC};src/static",
        "--add-data", f"{LOGO_JPG};src/static/assets",
        "--add-data", f"{LOGO_PNG};src/static/assets",
        "--add-data", f"{LOGO_JPG};.",
        "--add-data", f"{LOGO_PNG};.",
        "--hidden-import", "flask",
        "--hidden-import", "flask_cors",
        "--hidden-import", "werkzeug",
        "--hidden-import", "werkzeug.serving",
        "--hidden-import", "openpyxl",
        "--hidden-import", "reportlab",
        "--collect-submodules", "reportlab",
        "--hidden-import", "qrcode",
        "--hidden-import", "PIL",
        "--hidden-import", "requests",
        "--hidden-import", "sqlite3",
        "--hidden-import", "PySide6",
        "--hidden-import", "PySide6.QtCore",
        "--hidden-import", "PySide6.QtGui",
        "--hidden-import", "PySide6.QtWidgets",
        "--windowed", # Enterprise GUI window - no cmd prompt
        MAIN_SCRIPT
    ]

    print("Executing command:")
    print(" ".join(cmd))
    res = subprocess.run(cmd, cwd=BASE_DIR)

    if res.returncode == 0:
        dist_exe = os.path.join(BASE_DIR, "dist", "crosop inventory.exe")
        target_local = os.path.join(BASE_DIR, "crosop inventory.exe")
        target_desktop = os.path.join(os.path.expanduser("~"), "Desktop", "crosop inventory.exe")

        print("\nCopying output executable to target locations...")
        shutil.copy2(dist_exe, target_local)
        print(f" -> Copied to {target_local}")

        try:
            shutil.copy2(dist_exe, target_desktop)
            print(f" -> Copied to {target_desktop}")
        except Exception as e:
            print(f"Desktop copy notice: {e}")

        print("\n" + "=" * 60)
        print("BUILD & DEPLOY SUCCESSFUL!")
        print(f"Single-file executable size: {os.path.getsize(target_local):,} bytes")
        print("=" * 60)
        return True
    else:
        print("\nPyInstaller build failed with exit code:", res.returncode)
        return False

if __name__ == "__main__":
    success = build()
    sys.exit(0 if success else 1)
