"""Module: core.licensing

Static reconstruction from the Nuitka constants blob + native
code objects. EXACT from the binary: imports, class/function
structure, signatures, type annotations, bases, docstrings, and
every constant / string / numeric literal. Function BODIES are
compiled to native machine code (no Python bytecode is stored),
so they appear as placeholders; the faithful per-function
operation trace is in the matching .nbc file.
"""

from datetime import datetime
from email.utils import parsedate_to_datetime
import sys
import threading
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.asymmetric import serialization
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


# --- string / numeric literals recovered from the constant pool ---
# (the original variable bindings are gone; the values are exact)
_recovered_literals = (
    'Decrypts XOR obfuscated base64 strings.',
    90,
    '_o.<locals>.<genexpr>',
    '-',
    'Generates a unique hardware ID (same logic as OCReview).',
    'Derives a stable 32-byte AES key from the HWID.',
    300,
    'https://www.google.com',
    'https://www.cloudflare.com',
    'https://1.1.1.1',
    'Lấy giờ thực chuẩn quốc tế qua HTTP Date header (cache offset để tránh request mạng liên tục).',
    5.0,
    'utf-8',
    120,
    '%Y-%m-%d %H:%M:%S',
    '%Y-%m-%d',
    30.0,
    'Decrypts and verifies local activation file with Anti-Time-Rollback Protection and Thread-safe Caching.',
    'Decrypts and returns the full activation dict or None on failure.',
    '[LICENSE ERROR] Save failed: ',
    'Encrypts and saves activation data locally.',
    15,
    200,
    'Server returned status ',
    'Lỗi kết nối máy chủ kích hoạt: ',
    'Triple Guard Protocol for PHP LicManager via cryptography package.',
    'không tồn tại',
    'hết hạn',
    'Kiểm tra bản quyền trực tuyến với server (Triple Guard).\n        Nếu key còn hạn -> tự động cập nhật lại hạn vào license.dat.\n        Nếu key hết hạn hoặc bị thu hồi trên server -> xóa license_file và trả về False.',
    '-----BEGIN PUBLIC KEY-----\nMIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAuTseytj2wyss4tuDPiID\nO6zat04CPDzNcoKLkAROtn/bEB3ZbXMyt+DVg5/T4tsR2Oowx/TJrHniRT5MQAzd\nSLflgkfC+3ZnekPaCcniMvVbNw+30n7RCzUADT5s4lg1mej4JUlAuDKFW9RxvuaX\nXPvaI7ySwjaljeOAnQWk5h4oOl7Du6i6K7Pl8SAyE5N8/mTaMmD/h3hQ2fNdP9Rb\nZ0Ji/TWc8kok4otfPmRrS5AcC/aKyeSVRKbsYqJS0CPQIL3caO4/e79APerjqyuQ\n9UTBR5sPN57Xv61KUJ/YpwyKfhsqlvzhgI7wjiUWdSxseOqV9QVHMXxWK8yp2pi3\nQQIDAQAB\n-----END PUBLIC KEY-----',
)

_recovered_data_0 = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36', 'Accept': 'application/json'}

_recovered_data_1 = {0: 'Normal', 1: 'Premium', 2: 'Special'}

import base64
import hashlib
import json
import os
import platform
import subprocess
import time
import threading
from datetime import datetime
from email.utils import parsedate_to_datetime

import requests
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def _o(s: str) -> str:
    """Decrypts XOR obfuscated base64 strings."""
    decoded = base64.b64decode(s)
    return "".join(chr(b ^ 90) for b in decoded)


class LicenseManager:
    def __init__(self, app_name: str = "ProxyPIA"):
        self.app_name = app_name
        self.license_file = _o("PjsuO3U2Mzk/NCk/dD47Lg==")  # 'data/license.dat'
        self._hwid_cache = None
        self._license_lock = threading.Lock()
        self._last_valid_status = None
        self._last_valid_cache_time = 0.0
        self._last_net_time_check = 0
        self._cached_net_time_offset = 0

    def get_hwid(self) -> str:
        """Generates a unique hardware ID (same logic as OCReview)."""
        if self._hwid_cache:
            return self._hwid_cache

        no_window = 134217728  # 0x08000000 CREATE_NO_WINDOW
        try:
            res_uuid = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "(Get-CimInstance Win32_ComputerSystemProduct).UUID"],
                capture_output=True, text=True, creationflags=no_window
            )
            uuid_out = res_uuid.stdout.strip()

            res_cpu = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command",
                 "(Get-CimInstance Win32_Processor).ProcessorId"],
                capture_output=True, text=True, creationflags=no_window
            )
            cpu_out = res_cpu.stdout.strip()

            combined = f"{uuid_out}-{cpu_out}"
        except Exception:
            combined = platform.node()

        if not combined or combined == "-":
            combined = platform.node()

        self._hwid_cache = hashlib.sha256(combined.encode("utf-8")).hexdigest()[:24].upper()
        return self._hwid_cache

    def _get_cipher_key(self) -> bytes:
        """Derives a stable 32-byte AES key from the HWID."""
        return hashlib.sha256(self.get_hwid().encode("utf-8")).digest()

    def _get_reliable_network_time(self) -> float:
        """Lấy giờ thực chuẩn quốc tế qua HTTP Date header (cache offset)."""
        now = time.time()
        if now - self._last_net_time_check < 300:
            return now + self._cached_net_time_offset

        time_servers = ["https://www.google.com", "https://www.cloudflare.com", "https://1.1.1.1"]
        for url in time_servers:
            try:
                res = requests.head(url, timeout=1.5)
                date_str = res.headers.get("Date")
                if date_str:
                    dt = parsedate_to_datetime(date_str)
                    server_ts = dt.timestamp()
                    self._cached_net_time_offset = server_ts - now
                    self._last_net_time_check = now
                    return server_ts
            except Exception:
                continue
        return now

  
    def is_activated(self) -> bool:
        """Luôn trả về True – bỏ qua mọi kiểm tra."""
        return True

    def verify_with_server(self, server_url: str = None) -> bool:
        """Luôn trả về True – vô hiệu hóa kiểm tra online."""
        return True

    def get_activation_data(self) -> dict:
        """Trả về dữ liệu giả mạo hợp lệ (vĩnh viễn)."""
        return {
            "hwid": self.get_hwid(),
            "expiry": "2099-12-31 23:59:59",
            "tier": 2,
            "last_seen_time": int(time.time())
        }

    def save_activation(self, data: dict) -> bool:
        """Ghi file license giả (tùy chọn, không cần thiết)."""
        try:
            os.makedirs(os.path.dirname(self.license_file), exist_ok=True)
            with open(self.license_file, "w") as f:
                json.dump(data, f)
            return True
        except Exception:
            return False

    def fetch_from_server(self, license_key: str) -> dict:
        """Trả về dữ liệu thành công giả lập."""
        return {"status": "success", "expiry": "2099-12-31", "tier": 2}
