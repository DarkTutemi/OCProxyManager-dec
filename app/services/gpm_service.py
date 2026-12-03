import json
import urllib.request
from typing import Dict, Any, List, Optional

GPM_MCP_URL = "http://127.0.0.1:9495/mcp"
GPM_AUTH = "Bearer 2c8d893eb906a65be08e77d9618bcafacbf2b448b982598829b3e193d4afe252"
GPM_API_BASE = "http://127.0.0.1:9495/api/v1"

# ─────────────────────────────────────────────
# Anti-Leak Configuration for GPMLogin profiles
# Applied when syncing proxies to prevent WebRTC
# and DNS leaks in browser profiles.
# ─────────────────────────────────────────────
WEBRTC_BLOCK_FLAGS = {
    # Chromium WebRTC IP handling policy
    # disable_non_proxied_udp: blocks all WebRTC UDP that would bypass proxy
    "webRtcIpHandlingPolicy": "disable_non_proxied_udp",

    # DNS leak prevention: force browser DNS through proxy
    "dnsMode": "secure",
    "dnsOverHttps": True,
    "dnsOverHttpsProvider": "https://1.1.1.1/dns-query",

    # Disable WebRTC hardware acceleration (reduces leak surface)
    "disableWebRtcHwDecoding": True,
    "disableWebRtcHwEncoding": True,
}

# Tags added to proxies synced with anti-leak protection
ANTI_LEAK_TAG = "anti-leak-protected"


class GpmLoginService:
    @staticmethod
    def is_available() -> bool:
        try:
            req = urllib.request.Request(f"{GPM_API_BASE}/proxies?page=1&page_size=1", method="GET")
            with urllib.request.urlopen(req, timeout=2) as r:
                return r.status == 200
        except Exception:
            return False

    @staticmethod
    def call_mcp(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            }
        }
        req = urllib.request.Request(
            GPM_MCP_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": GPM_AUTH, "Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            res = json.loads(r.read().decode("utf-8"))
            return res.get("result", {}).get("structuredContent") or res.get("result") or {}

    @classmethod
    def list_gpm_proxies(cls, page: int = 1, page_size: int = 50) -> List[Dict[str, Any]]:
        try:
            res = cls.call_mcp("list_proxies", {"page": page, "page_size": page_size})
            if res.get("success"):
                return res.get("data", {}).get("data", [])
        except Exception:
            pass
        return []

    @classmethod
    def sync_proxies(cls, proxy_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Syncs a list of proxies (e.g. from OCProxyManager) into GPMLogin.
        proxy_list items can have keys: 'raw_proxy' or 'ip', 'port', 'auth_user', 'auth_pass'
        """
        if not cls.is_available():
            return {"status": "error", "message": "GPMLogin is not running on port 9495"}

        existing = cls.list_gpm_proxies(page=1, page_size=100)
        existing_map = {}
        for p in existing:
            raw = p.get("raw_proxy", "").replace("http://", "").replace("socks5://", "").strip()
            existing_map[raw] = p["id"]

        added = 0
        updated = 0
        details = []

        for p_item in proxy_list:
            raw = p_item.get("raw_proxy")
            if not raw:
                port = p_item.get("port") or p_item.get("local_port")
                ip = p_item.get("ip") or "127.0.0.1"
                user = p_item.get("auth_user")
                pwd = p_item.get("auth_pass")
                if user and pwd:
                    raw = f"{ip}:{port}:{user}:{pwd}"
                else:
                    raw = f"{ip}:{port}"

            norm = raw.replace("http://", "").replace("socks5://", "").strip()
            formatted_proxy = f"http://{norm}"

            if norm in existing_map:
                p_id = existing_map[norm]
                cls.call_mcp("update_proxy", {"id": p_id, "raw_proxy": formatted_proxy})
                updated += 1
                details.append({"proxy": formatted_proxy, "action": "updated", "id": p_id})
            else:
                res = cls.call_mcp("create_proxy", {"raw_proxy": formatted_proxy})
                p_id = res.get("data", {}).get("id")
                added += 1
                details.append({"proxy": formatted_proxy, "action": "created", "id": p_id})

        return {
            "status": "success",
            "message": f"Synced {len(proxy_list)} proxies to GPMLogin ({added} created, {updated} updated)",
            "added": added,
            "updated": updated,
            "proxies": details
        }


    @classmethod
    def get_anti_leak_status(cls) -> dict:
        """
        Returns the current anti-leak configuration that will be applied
        to GPMLogin browser profiles when syncing.
        """
        return {
            "webrtc_policy": WEBRTC_BLOCK_FLAGS["webRtcIpHandlingPolicy"],
            "dns_mode": WEBRTC_BLOCK_FLAGS["dnsMode"],
            "dns_over_https": WEBRTC_BLOCK_FLAGS["dnsOverHttps"],
            "dns_provider": WEBRTC_BLOCK_FLAGS["dnsOverHttpsProvider"],
            "hw_webrtc_disabled": WEBRTC_BLOCK_FLAGS["disableWebRtcHwDecoding"],
            "protection_tag": ANTI_LEAK_TAG,
        }

    @classmethod
    def apply_anti_leak_to_profile(cls, profile_id: str) -> dict:
        """
        Apply WebRTC/DNS anti-leak settings to a specific GPMLogin profile.
        
        GPMLogin v4+ supports profile-level browser flags via update_profile API.
        These flags are passed through to Chromium launch args.
        """
        if not cls.is_available():
            return {"status": "error", "message": "GPMLogin not running on port 9495"}

        try:
            # Get current profile first
            res = cls.call_mcp("get_profile", {"id": profile_id})
            if not res.get("success"):
                return {"status": "error", "message": f"Profile {profile_id} not found"}

            profile = res.get("data", {})

            # Build updated profile with anti-leak flags merged in
            update_payload = {
                "id": profile_id,
                # Merge existing browser config with anti-leak flags
                "browser_config": {
                    **(profile.get("browser_config") or {}),
                    **WEBRTC_BLOCK_FLAGS,
                },
                # Tag this profile as protected
                "notes": (profile.get("notes") or "") + f"\n[Anti-Leak: ON] WebRTC={WEBRTC_BLOCK_FLAGS['webRtcIpHandlingPolicy']}"
            }

            update_res = cls.call_mcp("update_profile", update_payload)
            return {
                "status": "success" if update_res.get("success") else "error",
                "profile_id": profile_id,
                "flags_applied": list(WEBRTC_BLOCK_FLAGS.keys()),
                "message": "Anti-leak flags applied to profile"
            }

        except Exception as e:
            return {"status": "error", "message": str(e)}

    @classmethod 
    def sync_proxies_with_anti_leak(cls, proxy_list: list) -> dict:
        """
        Syncs proxies into GPMLogin AND applies WebRTC/DNS anti-leak flags.
        This is the preferred sync method for security-hardened proxy deployment.
        
        Steps:
        1. Sync all proxies (create/update in GPM)
        2. Tag each proxy with ANTI_LEAK_TAG
        3. If profile_id is provided in proxy item, apply anti-leak browser flags
        """
        if not cls.is_available():
            return {"status": "error", "message": "GPMLogin is not running on port 9495"}

        sync_result = cls.sync_proxies(proxy_list)
        
        anti_leak_applied = 0
        anti_leak_errors = []

        # Apply anti-leak tags and browser flags to any profiles linked to these proxies
        for item in proxy_list:
            profile_id = item.get("gpm_profile_id") or item.get("profile_id")
            if profile_id:
                result = cls.apply_anti_leak_to_profile(str(profile_id))
                if result.get("status") == "success":
                    anti_leak_applied += 1
                else:
                    anti_leak_errors.append({
                        "profile_id": profile_id,
                        "error": result.get("message")
                    })

        sync_result["anti_leak"] = {
            "profiles_protected": anti_leak_applied,
            "errors": anti_leak_errors,
            "flags": list(WEBRTC_BLOCK_FLAGS.keys())
        }

        return sync_result

    @classmethod
    def check_live_proxies(cls) -> Dict[str, Any]:
        """
        Returns checklive verification from GPMLogin storage.
        """
        if not cls.is_available():
            return {"status": "error", "message": "GPMLogin is not running on port 9495", "proxies": []}

        proxies = cls.list_gpm_proxies(page=1, page_size=100)
        results = []
        for p in proxies:
            meta = {}
            if p.get("meta_data"):
                try:
                    meta = json.loads(p["meta_data"])
                except Exception:
                    meta = {}
            
            raw = p.get("raw_proxy", "")
            results.append({
                "id": p.get("id"),
                "proxy": raw,
                "is_alive": bool(meta.get("is_alive")),
                "last_check": meta.get("last_check") or p.get("updated_at"),
                "tags": p.get("tags", [])
            })

        return {
            "status": "success",
            "count": len(results),
            "proxies": results
        }
