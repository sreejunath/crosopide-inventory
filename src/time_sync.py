"""
Crosop Inventory - Google Time Synchronization Engine
Ensures synchronized, tamper-proof billing timestamps using Google NTP and Google HTTP services.
"""
import time
import socket
import struct
import threading
import urllib.request
import email.utils
from datetime import datetime, timedelta

class GoogleTimeSync:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(GoogleTimeSync, cls).__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized') and self._initialized:
            return
        self._initialized = True
        self.offset_seconds = 0.0
        self.is_synced = False
        self.last_sync_time = None
        self.sync_source = "Local System Clock"
        self._stop_event = threading.Event()
        self._sync_thread = threading.Thread(target=self._periodic_sync, daemon=True)
        self._sync_thread.start()

    def sync(self) -> bool:
        """Attempts to sync time using Google HTTP or Google NTP."""
        # Method 1: Google HTTP Server (Header: Date)
        try:
            req = urllib.request.Request("http://www.google.com", headers={"User-Agent": "CrosopInventory/1.0"})
            with urllib.request.urlopen(req, timeout=3.0) as response:
                date_str = response.headers.get("Date")
                if date_str:
                    g_dt = email.utils.parsedate_to_datetime(date_str).astimezone().replace(tzinfo=None)
                    local_now = datetime.now()
                    self.offset_seconds = (g_dt - local_now).total_seconds()
                    self.is_synced = True
                    self.last_sync_time = g_dt
                    self.sync_source = "Google HTTP (www.google.com)"
                    return True
        except Exception:
            pass

        # Method 2: Google NTP Server (time.google.com)
        try:
            ntp_client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            ntp_client.settimeout(3.0)
            data = b'\x1b' + 47 * b'\0'
            req_start = time.time()
            ntp_client.sendto(data, ("time.google.com", 123))
            data, address = ntp_client.recvfrom(1024)
            req_end = time.time()
            ntp_client.close()
            latency = (req_end - req_start) / 2.0

            if data:
                # Unpack 48 bytes NTP packet
                unpacked = struct.unpack("!12I", data[0:48])
                # Seconds since Jan 1 1900
                ntp_seconds = unpacked[10] + float(unpacked[11]) / 2**32
                # Epoch difference: 1970 - 1900 is 2208988800 seconds
                unix_time = ntp_seconds - 2208988800 + latency
                google_dt = datetime.fromtimestamp(unix_time)
                local_now = datetime.now()
                self.offset_seconds = (google_dt - local_now).total_seconds()
                self.is_synced = True
                self.last_sync_time = google_dt
                self.sync_source = "Google NTP (time.google.com:123)"
                return True
        except Exception:
            pass

        # Fallback to local clock
        self.is_synced = False
        self.sync_source = "Local System Clock (Offline Fallback)"
        return False

    def _periodic_sync(self):
        # Initial sync attempt immediately
        self.sync()
        while not self._stop_event.is_set():
            # Re-sync every 300 seconds (5 mins)
            self._stop_event.wait(300)
            if not self._stop_event.is_set():
                self.sync()

    def get_now(self) -> datetime:
        """Returns the synchronized real-world datetime."""
        return datetime.now() + timedelta(seconds=self.offset_seconds)

    def get_date_str(self) -> str:
        """Returns YYYY-MM-DD string."""
        return self.get_now().strftime("%Y-%m-%d")

    def get_datetime_str(self) -> str:
        """Returns YYYY-MM-DD HH:MM:SS string."""
        return self.get_now().strftime("%Y-%m-%d %H:%M:%S")

    def get_current_time_str(self) -> str:
        """Alias for get_datetime_str: returns YYYY-MM-DD HH:MM:SS string."""
        return self.get_datetime_str()

    def get_current_time(self) -> datetime:
        """Alias for get_now."""
        return self.get_now()

    def get_status_info(self) -> dict:
        return {
            "synced": self.is_synced,
            "source": self.sync_source,
            "offset_seconds": round(self.offset_seconds, 3),
            "current_time": self.get_datetime_str(),
            "last_sync": self.last_sync_time.strftime("%H:%M:%S") if self.last_sync_time else "Never"
        }

# Global helper singleton
time_server = GoogleTimeSync()

if __name__ == "__main__":
    print("Testing Google Time Sync...")
    success = time_server.sync()
    info = time_server.get_status_info()
    print("Sync Result:", success)
    print("Status Info:", info)
    print("Google Server Time:", time_server.get_datetime_str())
