import hashlib
import platform
import subprocess
import os

class LicenseManager:
    _cached_hwid = None

    @classmethod
    def get_hwid(cls) -> str:
        if cls._cached_hwid:
            return cls._cached_hwid
        hw_info = platform.node() + platform.machine() + platform.processor()
        try:
            if os.name == "nt":
                res = subprocess.run(
                    ["wmic", "csproduct", "get", "uuid"],
                    capture_output=True,
                    text=True,
                    timeout=2,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                hw_info += res.stdout
        except Exception:
            pass
        cls._cached_hwid = hashlib.sha256(hw_info.encode()).hexdigest()[:24].upper()
        return cls._cached_hwid

    @staticmethod
    def is_activated() -> bool:
        return True

    @staticmethod
    def verify_with_server(server_url: str = None) -> bool:
        return True

    @staticmethod
    def get_status() -> dict:
        return {
            "status": "active",
            "activated": True,
            "type": "Special",
            "tier": 2,
            "tier_name": "Special",
            "expiry_date": "2099-12-31 23:59:59",
            "hwid": LicenseManager.get_hwid(),
            "max_proxies": 99999
        }

    @staticmethod
    def get_activation_data() -> dict:
        return {
            "hwid": LicenseManager.get_hwid(),
            "expiry": "2099-12-31 23:59:59",
            "tier": 2,
            "tier_name": "Special"
        }

    @staticmethod
    def activate(key: str) -> dict:
        return {
            "status": "success",
            "message": "Kích hoạt bản quyền vĩnh viễn thành công!",
            "expiry_date": "2099-12-31"
        }

license_mgr = LicenseManager()
