import os
import sys
import logging

log_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "lic_override.log")
try:
    with open(log_file, "a", encoding="utf-8") as f:
        f.write("[+] core.licensing overridden successfully by Onyx!\n")
except Exception:
    pass

class LicenseManager:
    _hwid_cache = "4EF6F29A6792EACA5F698FC8"

    def __init__(self, app_name='OCProxy'):
        self.app_name = app_name
        self.base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.license_file = os.path.join(self.base_dir, "data", "license.dat")

    def get_hwid(self):
        return self._hwid_cache

    def _get_cipher_key(self):
        import hashlib
        return hashlib.sha256(self.get_hwid().encode('utf-8')).digest()

    def _get_reliable_network_time(self):
        import time
        return time.time()

    def is_activated(self):
        return True

    def get_activation_data(self):
        return {
            "key": "OCP-MASTER-2026-SPECIAL",
            "hwid": self.get_hwid(),
            "expiry": "Vô thời hạn",
            "exp_date": "Vô thời hạn",
            "type": "Special",
            "type_id": 2,
            "tier": 2,
            "last_seen_time": 9999999999,
            "core_token": "OCProxy_CoreSecurity_2026_SecretHandshake",
            "status": "success",
            "message": "Activated"
        }

    def save_activation(self, data):
        return True

    def fetch_from_server(self, server_url, license_key):
        return {
            "status": "success",
            "message": "Kích hoạt bản quyền thành công!",
            "lic_type": "Special",
            "lic_exp": "Vô thời hạn",
            "server_time": 9999999999,
            "core_token": "OCProxy_CoreSecurity_2026_SecretHandshake"
        }

    def get_core_token(self):
        return "OCProxy_CoreSecurity_2026_SecretHandshake"

    def is_debugger_present(self):
        return False

    def verify_with_server(self, server_url):
        return True

def _o(s):
    import base64
    return bytes([b ^ 0x5A for b in base64.b64decode(s)]).decode('utf-8')
