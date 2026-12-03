import os
import json
import subprocess
import threading
from typing import Dict, Any, Optional
from app.core.config import SINGBOX_EXE, CONFIGS_DIR

class SingBoxManager:
    def __init__(self):
        self.processes: Dict[str, subprocess.Popen] = {}
        self._lock = threading.RLock()
        CONFIGS_DIR.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _build_dns_config(provider: str = "") -> dict:
        """
        Build a hardened DNS config for sing-box WireGuard proxies.
        
        - All DNS queries are routed through the WireGuard tunnel (detour: wg-out)
        - STUN server domains are blocked at DNS layer → prevents WebRTC IP leaks
        - Uses DNS-over-HTTPS via the VPN provider's DNS or Cloudflare fallback
        - Disables system/local DNS to prevent DNS leaks outside the tunnel
        
        Strategy: prefer_ipv4 (most VPN providers only assign IPv4 internally)
        """
        # Map known VPN provider internal DNS servers
        PROVIDER_DNS = {
            "surfshark":  "10.14.0.1",
            "nordvpn":    "103.86.96.100",
            "protonvpn":  "10.2.0.1",
            "pia":        "10.0.0.241",
        }

        # Fallback: Cloudflare DoH (routed through tunnel)
        STUN_DOMAINS = [
            "stun.l.google.com",
            "stun1.l.google.com",
            "stun2.l.google.com",
            "stun3.l.google.com",
            "stun4.l.google.com",
            "stun.cloudflare.com",
            "stun.relay.metered.ca",
            "global.stun.twilio.com",
            "stun.nextcloud.com",
            "stun.sipgate.net",
            "stun.ekiga.net",
            "stun.ideasip.com",
        ]

        tunnel_dns = PROVIDER_DNS.get(provider.lower(), "1.1.1.1")

        return {
            "servers": [
                {
                    # Primary: DNS via WireGuard tunnel — NO leak possible
                    "tag": "dns-tunnel",
                    "type": "udp",
                    "server": tunnel_dns,
                    "server_port": 53,
                    "detour": "wg-out"  # Force all DNS queries through WG
                },
                {
                    # Fallback Cloudflare DoH also through tunnel
                    "tag": "dns-cf-doh",
                    "type": "https",
                    "server": "1.1.1.1",
                    "server_port": 443,
                    "path": "/dns-query",
                    "detour": "wg-out"
                },
            ],
            "rules": [
                {
                    # Block all STUN/ICE servers at DNS level → kills WebRTC leaks
                    "domain": STUN_DOMAINS,
                    "action": "reject",
                    "method": "default"
                }
            ],
            "final": "dns-tunnel",
            "strategy": "prefer_ipv4",
            "independent_cache": True
        }


    def generate_vpn_config(
        self,
        local_port: int,
        server_address: str,
        server_port: int,
        local_ip: str,
        private_key: str,
        peer_public_key: str,
        protocol: str = "mixed",
        auth_user: Optional[str] = None,
        auth_pass: Optional[str] = None,
        provider: str = ""
    ) -> Dict[str, Any]:
        inbound = {
            "type": "mixed" if protocol == "mixed" else "socks",
            "tag": f"in-{local_port}",
            "listen": "0.0.0.0",
            "listen_port": local_port
        }
        if auth_user and auth_pass:
            inbound["users"] = [{"username": auth_user, "password": auth_pass}]

        local_addr = local_ip if "/" in local_ip else f"{local_ip}/32"

        return {
            "log": {
                "level": "warn"
            },
            "inbounds": [inbound],
            "endpoints": [
                {
                    "type": "wireguard",
                    "tag": "wg-out",
                    "address": [local_addr],
                    "private_key": private_key,
                    "peers": [
                        {
                            "address": server_address,
                            "port": server_port,
                            "public_key": peer_public_key,
                            "allowed_ips": ["0.0.0.0/0", "::/0"]
                        }
                    ]
                }
            ],
            "outbounds": [],
            "route": {
                "rules": [
                    {
                        "domain": ['stun.l.google.com', 'stun1.l.google.com', 'stun2.l.google.com', 'stun3.l.google.com', 'stun4.l.google.com', 'stun.cloudflare.com', 'stun.relay.metered.ca', 'global.stun.twilio.com', 'stun.nextcloud.com', 'stun.sipgate.net', 'stun.ekiga.net', 'stun.ideasip.com'],
                        "action": "reject"
                    },
                    {
                        # Route all traffic from inbound through WireGuard
                        "inbound": [f"in-{local_port}"],
                        "action": "route",
                        "outbound": "wg-out"
                    }
                ],
                "final": "wg-out"
            }
        }

    def generate_ipv6_config(
        self,
        local_port: int,
        bind_ipv6: str,
        protocol: str = "mixed",
        auth_user: Optional[str] = None,
        auth_pass: Optional[str] = None
    ) -> Dict[str, Any]:
        inbound = {
            "type": "mixed" if protocol == "mixed" else "socks",
            "tag": f"in-v6-{local_port}",
            "listen": "0.0.0.0",
            "listen_port": local_port
        }
        if auth_user and auth_pass:
            inbound["users"] = [{"username": auth_user, "password": auth_pass}]

        return {
            "log": {
                "level": "warn"
            },
            "inbounds": [inbound],
            "outbounds": [
                {
                    "type": "direct",
                    "tag": "out-direct-v6"
                }
            ],
            "route": {
                "rules": [
                    {
                        "inbound": [f"in-v6-{local_port}"],
                        "action": "route",
                        "outbound": "out-direct-v6"
                    }
                ]
            }
        }

    def generate_bridge_config(
        self,
        listen_port: int,
        upstream_host: str,
        upstream_port: int,
        upstream_user: Optional[str] = None,
        upstream_pass: Optional[str] = None,
        auth_user: Optional[str] = None,
        auth_pass: Optional[str] = None
    ) -> Dict[str, Any]:
        inbound = {
            "type": "http",
            "tag": f"in-http-{listen_port}",
            "listen": "0.0.0.0",
            "listen_port": listen_port
        }
        if auth_user and auth_pass:
            inbound["users"] = [{"username": auth_user, "password": auth_pass}]

        outbound = {
            "type": "socks",
            "tag": "out-socks",
            "server": upstream_host,
            "server_port": upstream_port
        }
        if upstream_user and upstream_pass:
            outbound["username"] = upstream_user
            outbound["password"] = upstream_pass

        return {
            "log": {
                "level": "warn"
            },
            "inbounds": [inbound],
            "outbounds": [outbound],
            "route": {
                "rules": [
                    {
                        "inbound": [f"in-http-{listen_port}"],
                        "action": "route",
                        "outbound": "out-socks"
                    }
                ]
            }
        }

    def generate_dcom_config(
        self,
        local_port: int,
        bind_interface: str = "",
        protocol: str = "mixed",
        auth_user: Optional[str] = None,
        auth_pass: Optional[str] = None
    ) -> Dict[str, Any]:
        inbound = {
            "type": "mixed" if protocol == "mixed" else "socks",
            "tag": f"in-dcom-{local_port}",
            "listen": "0.0.0.0",
            "listen_port": local_port
        }
        if auth_user and auth_pass:
            inbound["users"] = [{"username": auth_user, "password": auth_pass}]

        outbound = {
            "type": "direct",
            "tag": "out-dcom"
        }
        if bind_interface:
            outbound["bind_interface"] = bind_interface

        return {
            "log": {
                "level": "warn"
            },
            "inbounds": [inbound],
            "outbounds": [outbound],
            "route": {
                "rules": [
                    {
                        "inbound": [f"in-dcom-{local_port}"],
                        "action": "route",
                        "outbound": "out-dcom"
                    }
                ]
            }
        }

    def start_instance(self, instance_id: str, config_data: Dict[str, Any]) -> bool:
        with self._lock:
            self.stop_instance(instance_id)

            config_path = CONFIGS_DIR / f"{instance_id}.json"
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config_data, f, indent=2)

            try:
                env = os.environ.copy()
                proc = subprocess.Popen(
                    [str(SINGBOX_EXE), "run", "-c", str(config_path)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=env,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                self.processes[instance_id] = proc
                print(f"[SingBox] Started instance '{instance_id}' with PID {proc.pid}")
                return True
            except Exception as e:
                print(f"[SingBox] Error starting instance '{instance_id}': {e}")
                return False

    def stop_instance(self, instance_id: str):
        with self._lock:
            proc = self.processes.pop(instance_id, None)
            if proc:
                try:
                    proc.terminate()
                    proc.wait(timeout=1)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                print(f"[SingBox] Stopped instance '{instance_id}'")

    def stop_all(self):
        with self._lock:
            for instance_id, proc in list(self.processes.items()):
                try:
                    proc.terminate()
                except Exception:
                    pass
            self.processes.clear()
            print("[SingBox] Stopped all instances.")

    def restore_all(self, database):
        with self._lock:
            print("[SingBox] Restoring all active proxy instances...")
            for group in database.get_groups():
                for p in group.get("proxies", []):
                    if p.get("enabled", True):
                        port = p.get("local_port")
                        srv_ip = p.get("server_ip") or "66.234.156.130"
                        cfg = self.generate_vpn_config(
                            local_port=port,
                            server_address=srv_ip,
                            server_port=51820,
                            local_ip="10.2.0.2/32",
                            private_key=p.get("private_key", ""),
                            peer_public_key=p.get("public_key", ""),
                            auth_user=p.get("auth_user"),
                            auth_pass=p.get("auth_pass")
                        )
                        self.start_instance(f"vpn-{port}", cfg)

            for b in database.get_bridges():
                if b.get("enabled", True):
                    port = b.get("local_port") or b.get("port")
                    parts = (b.get("upstream_socks") or "127.0.0.1:1080").split(":")
                    u_host = parts[0]
                    u_port = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1080
                    cfg = self.generate_bridge_config(
                        listen_port=port,
                        upstream_host=u_host,
                        upstream_port=u_port,
                        upstream_user=b.get("auth_user"),
                        upstream_pass=b.get("auth_pass")
                    )
                    self.start_instance(f"bridge-{port}", cfg)

singbox_manager = SingBoxManager()
