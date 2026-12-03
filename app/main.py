import aiohttp
from aiohttp_socks import ProxyConnector
import os
import sys
import uvicorn
import asyncio
import time
from datetime import datetime
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.core.config import settings, STATIC_DIR
from app.core.database import db
from app.core.singbox import singbox_manager
from app.api.routes import router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Restore active proxy instances on start
    singbox_manager.restore_all(db)
    yield
    singbox_manager.stop_all()

app = FastAPI(
    title="OCProxy Manager",
    description="Unlimited Proxies via WireGuard VPN, IPv6 LAN, DCOM 4G/5G & SOCKS Bridge",
    version="2.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/")
async def read_root():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "OCProxy Manager v2.0 Backend Online"}

@app.get("/license.html")
async def read_license():
    lic_file = STATIC_DIR / "license.html"
    if lic_file.exists():
        return FileResponse(lic_file)
    return {"message": "License page"}


IP_CHECK_URLS = [
    "http://ip-api.com/json/?fields=status,query,country,countryCode",
    "http://api.ipify.org?format=json"
]

def parse_proxy_string(proxy_str: str):
    s = proxy_str.strip().replace("http://", "").replace("https://", "").replace("socks5://", "")
    user, password = None, None
    host, port = "127.0.0.1", 10000

    if "@" in s:
        auth_part, host_port = s.split("@", 1)
        if ":" in auth_part:
            user, password = auth_part.split(":", 1)
        else:
            user = auth_part
        hp_parts = host_port.split(":")
        host = hp_parts[0]
        port = int(hp_parts[1]) if len(hp_parts) > 1 and hp_parts[1].isdigit() else 80
    elif ":" in s:
        parts = s.split(":")
        if len(parts) == 4:
            host = parts[0]
            port = int(parts[1]) if parts[1].isdigit() else 80
            user = parts[2]
            password = parts[3]
        elif len(parts) >= 2:
            host = parts[0]
            port = int(parts[1]) if parts[1].isdigit() else 80

    return host, port, user, password

async def probe_url(session: aiohttp.ClientSession, url: str):
    try:
        async with session.get(url) as resp:
            if resp.status == 200:
                data = await resp.json(content_type=None)
                ip = data.get("query") or data.get("ip")
                if ip:
                    return {
                        "ip": ip,
                        "country": data.get("country", "United States"),
                        "country_code": (data.get("countryCode") or "us").lower()
                    }
    except Exception:
        pass
    return None

async def test_single_proxy(proxy_str: str, timeout_sec: float = 5.0, preferred_type: str = "auto") -> dict:
    host, port, user, password = parse_proxy_string(proxy_str)
    
    effective_host = host
    if host in ["0.0.0.0"]:
        effective_host = "127.0.0.1"

    now_str = datetime.now().strftime("%H:%M:%S")
    t0 = time.perf_counter()
    timeout = aiohttp.ClientTimeout(total=timeout_sec, connect=min(3.0, timeout_sec))

    detected_type = None
    res_data = None

    # 1. Try SOCKS5
    if preferred_type in ["auto", "socks5"]:
        if user and password:
            socks_url = f"socks5://{user}:{password}@{effective_host}:{port}"
        else:
            socks_url = f"socks5://{effective_host}:{port}"
        
        try:
            conn = ProxyConnector.from_url(socks_url)
            async with aiohttp.ClientSession(connector=conn, timeout=timeout) as session:
                for check_url in IP_CHECK_URLS:
                    res_data = await probe_url(session, check_url)
                    if res_data:
                        detected_type = "SOCKS5"
                        break
        except Exception:
            pass

    # 2. Try HTTP if not detected
    if not res_data and preferred_type in ["auto", "http"]:
        if user and password:
            http_url = f"http://{user}:{password}@{effective_host}:{port}"
        else:
            http_url = f"http://{effective_host}:{port}"

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for check_url in IP_CHECK_URLS:
                    try:
                        async with session.get(check_url, proxy=http_url) as resp:
                            if resp.status == 200:
                                data = await resp.json(content_type=None)
                                ip = data.get("query") or data.get("ip")
                                if ip:
                                    res_data = {
                                        "ip": ip,
                                        "country": data.get("country", "United States"),
                                        "country_code": (data.get("countryCode") or "us").lower()
                                    }
                                    detected_type = "HTTP"
                                    break
                    except Exception:
                        pass
        except Exception:
            pass

    latency_sec = round(time.perf_counter() - t0, 2)

    if res_data:
        return {
            "status": "live",
            "proxy": proxy_str,
            "real_ip": res_data["ip"],
            "country": res_data["country"],
            "country_code": res_data["country_code"],
            "type": detected_type or "SOCKS5",
            "latency": str(latency_sec),
            "check_time": now_str
        }
    else:
        return {
            "status": "die",
            "proxy": proxy_str,
            "real_ip": "-",
            "country": "-",
            "country_code": "",
            "type": "-",
            "latency": "-",
            "check_time": now_str
        }

@app.websocket("/ws/check-live")
async def ws_check_live(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("action") == "stop":
                break
            proxies = data.get("proxies", [])
            timeout_val = float(data.get("timeout", 5.0))
            p_type = data.get("proxy_type", "auto")
            concurrency = int(data.get("concurrency", 10))

            semaphore = asyncio.Semaphore(max(1, concurrency))

            async def worker(idx, p_str):
                async with semaphore:
                    res = await test_single_proxy(p_str, timeout_sec=timeout_val, preferred_type=p_type)
                    res["index"] = idx
                    await websocket.send_json(res)

            tasks = [worker(idx, p) for idx, p in enumerate(proxies)]
            await asyncio.gather(*tasks)
            await websocket.send_json({"type_msg": "done"})
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await websocket.send_json({"type_msg": "done"})
        except Exception:
            pass

def start_server():
    uvicorn.run(app, host="0.0.0.0", port=settings.port, log_level="info")

if __name__ == "__main__":
    start_server()
