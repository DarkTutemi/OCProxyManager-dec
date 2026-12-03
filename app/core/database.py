import json
import threading
from typing import Dict, List, Any, Optional
from app.core.config import DB_FILE

class Database:
    def __init__(self):
        self._lock = threading.RLock()
        self.data: Dict[str, Any] = {
            "accounts": [],
            "groups": [],
            "bridges": [],
            "dcom_proxies": [],
            "server_usage": {}
        }
        self.load()

    def load(self):
        with self._lock:
            if DB_FILE.exists():
                try:
                    with open(DB_FILE, "r", encoding="utf-8") as f:
                        loaded = json.load(f)
                        self.data.update(loaded)
                        self._normalize()
                except Exception as e:
                    print(f"[Database] Error reading {DB_FILE}: {e}")
            else:
                self.save()

    def _normalize(self):
        # Normalize groups to ensure all frontend fields exist
        for g in self.data.get("groups", []):
            gname = g.get("name") or g.get("group_name") or g.get("id") or "Group 1"
            g["name"] = gname
            g["group_name"] = gname
            g["id"] = gname
            for p in g.get("proxies", []):
                srv = p.get("server_ip") or p.get("target_ip") or "66.234.156.130"
                p["group_name"] = gname
                p["server_ip"] = srv
                p["target_ip"] = srv
                p["real_wan_ip"] = p.get("checked_ip") or srv
                p["checked_ip"] = p.get("checked_ip") or srv
                p["country"] = p.get("country") or "US"
                p["region"] = p.get("region") or ("United States" if p["country"] == "US" else p["country"])
                p["checked_country"] = p.get("checked_country") or f"{p['country']}:{p['region']}"
                p["provider"] = p.get("provider") or "protonvpn"
                p["enabled"] = p.get("enabled", True)
                p["status"] = p.get("status", "live")

    def save(self):
        with self._lock:
            try:
                with open(DB_FILE, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2)
            except Exception as e:
                print(f"[Database] Error writing {DB_FILE}: {e}")

    # Accounts
    def get_accounts(self) -> List[Dict[str, Any]]:
        return self.data.get("accounts", [])

    def add_account(self, account: Dict[str, Any]):
        with self._lock:
            accounts = self.data.setdefault("accounts", [])
            for i, acc in enumerate(accounts):
                if acc.get("id") == account.get("id"):
                    accounts[i] = account
                    break
            else:
                accounts.append(account)
        self.save()

    def delete_account(self, account_id: str):
        with self._lock:
            self.data["accounts"] = [a for a in self.data.get("accounts", []) if str(a.get("id")) != str(account_id) and a.get("username") != str(account_id)]
        self.save()

    # Groups & VPN Proxies
    def get_groups(self) -> List[Dict[str, Any]]:
        return self.data.get("groups", [])

    def add_group(self, group: Dict[str, Any]):
        with self._lock:
            groups = self.data.setdefault("groups", [])
            for i, g in enumerate(groups):
                if g.get("name") == group.get("name") or g.get("id") == group.get("id") or g.get("group_name") == group.get("name"):
                    groups[i] = group
                    break
            else:
                groups.append(group)
        self.save()

    def delete_group(self, group_name: str):
        with self._lock:
            gn = str(group_name).strip().lower()
            if gn in ["all", "*", "undefined", ""]:
                self.data["groups"] = []
            else:
                self.data["groups"] = [
                    g for g in self.data.get("groups", [])
                    if str(g.get("name", "")).strip().lower() != gn
                    and str(g.get("group_name", "")).strip().lower() != gn
                    and str(g.get("id", "")).strip().lower() != gn
                ]
        self.save()

    # Bridges (SOCKS to HTTP)
    def get_bridges(self) -> List[Dict[str, Any]]:
        return self.data.get("bridges", [])

    def add_bridge(self, bridge: Dict[str, Any]):
        with self._lock:
            bridges = self.data.setdefault("bridges", [])
            for i, b in enumerate(bridges):
                if b.get("id") == bridge.get("id") or b.get("local_port") == bridge.get("local_port"):
                    bridges[i] = bridge
                    break
            else:
                bridges.append(bridge)
        self.save()

    def delete_bridge(self, bridge_id: str):
        with self._lock:
            self.data["bridges"] = [b for b in self.data.get("bridges", []) if str(b.get("id")) != str(bridge_id) and str(b.get("local_port")) != str(bridge_id)]
        self.save()

    def delete_all_bridges(self):
        with self._lock:
            self.data["bridges"] = []
        self.save()

    # DCOM Proxies
    def get_dcoms(self) -> List[Dict[str, Any]]:
        return self.data.get("dcom_proxies", [])

    def add_dcom(self, dcom: Dict[str, Any]):
        with self._lock:
            dcoms = self.data.setdefault("dcom_proxies", [])
            for i, d in enumerate(dcoms):
                if d.get("id") == dcom.get("id") or d.get("local_port") == dcom.get("local_port"):
                    dcoms[i] = d
                    break
            else:
                dcoms.append(dcom)
        self.save()

    def delete_dcom(self, dcom_id: str):
        with self._lock:
            self.data["dcom_proxies"] = [d for d in self.data.get("dcom_proxies", []) if str(d.get("id")) != str(dcom_id) and str(d.get("local_port")) != str(dcom_id)]
        self.save()

    def delete_all_dcoms(self):
        with self._lock:
            self.data["dcom_proxies"] = []
        self.save()

db = Database()
