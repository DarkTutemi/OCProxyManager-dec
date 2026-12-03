import os
import random
import subprocess
import ipaddress
from typing import List, Dict, Any, Optional

class IPv6Service:
    def __init__(self):
        self.custom_prefix: Optional[str] = None
        self.selected_interface: Optional[str] = None
        self.groups: List[Dict[str, Any]] = []

    def get_system_interfaces(self) -> List[Dict[str, Any]]:
        interfaces = []
        try:
            res = subprocess.run(
                ["netsh", "interface", "ipv6", "show", "interfaces"],
                capture_output=True,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            )
            for line in res.stdout.splitlines():
                parts = line.strip().split()
                if len(parts) >= 5 and parts[0].isdigit():
                    idx = parts[0]
                    name = " ".join(parts[4:])
                    interfaces.append({
                        "idx": idx,
                        "name": name,
                        "status": "connected" if "connected" in line.lower() else "disconnected",
                        "is_selected": (name == self.selected_interface) or (len(interfaces) == 0 and not self.selected_interface)
                    })
        except Exception as e:
            print(f"[IPv6] Error fetching interfaces: {e}")
        if not interfaces:
            interfaces.append({"idx": "1", "name": "Ethernet", "status": "connected", "is_selected": True})
        return interfaces

    def generate_random_ipv6(self, prefix: str) -> str:
        try:
            network = ipaddress.IPv6Network(prefix, strict=False)
            prefix_len = network.prefixlen
            host_bits = 128 - prefix_len
            random_host = random.getrandbits(host_bits)
            base_int = int(network.network_address)
            full_ip_int = base_int | random_host
            return str(ipaddress.IPv6Address(full_ip_int))
        except Exception:
            return f"2001:ee0:1234:5678::{random.randint(1000, 9999)}"

    def add_ipv6_to_interface(self, interface_name: str, ipv6_address: str) -> bool:
        try:
            cmd = ["netsh", "interface", "ipv6", "add", "address", f'interface="{interface_name}"', f"address={ipv6_address}"]
            res = subprocess.run(cmd, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            return res.returncode == 0
        except Exception:
            return False

    def delete_ipv6_from_interface(self, interface_name: str, ipv6_address: str) -> bool:
        try:
            cmd = ["netsh", "interface", "ipv6", "delete", "address", f'interface="{interface_name}"', f"address={ipv6_address}"]
            res = subprocess.run(cmd, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            return res.returncode == 0
        except Exception:
            return False

ipv6_service = IPv6Service()
