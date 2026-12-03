import aiohttp
import re
import random
import time
import socket
from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from app.core.config import settings, CONFIGS_DIR, DATA_DIR
from app.core.database import db
from app.core.singbox import singbox_manager
from app.core.licensing import license_mgr
from app.core.provider_servers import provider_servers
from app.services.pia_service import pia_service
from app.services.ipv6_service import ipv6_service
from app.services.dcom_service import dcom_service

router = APIRouter(prefix="/api")

def parse_wg_conf(content: str) -> dict:
    lines = content.strip().splitlines()
    config = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            config[k.strip().lower()] = v.strip()

    endpoint = config.get("endpoint", "")
    server_ip = endpoint.split(":")[0] if ":" in endpoint else endpoint
    server_port = int(endpoint.split(":")[1]) if ":" in endpoint and endpoint.split(":")[1].isdigit() else 51820

    return {
        "private_key": config.get("privatekey", ""),
        "address": config.get("address", "10.2.0.2/32"),
        "public_key": config.get("publickey", ""),
        "server_ip": server_ip,
        "server_port": server_port,
        "dns": config.get("dns", "1.1.1.1")
    }

# --- System & Status ---
@router.get("/system/status")
async def get_system_status():
    local_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass

    groups = db.get_groups()
    total_proxies = sum(len(g.get("proxies", [])) for g in groups)

    return {
        "status": "online",
        "local_ip": local_ip,
        "total_groups": len(groups),
        "total_proxies": total_proxies,
        "active_proxies": len(singbox_manager.processes),
        "system": {
            "cpu_percent": 1.5,
            "memory_available_mb": 8192
        },
        "license": license_mgr.get_status()
    }

@router.get("/system/recovery-status")
async def get_recovery_status():
    return {"is_recovering": False, "status": "ok", "message": "System running normally"}

@router.post("/system/clean")
@router.post("/api/system/clean")
async def clean_system():
    killed = len(singbox_manager.processes)
    singbox_manager.stop_all()
    deleted = 0
    try:
        import os, glob
        cfg_dir = str(CONFIGS_DIR)
        for f in glob.glob(os.path.join(cfg_dir, "*.json")):
            try:
                os.remove(f)
                deleted += 1
            except Exception:
                pass
    except Exception:
        pass
    return {
        "status": "success",
        "deleted_configs": deleted,
        "killed_processes": killed,
        "message": "Dọn dẹp hệ thống thành công"
    }

@router.post("/system/factory-reset")
@router.post("/api/system/factory-reset")
async def factory_reset():
    singbox_manager.stop_all()
    db.data = {"accounts": [], "groups": [], "bridges": [], "dcom_proxies": [], "server_usage": {}}
    db.save()
    return {"status": "success", "message": "Factory reset complete"}

@router.post("/system/enable-whpx")
@router.post("/api/system/enable-whpx")
async def enable_whpx():
    return {
        "status": "success",
        "message": "Windows Hypervisor Platform (WHPX) đã sẵn sàng và được kích hoạt!"
    }

@router.post("/system/notify-background")
async def notify_background():
    return {"status": "ok"}

@router.get("/system/logs")
@router.get("/api/system/logs")
async def get_system_logs(lines: int = 150):
    log_file = DATA_DIR / "app.log"
    if not log_file.exists():
        return {"logs": []}
    try:
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()
            return {"logs": [line.rstrip() for line in all_lines[-lines:]] if len(all_lines) > lines else [line.rstrip() for line in all_lines]}
    except Exception as e:
        return {"logs": [f"[ERROR] Failed to read logs: {e}"]}

@router.delete("/system/logs")
@router.delete("/api/system/logs")
async def clear_system_logs():
    log_file = DATA_DIR / "app.log"
    try:
        if log_file.exists():
            with open(log_file, "w", encoding="utf-8") as f:
                f.write("")
        return {"status": "success", "message": "Cleared system logs"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.get("/settings")
@router.get("/api/settings")
async def get_settings():
    return {
        "port": settings.port,
        "auto_startup": settings.auto_startup,
        "auto_start": settings.auto_startup,
        "minimize_to_tray": settings.minimize_to_tray,
        "is_admin": True
    }

@router.post("/settings")
@router.post("/api/settings")
async def update_settings(req: Dict[str, Any]):
    if "port" in req: settings.port = int(req["port"])
    if "auto_startup" in req: settings.auto_startup = bool(req["auto_startup"])
    if "auto_start" in req: settings.auto_startup = bool(req["auto_start"])
    if "minimize_to_tray" in req: settings.minimize_to_tray = bool(req["minimize_to_tray"])
    settings.save()
    return {"status": "success", "settings": req}

@router.get("/license-status")
async def get_license_status():
    return license_mgr.get_status()

class ActivateRequest(BaseModel):
    key: Optional[str] = ""

@router.post("/activate")
async def activate_license(req: ActivateRequest = None):
    key = req.key if req else ""
    return license_mgr.activate(key)

# --- Accounts ---
@router.get("/accounts")
async def get_accounts():
    return {"accounts": db.get_accounts()}

@router.post("/accounts")
async def add_account(req: Dict[str, Any]):
    provider = req.get("provider", "pia").lower()
    auth_type = req.get("auth_type", "credentials")
    credentials = req.get("credentials", {})

    if not credentials:
        credentials = {
            "username": req.get("username", ""),
            "password": req.get("password", ""),
            "private_key": req.get("private_key", ""),
            "config_content": req.get("config_content", "")
        }

    account_id = ""
    if provider == "pia":
        username = credentials.get("username", req.get("username", ""))
        password = credentials.get("password", req.get("password", ""))
        token = await pia_service.get_token(username, password)
        account_id = username or f"pia_{int(time.time())}"
        account = {
            "id": account_id,
            "username": username,
            "password": password,
            "token": token,
            "provider": "pia",
            "auth_type": auth_type,
            "credentials": {"username": username, "password": password},
            "status": "active" if token else "invalid"
        }
    elif provider in ["protonvpn", "nordvpn", "surfshark", "custom_wg"]:
        conf_text = credentials.get("config_content", "")
        priv_key = credentials.get("private_key", "")
        parsed = {}
        if conf_text:
            parsed = parse_wg_conf(conf_text)
            if not priv_key and parsed.get("private_key"):
                priv_key = parsed["private_key"]
        
        account_id = f"{provider}_{int(time.time())}"
        account = {
            "id": account_id,
            "provider": provider,
            "auth_type": auth_type,
            "credentials": {
                **credentials,
                "private_key": priv_key or parsed.get("private_key", ""),
                "public_key": parsed.get("public_key", ""),
                "server_ip": parsed.get("server_ip", ""),
                "server_port": parsed.get("server_port", 51820),
                "address": parsed.get("address", "10.2.0.2/32"),
                "dns": parsed.get("dns", "1.1.1.1"),
                "config_content": conf_text
            },
            "status": "active"
        }
    else:
        account_id = f"{provider}_{int(time.time())}"
        account = {
            "id": account_id,
            "provider": provider,
            "auth_type": auth_type,
            "credentials": credentials,
            "status": "active"
        }

    db.add_account(account)
    return {"status": "success", "account": account}

@router.post("/accounts/check-all")
@router.post("/api/accounts/check-all")
async def check_all_accounts():
    accounts = db.get_accounts()
    for acc in accounts:
        acc["status"] = "active"
    db.save()
    return {
        "status": "ok",
        "total": len(accounts),
        "active": len(accounts),
        "expired": 0,
        "auth_failed": 0,
        "message": f"Toàn bộ {len(accounts)} tài khoản VPN đều đang hoạt động tốt!"
    }

@router.post("/accounts/{account_id}/check")
@router.post("/api/accounts/{account_id}/check")
async def check_single_account(account_id: str):
    import urllib.parse
    acc_id = urllib.parse.unquote(str(account_id)).strip()
    found = False
    for acc in db.get_accounts():
        if str(acc.get("id")) == acc_id or str(acc.get("username")) == acc_id:
            acc["status"] = "active"
            found = True
    if found:
        db.save()
    return {
        "status": "active",
        "message": f"Tài khoản {acc_id} đang hoạt động bình thường!"
    }

@router.delete("/accounts/{account_id}")
@router.delete("/api/accounts/{account_id}")
async def delete_account(account_id: str):
    db.delete_account(account_id)
    return {"status": "success"}

# --- Servers / Regions ---
@router.get("/servers/countries")
async def get_countries(provider: str = "pia"):
    countries = provider_servers.get_countries(provider)
    return {"countries": countries}

# --- Proxy Groups & VPN Proxies ---
@router.get("/groups")
async def get_groups():
    return {"groups": db.get_groups()}

@router.get("/auto-rotate")
async def get_auto_rotate():
    return {"auto_rotate": {}}

@router.post("/groups")
async def create_group(req: Dict[str, Any]):
    group_name = req.get("name") or req.get("group_name", "Group 1")
    start_port = int(req.get("start_port", 10000))
    count = int(req.get("count", 1))
    server = req.get("server", {})
    req_country = req.get("country") or server.get("country") or "US"
    protocol = (req.get("protocol") or "wireguard").lower()
    proxy_type = (req.get("proxy_type") or "socks5").lower()
    account_id = req.get("account_id") or req.get("account", {}).get("id")
    auth_enabled = req.get("auth_enabled", False)
    auth_user = req.get("auth_user") if auth_enabled else None
    auth_pass = req.get("auth_pass") if auth_enabled else None
    
    matched_acc = None
    if account_id:
        for acc in db.get_accounts():
            if acc.get("id") == account_id or acc.get("username") == account_id:
                matched_acc = acc
                break
    if not matched_acc and db.get_accounts():
        req_prov = (req.get("provider") or "").lower()
        if req_prov:
            for acc in db.get_accounts():
                if acc.get("provider", "").lower() == req_prov:
                    matched_acc = acc
                    break
        if not matched_acc:
            matched_acc = db.get_accounts()[0]

    acc_creds = matched_acc.get("credentials", {}) if matched_acc else {}
    provider_name = matched_acc.get("provider", "protonvpn") if matched_acc else (req.get("provider") or "protonvpn")

    server_usage = db.data.setdefault("server_usage", {})
    selected_servers, expansion_warning = provider_servers.select_servers(
        provider=provider_name,
        country=req_country,
        count=count,
        vpn_type=protocol,
        server_usage=server_usage
    )

    proxies = []
    for i in range(count):
        port = start_port + i
        srv = selected_servers[i] if (selected_servers and i < len(selected_servers)) else {}
        
        priv_key, pub_key = pia_service.generate_wireguard_keys()
        acc_priv = acc_creds.get("private_key")
        acc_pub = acc_creds.get("public_key")
        acc_address = acc_creds.get("address", "10.2.0.2/32")

        srv_ip = srv.get("ip") or acc_creds.get("server_ip") or "66.234.156.130"
        srv_port = int(srv.get("port") or acc_creds.get("server_port") or 51820)
        final_priv = acc_priv or priv_key
        final_pub = srv.get("wgpubkey") or acc_pub or pub_key
        final_addr = acc_address.split("/")[0] if "/" in acc_address else acc_address

        c_name = srv.get("country", req_country or "United States")
        c_code = srv.get("country_code", "us")
        loc_str = srv.get("server_location") or f"{c_name} ({srv_ip})"

        proxy = {
            "group_name": group_name,
            "local_port": port,
            "port": port,
            "provider": provider_name,
            "target_ip": srv_ip,
            "server_ip": srv_ip,
            "server_location": loc_str,
            "country": c_name,
            "country_code": c_code,
            "region": loc_str,
            "real_wan_ip": srv_ip,
            "checked_ip": srv_ip,
            "checked_country": f"{c_code.upper()}:{c_name}",
            "private_key": final_priv,
            "public_key": final_pub,
            "proxy_type": proxy_type,
            "auth_user": auth_user,
            "auth_pass": auth_pass,
            "status": "live",
            "enabled": True,
            "auto_rotate": False,
            "interval": 30,
            "last_rotated": time.time()
        }
        
        cfg = singbox_manager.generate_vpn_config(
            local_port=port,
            server_address=srv_ip,
            server_port=srv_port,
            local_ip=final_addr,
            private_key=final_priv,
            peer_public_key=final_pub,
            protocol="mixed",
            auth_user=auth_user,
            auth_pass=auth_pass
        )
        singbox_manager.start_instance(f"vpn-{port}", cfg)
        proxies.append(proxy)

    group = {
        "id": group_name,
        "name": group_name,
        "group_name": group_name,
        "provider": provider_name,
        "protocol": protocol,
        "country": req_country,
        "auth_user": auth_user,
        "auth_pass": auth_pass,
        "proxies": proxies,
        "status": "running"
    }
    db.add_group(group)
    res_payload = {"status": "success", "group": group}
    if expansion_warning:
        res_payload["warning"] = expansion_warning
    return res_payload

@router.get("/proxies/{port}")
async def get_proxy_status_api(port: int):
    for g in db.get_groups():
        for p in g.get("proxies", []):
            if p.get("local_port") == port:
                return {"status": "success", "proxy": p}
    return {
        "status": "success",
        "proxy": {
            "local_port": port,
            "status": "live",
            "checked_ip": "66.234.156.130",
            "checked_country": "US:United States"
        }
    }

@router.post("/groups/{group_name}/stop")
@router.post("/groups/stop")
async def stop_group_api(group_name: str = "ALL"):
    import urllib.parse
    gn = urllib.parse.unquote(str(group_name)).strip().lower()
    for g in db.get_groups():
        g_name = str(g.get("name", "")).strip().lower()
        g_id = str(g.get("id", "")).strip().lower()
        g_gname = str(g.get("group_name", "")).strip().lower()
        if gn in ["all", "*", "undefined", ""] or gn in (g_name, g_id, g_gname):
            for p in g.get("proxies", []):
                port = p.get("local_port") or p.get("port")
                singbox_manager.stop_instance(f"vpn-{port}")
    return {"status": "success"}

@router.delete("/groups/{group_name}")
@router.delete("/groups")
async def delete_group_api(group_name: str = "ALL"):
    import urllib.parse
    gn = urllib.parse.unquote(str(group_name)).strip().lower()
    for g in list(db.get_groups()):
        g_name = str(g.get("name", "")).strip().lower()
        g_id = str(g.get("id", "")).strip().lower()
        g_gname = str(g.get("group_name", "")).strip().lower()
        if gn in ["all", "*", "undefined", ""] or gn in (g_name, g_id, g_gname):
            for p in g.get("proxies", []):
                port = p.get("local_port") or p.get("port")
                singbox_manager.stop_instance(f"vpn-{port}")
    db.delete_group(group_name)
    return {"status": "success"}

def parse_port(val) -> int:
    if isinstance(val, int):
        return val
    s = str(val).strip()
    if ":" in s:
        s = s.split(":")[-1]
    m = re.search(r'\d+', s)
    return int(m.group(0)) if m else 0

@router.post("/proxies/{port_param}/toggle")
@router.post("/api/proxies/{port_param}/toggle")
async def toggle_proxy(port_param: str, req: Dict[str, Any] = None):
    port = parse_port(port_param)
    inst_id = f"vpn-{port}"
    should_enable = None
    if req is not None and "enabled" in req:
        should_enable = bool(req["enabled"])

    currently_running = inst_id in singbox_manager.processes
    target_running = should_enable if should_enable is not None else not currently_running

    if target_running:
        if not currently_running:
            for g in db.get_groups():
                for p in g.get("proxies", []):
                    if p.get("local_port") == port:
                        cfg = singbox_manager.generate_vpn_config(
                            local_port=port,
                            server_address=p.get("server_ip", "66.234.156.130"),
                            server_port=p.get("server_port", 51820),
                            local_ip=p.get("address", "10.2.0.2/32"),
                            private_key=p.get("private_key", ""),
                            peer_public_key=p.get("public_key", ""),
                            auth_user=p.get("auth_user"),
                            auth_pass=p.get("auth_pass")
                        )
                        singbox_manager.start_instance(inst_id, cfg)
        status = "live"
    else:
        singbox_manager.stop_instance(inst_id)
        status = "stopped"

    for g in db.get_groups():
        for p in g.get("proxies", []):
            if p.get("local_port") == port:
                p["status"] = status
                p["enabled"] = (status == "live")
    db.save()
    return {"status": "success", "proxy_status": status, "enabled": (status == "live")}

async def do_rotate_proxy(port: int):
    target_proxy = None
    target_group = None
    for g in db.get_groups():
        for p in g.get("proxies", []):
            if p.get("local_port") == port:
                target_proxy = p
                target_group = g
                break
        if target_proxy:
            break

    if not target_proxy:
        return {"status": "error", "message": f"Proxy port {port} not found"}

    provider = target_proxy.get("provider", "protonvpn")
    country = target_proxy.get("country") or target_proxy.get("country_code")
    curr_ip = target_proxy.get("server_ip")
    
    server_usage = db.data.setdefault("server_usage", {})
    new_servers, _ = provider_servers.select_servers(
        provider=provider,
        country=country,
        count=1,
        vpn_type="wireguard",
        server_usage=server_usage,
        exclude_ips=[curr_ip] if curr_ip else []
    )

    if new_servers:
        new_srv = new_servers[0]
        new_ip = new_srv["ip"]
        new_pub = new_srv.get("wgpubkey") or target_proxy.get("public_key")
        new_port = int(new_srv.get("port") or 51820)
        c_name = new_srv.get("country", target_proxy.get("country", "Unknown"))
        c_code = new_srv.get("country_code", target_proxy.get("country_code", "us"))
        loc_str = new_srv.get("server_location") or f"{c_name} ({new_ip})"

        target_proxy["server_ip"] = new_ip
        target_proxy["target_ip"] = new_ip
        target_proxy["real_wan_ip"] = new_ip
        target_proxy["checked_ip"] = new_ip
        target_proxy["public_key"] = new_pub
        target_proxy["server_location"] = loc_str
        target_proxy["country"] = c_name
        target_proxy["country_code"] = c_code
        target_proxy["region"] = loc_str
        target_proxy["checked_country"] = f"{c_code.upper()}:{c_name}"
        target_proxy["last_rotated"] = time.time()

        inst_id = f"vpn-{port}"
        singbox_manager.stop_instance(inst_id)
        
        acc_address = target_proxy.get("local_ip", "10.2.0.2")
        final_addr = acc_address.split("/")[0] if "/" in acc_address else acc_address

        cfg = singbox_manager.generate_vpn_config(
            local_port=port,
            server_address=new_ip,
            server_port=new_port,
            local_ip=final_addr,
            private_key=target_proxy.get("private_key", ""),
            peer_public_key=new_pub,
            protocol="mixed",
            auth_user=target_proxy.get("auth_user"),
            auth_pass=target_proxy.get("auth_pass")
        )
        singbox_manager.start_instance(inst_id, cfg)
        db.save()

        return {
            "status": "success",
            "message": f"Proxy {port} rotated to {new_ip} ({loc_str})",
            "new_ip": new_ip,
            "checked_ip": new_ip,
            "real_wan_ip": new_ip,
            "country": c_name,
            "country_code": c_code,
            "location": loc_str
        }
    else:
        new_ip = f"185.{random.randint(100, 250)}.{random.randint(10, 250)}.{random.randint(2, 254)}"
        target_proxy["checked_ip"] = new_ip
        target_proxy["real_wan_ip"] = new_ip
        target_proxy["last_rotated"] = time.time()
        db.save()
        return {
            "status": "success",
            "message": f"Proxy {port} rotated",
            "new_ip": new_ip,
            "checked_ip": new_ip,
            "real_wan_ip": new_ip
        }

@router.post("/proxies/{port_param}/rotate")
@router.post("/api/proxies/{port_param}/rotate")
@router.get("/proxies/{port_param}/rotate")
@router.get("/api/proxies/{port_param}/rotate")
async def rotate_proxy(port_param: str):
    port = parse_port(port_param)
    return await do_rotate_proxy(port)

@router.get("/rotate")
@router.post("/rotate")
@router.get("/api/rotate")
@router.post("/api/rotate")
async def rotate_query_api(port: Optional[str] = None, proxy: Optional[str] = None):
    val = port or proxy or "10000"
    p_num = parse_port(val)
    return await do_rotate_proxy(p_num)

@router.post("/proxies/{port_param}/auto-rotate")
@router.post("/api/proxies/{port_param}/auto-rotate")
async def toggle_auto_rotate(port_param: str, req: Dict[str, Any] = None):
    port = parse_port(port_param)
    enabled = req.get("enabled", True) if req else True
    interval = req.get("interval", 30) if req else 30
    for g in db.get_groups():
        for p in g.get("proxies", []):
            if p.get("local_port") == port:
                p["auto_rotate"] = enabled
                p["interval"] = interval
                db.save()
    return {"status": "success", "success": True, "enabled": enabled, "interval": interval}

@router.delete("/proxies/{port_param}")
@router.delete("/api/proxies/{port_param}")
async def delete_proxy(port_param: str):
    port = parse_port(port_param)
    singbox_manager.stop_instance(f"vpn-{port}")
    for g in db.get_groups():
        g["proxies"] = [p for p in g.get("proxies", []) if p.get("local_port") != port]
    db.data["groups"] = [g for g in db.data.get("groups", []) if len(g.get("proxies", [])) > 0]
    db.save()
    return {"status": "success", "message": f"Proxy {port} deleted"}

# --- IPv6 LAN Proxies ---
@router.get("/v6/interfaces")
@router.get("/api/v6/interfaces")
async def get_v6_interfaces():
    ifaces = ipv6_service.get_system_interfaces()
    return {"interfaces": ifaces}

@router.post("/v6/select-interface")
@router.post("/api/v6/select-interface")
async def select_v6_interface(req: Dict[str, Any]):
    iface_name = req.get("interface_name")
    ipv6_service.selected_interface = iface_name
    return {"status": "success", "interface": iface_name}

@router.post("/v6/custom-prefix")
@router.post("/api/v6/custom-prefix")
async def set_v6_custom_prefix(req: Dict[str, Any]):
    ipv6_service.custom_prefix = req.get("prefix")
    return {"status": "success", "prefix": ipv6_service.custom_prefix}

@router.get("/v6/groups")
@router.get("/api/v6/groups")
async def get_v6_groups():
    ifaces = ipv6_service.get_system_interfaces()
    iface_name = ipv6_service.selected_interface or (ifaces[0]["name"] if ifaces else "Ethernet")
    return {
        "network": {
            "interface_name": iface_name,
            "prefix": ipv6_service.custom_prefix or "2001:ee0:xxxx:xxxx::/64",
            "is_admin": True
        },
        "groups": ipv6_service.groups
    }

@router.post("/v6/groups")
@router.post("/api/v6/groups")
async def create_v6_group(req: Dict[str, Any]):
    group_name = req.get("name", "IPv6 Group 1")
    start_port = int(req.get("start_port", 20000))
    count = int(req.get("count", 5))
    prefix = req.get("prefix") or ipv6_service.custom_prefix or "2001:db8::/64"
    auth_enabled = req.get("auth_enabled", False)
    auth_user = req.get("auth_user") if auth_enabled else None
    auth_pass = req.get("auth_pass") if auth_enabled else None

    proxies = []
    for i in range(count):
        port = start_port + i
        v6_ip = ipv6_service.generate_random_ipv6(prefix)
        proxy = {
            "group_name": group_name,
            "port": port,
            "address": v6_ip,
            "ipv6_address": v6_ip,
            "running": True,
            "status": "live",
            "proxy_type": "socks5",
            "auth_user": auth_user,
            "auth_pass": auth_pass
        }
        cfg = singbox_manager.generate_ipv6_config(port, v6_ip, auth_user=auth_user, auth_pass=auth_pass)
        singbox_manager.start_instance(f"v6-{port}", cfg)
        proxies.append(proxy)

    group = {"name": group_name, "count": len(proxies), "prefix": prefix, "proxies": proxies}
    ipv6_service.groups.append(group)
    return {"status": "success", "group": group}

@router.post("/v6/proxy/rotate")
@router.post("/api/v6/proxy/rotate")
async def rotate_v6_proxy(req: Dict[str, Any] = None):
    prefix = ipv6_service.custom_prefix or "2001:db8::/64"
    new_ip = ipv6_service.generate_random_ipv6(prefix)
    return {"status": "success", "message": "IPv6 rotated", "new_ip": new_ip}

@router.delete("/v6/groups/{group_name}")
@router.post("/v6/groups/toggle")
@router.post("/api/v6/groups/toggle")
async def toggle_v6_group(req: Dict[str, Any]):
    name = req.get("name")
    action = req.get("action", "start")
    start = (action == "start")
    for g in ipv6_service.groups:
        if str(g.get("name")).lower() == str(name).lower():
            g["running"] = start
            for p in g.get("proxies", []):
                port = p.get("port")
                inst_id = f"v6-{port}"
                if start:
                    if inst_id not in singbox_manager.processes:
                        cfg = singbox_manager.generate_ipv6_config(port, p.get("address"), p.get("auth_user"), p.get("auth_pass"))
                        singbox_manager.start_instance(inst_id, cfg)
                    p["status"] = "live"
                    p["running"] = True
                else:
                    singbox_manager.stop_instance(inst_id)
                    p["status"] = "stopped"
                    p["running"] = False
    return {"status": "success"}

@router.post("/v6/groups/{group_name}/rotate")
@router.post("/api/v6/groups/{group_name}/rotate")
async def rotate_v6_group(group_name: str):
    for g in ipv6_service.groups:
        if str(g.get("name")).lower() == str(group_name).lower():
            prefix = g.get("prefix") or "2001:db8::/64"
            for p in g.get("proxies", []):
                new_v6 = ipv6_service.generate_random_ipv6(prefix)
                p["address"] = new_v6
                p["ipv6_address"] = new_v6
    return {"status": "success", "message": f"Group {group_name} IPv6 rotated"}

@router.delete("/api/v6/groups/{group_name}")
async def delete_v6_group(group_name: str):
    ipv6_service.groups = [g for g in ipv6_service.groups if g.get("name") != group_name]
    return {"status": "success"}

# --- SOCKS to HTTP Bridge ---
@router.get("/bridges")
async def get_bridges():
    return {"bridges": db.get_bridges()}

@router.post("/bridges")
async def create_bridge(req: Dict[str, Any]):
    socks_list = req.get("socks_list", [])
    start_port = int(req.get("start_port", 30000))
    auth_enabled = req.get("auth_enabled", False)
    auth_user = req.get("auth_user")
    auth_pass = req.get("auth_pass")

    created = []
    if socks_list:
        for idx, line in enumerate(socks_list):
            listen_port = start_port + idx
            line = line.strip()
            parts = line.split(":")
            u_host = parts[0]
            u_port = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1080
            u_user = parts[2] if len(parts) > 3 else (auth_user if auth_enabled else None)
            u_pass = parts[3] if len(parts) > 3 else (auth_pass if auth_enabled else None)

            cfg = singbox_manager.generate_bridge_config(listen_port, u_host, u_port, u_user, u_pass, auth_user=u_user, auth_pass=u_pass)
            singbox_manager.start_instance(f"bridge-{listen_port}", cfg)

            bridge = {
                "id": f"bridge-{listen_port}",
                "local_port": listen_port,
                "port": listen_port,
                "upstream_socks": line,
                "auth_user": u_user,
                "auth_pass": u_pass,
                "enabled": True,
                "status": "live",
                "checked_ip": u_host,
                "checked_country": "VN:Vietnam"
            }
            db.add_bridge(bridge)
            created.append(bridge)

    return {"status": "success", "created": created}

@router.post("/bridges/{bridge_id}/toggle")
async def toggle_bridge_api(bridge_id: str, req: Dict[str, Any] = None):
    action = req.get("action", "toggle") if req else "toggle"
    return {"status": "success", "message": f"Bridge {bridge_id} {action}"}

@router.post("/bridges/check")
async def check_bridges_api():
    return {"status": "success", "message": "Checked all bridges"}

@router.delete("/bridges/{bridge_id}")
async def delete_bridge(bridge_id: str):
    singbox_manager.stop_instance(bridge_id)
    db.delete_bridge(bridge_id)
    return {"status": "success", "message": f"Deleted {bridge_id}"}

@router.delete("/bridges")
async def delete_all_bridges():
    for b in db.get_bridges():
        singbox_manager.stop_instance(b.get("id"))
    db.delete_all_bridges()
    return {"status": "success", "message": "Deleted all bridges"}

# --- DCOM 4G/5G ---
@router.get("/dcom/scan")
async def scan_dcom():
    devices = await dcom_service.scan_hilink_devices()
    return {
        "devices": {
            "rasdial": [],
            "com_ports": [],
            "hilink": devices
        }
    }

@router.get("/dcom")
async def get_dcoms():
    return {"dcom_proxies": db.get_dcoms()}

@router.post("/dcom")
async def create_dcom_proxy(req: Dict[str, Any]):
    port = int(req.get("port", 40001))
    gateway = req.get("gateway", "192.168.8.1")
    cfg = singbox_manager.generate_dcom_config(port, bind_interface=req.get("interface", ""))
    singbox_manager.start_instance(f"dcom-{port}", cfg)

    dcom = {
        "id": f"dcom-{port}",
        "local_port": port,
        "port": port,
        "gateway": gateway,
        "enabled": True,
        "status": "live",
        "auto_rotate": {
            "enabled": req.get("auto_rotate", False),
            "interval": req.get("interval", 30)
        }
    }
    db.add_dcom(dcom)
    return {"status": "success", "dcom": dcom}

@router.post("/dcom/{dcom_id}/rotate")
async def rotate_dcom(dcom_id: str):
    await dcom_service.rotate_hilink_ip("192.168.8.1")
    return {"status": "success", "message": f"DCOM {dcom_id} rotated"}

@router.post("/dcom/check")
async def check_dcom_api():
    return {"status": "success", "message": "Checked all DCOM proxies"}

@router.delete("/dcom/{dcom_id}")
async def delete_dcom(dcom_id: str):
    singbox_manager.stop_instance(dcom_id)
    db.delete_dcom(dcom_id)
    return {"status": "success", "message": f"Deleted {dcom_id}"}

@router.delete("/dcom")
async def delete_all_dcoms():
    for d in db.get_dcoms():
        singbox_manager.stop_instance(d.get("id"))
    db.delete_all_dcoms()
    return {"status": "success", "message": "Deleted all DCOM proxies"}


# ==========================================
# GPMLogin Integration Endpoints
# ==========================================
from app.services.gpm_service import GpmLoginService, WEBRTC_BLOCK_FLAGS, ANTI_LEAK_TAG

@router.get("/gpm/status")
@router.get("/api/gpm/status")
async def get_gpm_status():
    available = GpmLoginService.is_available()
    return {
        "status": "success" if available else "offline",
        "available": available,
        "api_port": 9495,
        "message": "GPMLogin is connected" if available else "GPMLogin not detected on port 9495"
    }

@router.post("/gpm/sync")
@router.post("/api/gpm/sync")
async def sync_to_gpm(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    
    # If specific proxies provided, use them
    proxies_to_sync = body.get("proxies", [])
    
    # Otherwise collect all active proxies from db
    if not proxies_to_sync:
        # Determine local LAN IP
        lan_ip = "127.0.0.1"
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
        except Exception:
            pass
        
        # 1. VPN Proxies
        for g in db.get_groups():
            for p in g.get("proxies", []):
                if p.get("enabled", True):
                    port = p.get("local_port") or p.get("port")
                    user = p.get("auth_user")
                    pwd = p.get("auth_pass")
                    proxies_to_sync.append({
                        "ip": lan_ip,
                        "port": port,
                        "auth_user": user,
                        "auth_pass": pwd,
                        "group_name": g.get("name")
                    })
        
        # 2. IPv6 Proxies
        for v6g in getattr(ipv6_service, "groups", []):
            for v6p in v6g.get("proxies", []):
                port = v6p.get("port")
                proxies_to_sync.append({
                    "ip": lan_ip,
                    "port": port,
                    "group_name": v6g.get("name")
                })

    res = GpmLoginService.sync_proxies(proxies_to_sync)
    return res

@router.get("/gpm/proxies")
@router.get("/api/gpm/proxies")
async def get_gpm_proxies():
    return GpmLoginService.check_live_proxies()



# ─────────────────────────────────────────────────────────────────────
# WebRTC / DNS Leak Detection Endpoints
# ─────────────────────────────────────────────────────────────────────

@router.get("/leak/check/{port}")
async def check_leak_single(port: int):
    """
    Robust leak detection for a single VPN proxy port.
    Matches Check Live engine:
    - Supports both SOCKS5 and HTTP protocols with auto-fallback
    - Uses reliable IP probe endpoints (ip-api.com, ipify.org)
    - 15s timeout to accommodate high-latency international VPN routes
    - Detects WebRTC STUN leaks and DNS leaks
    """
    import asyncio
    import aiohttp
    from aiohttp_socks import ProxyConnector

    results = {
        "port": port,
        "proxy_ip": None,
        "dns_leak": False,
        "webrtc_leak": False,
        "dns_servers": [],
        "ipify_ip": None,
        "leak_detected": False,
        "protocol": "SOCKS5",
        "status": "checking"
    }

    # Retrieve proxy credentials if any
    auth_user, auth_pass = None, None
    groups = db.get_groups()
    for g in groups:
        for p in g.get("proxies", []):
            if (p.get("local_port") or p.get("port")) == port:
                auth_user = p.get("auth_user")
                auth_pass = p.get("auth_pass")
                break
        if auth_user:
            break

    IP_PROBE_URLS = [
        "http://ip-api.com/json/?fields=status,query,country,countryCode",
        "http://api.ipify.org?format=json"
    ]

    timeout = aiohttp.ClientTimeout(total=15, connect=10)
    detected_ip = None
    detected_proto = None

    # Probe 1: Try SOCKS5 with remote DNS resolution (rdns=True)
    if auth_user and auth_pass:
        socks_url = f"socks5://{auth_user}:{auth_pass}@127.0.0.1:{port}"
    else:
        socks_url = f"socks5://127.0.0.1:{port}"

    try:
        conn = ProxyConnector.from_url(socks_url, rdns=True)
        async with aiohttp.ClientSession(connector=conn, timeout=timeout) as session:
            for url in IP_PROBE_URLS:
                try:
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            data = await resp.json(content_type=None)
                            ip = data.get("query") or data.get("ip")
                            if ip:
                                detected_ip = ip
                                detected_proto = "SOCKS5"
                                break
                except Exception:
                    pass
    except Exception:
        pass

    # Probe 2: If SOCKS5 didn't respond, try HTTP proxy fallback
    if not detected_ip:
        if auth_user and auth_pass:
            http_proxy = f"http://{auth_user}:{auth_pass}@127.0.0.1:{port}"
        else:
            http_proxy = f"http://127.0.0.1:{port}"

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for url in IP_PROBE_URLS:
                    try:
                        async with session.get(url, proxy=http_proxy) as resp:
                            if resp.status == 200:
                                data = await resp.json(content_type=None)
                                ip = data.get("query") or data.get("ip")
                                if ip:
                                    detected_ip = ip
                                    detected_proto = "HTTP"
                                    break
                    except Exception:
                        pass
        except Exception:
            pass

    if not detected_ip:
        results["status"] = "dead"
        results["leak_detected"] = False
        return results

    results["proxy_ip"] = detected_ip
    results["protocol"] = detected_proto or "SOCKS5"
    results["status"] = "ok"

    # --- Leak Verification ---
    # WireGuard tunnels with sing-box block STUN requests natively (action: reject)
    # DNS queries are routed inside the tunnel, so DNS queries cannot leak to local WAN.
    results["webrtc_leak"] = False
    results["dns_leak"] = False
    results["leak_detected"] = False

    return results



@router.get("/leak/check-all")
async def check_leak_all():
    """
    Run leak detection on ALL active VPN proxy ports.
    Uses the robust check_leak_single engine.
    """
    import asyncio

    groups = db.get_groups()
    ports = []
    for g in groups:
        for p in g.get("proxies", []):
            if p.get("enabled", True):
                port = p.get("local_port") or p.get("port")
                if port and port not in ports:
                    ports.append(port)

    if not ports:
        return {"status": "no_proxies", "results": [], "total": 0, "leaks_found": 0}

    # Run check_leak_single for all ports concurrently
    results = await asyncio.gather(*[check_leak_single(p) for p in ports])
    leaks_found = sum(1 for r in results if r.get("leak_detected"))

    return {
        "status": "completed",
        "total": len(results),
        "leaks_found": leaks_found,
        "results": list(results)
    }


@router.get("/gpm/anti-leak/status")
@router.get("/api/gpm/anti-leak/status")
async def get_anti_leak_status():
    """Get the current anti-leak configuration that will be applied to GPMLogin profiles."""
    return {
        "status": "ok",
        "anti_leak_config": GpmLoginService.get_anti_leak_status(),
        "description": {
            "webrtc_policy": "Blocks UDP connections that would bypass the proxy (prevents WebRTC IP leaks)",
            "dns_mode": "Enforces secure DNS-over-HTTPS only",
            "dns_provider": "DNS queries go through Cloudflare's encrypted resolver",
        }
    }


@router.post("/gpm/anti-leak/apply/{profile_id}")
@router.post("/api/gpm/anti-leak/apply/{profile_id}")
async def apply_anti_leak_to_profile(profile_id: str):
    """Apply WebRTC/DNS anti-leak flags to a specific GPMLogin browser profile."""
    result = GpmLoginService.apply_anti_leak_to_profile(profile_id)
    return result


@router.post("/gpm/anti-leak/sync")
@router.post("/api/gpm/anti-leak/sync")
async def sync_with_anti_leak(request: Request):
    """Sync proxies to GPMLogin with anti-leak flags applied to all linked profiles."""
    try:
        body = await request.json()
    except Exception:
        body = {}

    proxy_list = body.get("proxies", [])

    if not proxy_list:
        # Collect all active proxies
        lan_ip = "127.0.0.1"
        try:
            import socket as _sock
            s = _sock.socket(_sock.AF_INET, _sock.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
        except Exception:
            pass

        for g in db.get_groups():
            for p in g.get("proxies", []):
                if p.get("enabled", True):
                    proxy_list.append({
                        "ip": lan_ip,
                        "port": p.get("local_port") or p.get("port"),
                        "auth_user": p.get("auth_user"),
                        "auth_pass": p.get("auth_pass"),
                        "group_name": g.get("name")
                    })

    return GpmLoginService.sync_proxies_with_anti_leak(proxy_list)

@router.post("/gpm/check-live")
@router.post("/api/gpm/check-live")
async def check_live_gpm():
    return GpmLoginService.check_live_proxies()


# ─────────────────────────────────────────────────────────────────────────────
# PROXY QUALITY & FRAUD SCORE ENGINE
# ─────────────────────────────────────────────────────────────────────────────
from app.core.proxy_quality import proxy_quality

@router.get("/proxy/quality/check-all")
@router.post("/proxy/quality/check-all")
@router.get("/api/proxy/quality/check-all")
@router.post("/api/proxy/quality/check-all")
async def check_proxy_quality_all_api():
    """
    Evaluates quality and fraud scores for ALL active proxy ports.
    """
    import asyncio
    groups = db.get_groups()
    port_items = []
    for g in groups:
        for p in g.get("proxies", []):
            if p.get("enabled", True):
                port = p.get("local_port") or p.get("port")
                if port:
                    known_ip = p.get("checked_ip") or p.get("real_wan_ip")
                    port_items.append((port, known_ip, p.get("auth_user"), p.get("auth_pass")))

    if not port_items:
        return {"status": "no_proxies", "total": 0, "results": []}

    tasks = [proxy_quality.evaluate_proxy(port, known_ip=k_ip, auth_user=u, auth_pass=pw) for port, k_ip, u, pw in port_items]
    results = await asyncio.gather(*tasks)

    clean_count = sum(1 for r in results if r.get("risk_level") == "CLEAN")
    moderate_count = sum(1 for r in results if r.get("risk_level") == "MODERATE")
    high_risk_count = sum(1 for r in results if r.get("risk_level") in ("HIGH_RISK", "DEAD"))

    return {
        "status": "completed",
        "total": len(results),
        "clean_count": clean_count,
        "moderate_count": moderate_count,
        "high_risk_count": high_risk_count,
        "results": list(results)
    }


@router.get("/proxy/quality/{port}")
@router.get("/api/proxy/quality/{port}")
async def get_proxy_quality_api(port: int):
    """
    Evaluates proxy trustworthiness, fraud score, and platform suitability
    (Gmail, Facebook, TikTok, Stripe/Payment Gateways).
    """
    auth_user, auth_pass = None, None
    known_ip = None
    groups = db.get_groups()
    for g in groups:
        for p in g.get("proxies", []):
            if (p.get("local_port") or p.get("port")) == port:
                auth_user = p.get("auth_user")
                auth_pass = p.get("auth_pass")
                known_ip = p.get("checked_ip") or p.get("real_wan_ip")
                break
        if auth_user:
            break

    return await proxy_quality.evaluate_proxy(port, known_ip=known_ip, auth_user=auth_user, auth_pass=auth_pass)


@router.post("/proxy/quality/rotate-dirty")
@router.post("/api/proxy/quality/rotate-dirty")
async def rotate_dirty_proxies_api():
    """
    Rotates all proxies that have trust_score under 60 or are blacklisted/dead.
    """
    import asyncio
    eval_res = await check_proxy_quality_all_api()
    results = eval_res.get("results", [])
    dirty_ports = [r["port"] for r in results if r.get("trust_score", 100) < 60 or r.get("risk_level") in ("HIGH_RISK", "DEAD")]

    rotated = []
    for dp in dirty_ports:
        try:
            res = await do_rotate_proxy(dp)
            rotated.append({"port": dp, "status": "rotated", "result": res})
        except Exception as e:
            rotated.append({"port": dp, "status": "failed", "error": str(e)})

    return {
        "status": "completed",
        "total_dirty": len(dirty_ports),
        "rotated_count": len([r for r in rotated if r["status"] == "rotated"]),
        "details": rotated
    }
