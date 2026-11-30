"""
Crosop Inventory - Real-Time Database Backup Engine
Performs safe atomic SQLite online backups of the Master DB and all
per-institute isolated databases every 1 second into a user-selected folder.
"""
import json
import os
import sqlite3
import subprocess
import threading
import time
from datetime import datetime

from .database import (
    DB_DIR,
    DB_FILE,
    INSTITUTES_DB_DIR,
    get_config,
    set_config,
)

CONFIG_ENABLED_KEY = "auto_backup_enabled"
CONFIG_FOLDER_KEY = "auto_backup_folder"
CONFIG_INTERVAL_KEY = "auto_backup_interval_sec"


def validate_backup_folder(folder_path: str) -> tuple[bool, str]:
    """Ensure the chosen target folder is valid, writable, and not the active DB directory."""
    raw = (folder_path or "").strip()
    if not raw:
        return False, "Please select or enter a valid backup folder path."

    abs_target = os.path.normcase(os.path.abspath(raw))
    abs_db_dir = os.path.normcase(os.path.abspath(DB_DIR))
    abs_inst_dir = os.path.normcase(os.path.abspath(INSTITUTES_DB_DIR))

    if (
        abs_target == abs_db_dir
        or abs_target == abs_inst_dir
        or abs_target.startswith(abs_inst_dir + os.sep)
    ):
        return False, "Backup folder cannot be the active database directory itself."

    try:
        os.makedirs(raw, exist_ok=True)
        probe = os.path.join(raw, ".crosop_write_probe.tmp")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
    except Exception as exc:
        return False, f"Cannot write to folder '{raw}': {exc}"

    return True, os.path.abspath(raw)


def _atomic_sqlite_backup(src_path: str, dst_path: str) -> int:
    """Snapshot a live WAL-mode SQLite file atomically and return backed-up byte size."""
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    tmp_path = os.path.join(os.path.dirname(dst_path), f".tmp_{os.path.basename(dst_path)}")
    src_conn = None
    dst_conn = None
    try:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        src_conn = sqlite3.connect(src_path, timeout=5.0)
        dst_conn = sqlite3.connect(tmp_path, timeout=5.0)
        src_conn.backup(dst_conn)
        dst_conn.commit()
    finally:
        if dst_conn is not None:
            try:
                dst_conn.close()
            except Exception:
                pass
        if src_conn is not None:
            try:
                src_conn.close()
            except Exception:
                pass

    for attempt in range(4):
        try:
            os.replace(tmp_path, dst_path)
            break
        except PermissionError:
            if attempt == 3:
                raise
            time.sleep(0.05)

    return os.path.getsize(dst_path) if os.path.exists(dst_path) else 0


def browse_computer_folder(initial_dir: str = "") -> tuple[bool, str, str]:
    """Open the native Windows Folder Picker on the host PC and return (ok, path_or_empty, error)."""
    if os.name != "nt":
        return False, "", "Native folder picker is only supported on Windows host."

    init_arg = ""
    if initial_dir and os.path.isdir(initial_dir):
        init_arg = initial_dir.replace("'", "''")

    ps_script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$owner = New-Object System.Windows.Forms.Form; "
        "$owner.TopMost = $true; $owner.StartPosition = 'Manual'; $owner.Location = New-Object System.Drawing.Point(-32000,-32000); "
        "$dlg = New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$dlg.Description = 'Select Computer Folder for 1-Second Crosop Database Backup'; "
        "$dlg.ShowNewFolderButton = $true; "
        "$dlg.UseDescriptionForTitle = $true; "
        + (f"$dlg.SelectedPath = '{init_arg}'; " if init_arg else "")
        + "if ($dlg.ShowDialog($owner) -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $dlg.SelectedPath }; "
        "$owner.Dispose()"
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=120,
            creationflags=creationflags,
        )
        if res.returncode != 0:
            err = (res.stderr or "").strip() or f"Folder dialog exited with code {res.returncode}"
            return False, "", err
        selected = (res.stdout or "").strip()
        return True, selected, ""
    except subprocess.TimeoutExpired:
        return False, "", "Folder selection timed out."
    except Exception as exc:
        return False, "", str(exc)


class DatabaseBackupManager:
    """Singleton daemon managing scheduled 1-second SQLite backups."""

    def __init__(self):
        self._start_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._status = {
            "worker_running": False,
            "last_backup_at": "",
            "last_duration_ms": 0.0,
            "files_count": 0,
            "total_bytes": 0,
            "cycle_count": 0,
            "last_error": "",
            "files": [],
        }

    def start(self):
        with self._start_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, name="CrosopDBBackupWorker", daemon=True
            )
            self._thread.start()
            with self._state_lock:
                self._status["worker_running"] = True

    def stop(self):
        self._stop_event.set()
        with self._state_lock:
            self._status["worker_running"] = False

    def get_config_and_status(self) -> dict:
        enabled = get_config(CONFIG_ENABLED_KEY, "0") == "1"
        folder = get_config(CONFIG_FOLDER_KEY, "")
        try:
            interval = max(1, int(float(get_config(CONFIG_INTERVAL_KEY, "1"))))
        except Exception:
            interval = 1

        with self._state_lock:
            status_copy = dict(self._status)
            status_copy["files"] = list(self._status.get("files", []))

        return {
            "enabled": enabled,
            "folder_path": folder,
            "interval_seconds": interval,
            "status": status_copy,
        }

    def save_config(self, enabled: bool, folder_path: str, interval_seconds: int = 1) -> tuple[bool, str]:
        clean_folder = (folder_path or "").strip()
        try:
            interval = max(1, int(interval_seconds))
        except Exception:
            interval = 1

        if enabled:
            ok, normalized_or_err = validate_backup_folder(clean_folder)
            if not ok:
                return False, normalized_or_err
            clean_folder = normalized_or_err
        elif clean_folder:
            clean_folder = os.path.abspath(clean_folder)

        set_config(CONFIG_ENABLED_KEY, "1" if enabled else "0")
        set_config(CONFIG_FOLDER_KEY, clean_folder)
        set_config(CONFIG_INTERVAL_KEY, str(interval))

        if not enabled:
            with self._state_lock:
                self._status["last_error"] = ""
            return True, "Auto-backup paused."

        self.start()
        ok_run, run_msg = self.run_once(force=True)
        if not ok_run:
            return False, run_msg
        return True, f"Live {interval}s database backup active to: {clean_folder}"

    def run_once(self, force: bool = False) -> tuple[bool, str]:
        """Run a single atomic backup cycle across master + all institute databases."""
        enabled = get_config(CONFIG_ENABLED_KEY, "0") == "1"
        folder = (get_config(CONFIG_FOLDER_KEY, "") or "").strip()

        if not force and not enabled:
            return False, "Auto-backup is disabled."
        if not folder:
            return False, "No backup folder configured."

        ok_valid, path_or_err = validate_backup_folder(folder)
        if not ok_valid:
            with self._state_lock:
                self._status["last_error"] = path_or_err
            return False, path_or_err

        target_root = path_or_err
        with self._run_lock:
            t0 = time.perf_counter()
            backed_files = []
            total_bytes = 0
            try:
                if os.path.exists(DB_FILE):
                    dst_master = os.path.join(target_root, os.path.basename(DB_FILE))
                    sz = _atomic_sqlite_backup(DB_FILE, dst_master)
                    total_bytes += sz
                    backed_files.append({"name": os.path.basename(DB_FILE), "bytes": sz})

                if os.path.isdir(INSTITUTES_DB_DIR):
                    dst_inst_dir = os.path.join(target_root, "institutes_db")
                    os.makedirs(dst_inst_dir, exist_ok=True)
                    for fname in sorted(os.listdir(INSTITUTES_DB_DIR)):
                        if not fname.lower().endswith(".db"):
                            continue
                        src_fp = os.path.join(INSTITUTES_DB_DIR, fname)
                        if not os.path.isfile(src_fp):
                            continue
                        dst_fp = os.path.join(dst_inst_dir, fname)
                        sz = _atomic_sqlite_backup(src_fp, dst_fp)
                        total_bytes += sz
                        backed_files.append({"name": f"institutes_db/{fname}", "bytes": sz})

                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

                manifest_tmp = os.path.join(target_root, ".tmp_backup_manifest.json")
                manifest_dst = os.path.join(target_root, "backup_manifest.json")
                with open(manifest_tmp, "w", encoding="utf-8") as mf:
                    json.dump(
                        {
                            "last_backup_at": now_str,
                            "duration_ms": elapsed_ms,
                            "files_count": len(backed_files),
                            "total_bytes": total_bytes,
                            "files": backed_files,
                        },
                        mf,
                        indent=2,
                    )
                os.replace(manifest_tmp, manifest_dst)

                with self._state_lock:
                    self._status["last_backup_at"] = now_str
                    self._status["last_duration_ms"] = elapsed_ms
                    self._status["files_count"] = len(backed_files)
                    self._status["total_bytes"] = total_bytes
                    self._status["cycle_count"] += 1
                    self._status["last_error"] = ""
                    self._status["files"] = backed_files

                return True, f"Backed up {len(backed_files)} database files ({elapsed_ms} ms)"
            except Exception as exc:
                err_msg = str(exc)
                with self._state_lock:
                    self._status["last_error"] = err_msg
                return False, err_msg

    def _loop(self):
        while not self._stop_event.is_set():
            tick_start = time.perf_counter()
            interval = 1.0
            try:
                enabled = get_config(CONFIG_ENABLED_KEY, "0") == "1"
                folder = (get_config(CONFIG_FOLDER_KEY, "") or "").strip()
                try:
                    interval = max(1.0, float(get_config(CONFIG_INTERVAL_KEY, "1")))
                except Exception:
                    interval = 1.0
                if enabled and folder:
                    self.run_once(force=False)
            except Exception as exc:
                with self._state_lock:
                    self._status["last_error"] = str(exc)

            elapsed = time.perf_counter() - tick_start
            wait_sec = max(0.05, interval - elapsed)
            self._stop_event.wait(wait_sec)


backup_manager = DatabaseBackupManager()

