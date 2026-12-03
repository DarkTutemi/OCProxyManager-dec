import base64
import json
import urllib.request
from typing import Dict, Any, List, Optional
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives import serialization

class PIAService:
    TOKEN_URL = "https://www.privateinternetaccess.com/api/client/v2/token"
    REGIONS_URL = "https://serverlist.piaservers.net/vpninfo/servers/v6"

    @staticmethod
    def generate_wireguard_keys() -> tuple[str, str]:
        private_key = x25519.X25519PrivateKey.generate()
        public_key = private_key.public_key()
        
        priv_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption()
        )
        pub_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw
        )
        return base64.b64encode(priv_bytes).decode("ascii"), base64.b64encode(pub_bytes).decode("ascii")

    @staticmethod
    async def get_token(username: str, password: str) -> Optional[str]:
        try:
            auth_str = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
            req = urllib.request.Request(
                PIAService.TOKEN_URL,
                headers={
                    "Authorization": f"Basic {auth_str}",
                    "Content-Type": "application/json"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode())
                return data.get("token")
        except Exception as e:
            print(f"[PIA] Error getting token: {e}")
            return None

    @staticmethod
    async def fetch_regions() -> List[Dict[str, Any]]:
        try:
            req = urllib.request.Request(
                PIAService.REGIONS_URL,
                headers={"User-Agent": "PIA-Client"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode().split("\n")[0]
                data = json.loads(raw)
                return data.get("regions", [])
        except Exception as e:
            print(f"[PIA] Error fetching regions: {e}")
            return []

pia_service = PIAService()
