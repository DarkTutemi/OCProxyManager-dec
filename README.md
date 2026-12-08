# OCProxy Manager v2.2

> Hệ thống quản lý, chuyển đổi và điều phối Proxy đa nguồn hiệu năng cao trên Windows (VPN WireGuard, IPv6 LAN, SOCKS-to-HTTP Bridge, DCOM 4G/5G), tích hợp Web UI, Check Live thời gian thực, Anti-Leak Shield, đánh giá chất lượng IP (Trust/Fraud Score) và đồng bộ trực tiếp sang **GPMLogin**.

---

## Mục lục

1. [Tổng quan kiến trúc](#1-tổng-quan-kiến-trúc)
2. [Tính năng chính](#2-tính-năng-chính)
3. [Cấu trúc thư mục dự án](#3-cấu-trúc-thư-mục-dự-án)
4. [Yêu cầu hệ thống & Môi trường](#4-yêu-cầu-hệ-thống--môi-trường)
5. [Cài đặt & Khởi chạy](#5-cài-đặt--khởi-chạy)
6. [Cấu hình & Lưu trữ dữ liệu](#6-cấu-hình--lưu-trữ-dữ-liệu)
7. [Chi tiết các phân hệ chức năng](#7-chi-tiết-các-phân-hệ-chức-năng)
8. [Tài liệu API (REST & WebSocket)](#8-tài-liệu-api-rest--websocket)
9. [Đóng gói executable (PyInstaller)](#9-đóng-gói-executable-pyinstaller)
10. [Lưu ý kỹ thuật & Giới hạn hiện tại](#10-lưu-ý-kỹ-thuật--giới-hạn-hiện-tại)
11. [Tài liệu chuyên sâu đi kèm](#11-tài-liệu-chuyên-sâu-đi-kèm)

---

## 1. Tổng quan kiến trúc

OCProxy Manager v2.2 vận hành theo mô hình **Web Control Plane (FastAPI + Uvicorn)** điều khiển **Data Plane (nhiều tiến trình `sing-box.exe` chạy song song)**. Mỗi proxy port là một tiến trình `sing-box` độc lập nhận file cấu hình JSON riêng trong `configs/`, giúp cô lập lỗi, bật/tắt hoặc xoay IP từng port tức thời mà không ảnh hưởng tới các port khác.

```mermaid
flowchart TB
    User["Trình duyệt / Client App / GPMLogin"] -->|"HTTP Dashboard :8000"| FastAPI["FastAPI Backend (app/main.py)"]
    User -->|"SOCKS5 / HTTP Proxy :10000+"| SingBox["Sing-Box Workers (sing-box.exe)"]

    subgraph Core ["Lõi điều phối (app/core & app/services)"]
        Routes["API Router (/api/*) - app/api/routes.py"]
        SB["SingBoxManager - app/core/singbox.py"]
        DB["Database JSON Thread-Safe - app/core/database.py"]
        Registry["ProviderServerRegistry - app/core/provider_servers.py"]
        Quality["ProxyQualityChecker - app/core/proxy_quality.py"]
        GPM["GpmLoginService - app/services/gpm_service.py"]
        IPv6["IPv6Service - app/services/ipv6_service.py"]
        DCOM["DcomService - app/services/dcom_service.py"]
        PIA["PIAService - app/services/pia_service.py"]
    end

    FastAPI --> Routes
    FastAPI -->|"/ws/check-live"| CheckLive["WebSocket Check Live Engine"]
    Routes --> SB
    Routes --> DB
    Routes --> Registry
    Routes --> Quality
    Routes --> GPM
    Routes --> IPv6
    Routes --> DCOM
    Routes --> PIA

    SB -->|"Sinh config & spawn process"| SingBox
    SingBox -->|"WireGuard Tunnel / Reject STUN"| VPN["ProtonVPN / PIA / Surfshark / Custom WG"]
    SingBox -->|"Direct Outbound"| IPv6Net["IPv6 LAN / DCOM Gateway"]
    SingBox -->|"SOCKS5 Upstream"| Upstream["External SOCKS5"]
    GPM -->|"MCP JSON-RPC :9495"| GPMLogin["GPMLogin Desktop Client"]
```

---

## 2. Tính năng chính

| Phân hệ | Mô tả chi tiết |
| :--- | :--- |
| **🌐 Proxy via VPN** | Tạo hàng loạt proxy local (`mixed`: hỗ trợ đồng thời HTTP & SOCKS5 trên cùng một port) đi qua WireGuard tunnel của **ProtonVPN** (2.096 server), **PIA** (493 server), **Surfshark** (363 server), **NordVPN**, hoặc file `.conf` WireGuard tùy chỉnh (`custom_wg`). Tự động phân bổ server tránh trùng IP (`server_usage`) và mở rộng sang khu vực khác nếu quốc gia được chọn không đủ số lượng server. |
| **🔄 Xoay IP tức thời & API ngoài** | Hỗ trợ xoay IP từng port qua Web UI hoặc HTTP GET/POST (`/api/rotate?port=10000`, `/api/proxies/{port}/rotate`) để tích hợp trực tiếp vào tool automation. Hỗ trợ cấu hình auto-rotate theo chu kỳ. |
| **📡 Proxy IPv6 LAN** | Liệt kê card mạng Windows qua `netsh interface ipv6 show interfaces`, sinh địa chỉ IPv6 ngẫu nhiên theo prefix `/64` (hoặc prefix tùy chỉnh), gán/xóa IPv6 trên interface và dựng proxy port qua `sing-box`. |
| **🌉 SOCKS to HTTP Bridge** | Chuyển đổi hàng loạt proxy SOCKS5 (hỗ trợ `host:port` và `host:port:user:pass`) sang chuẩn HTTP Proxy cục bộ để dùng cho các phần mềm hoặc trình duyệt không hỗ trợ SOCKS5 có xác thực. |
| **📱 DCOM 4G/5G (HiLink)** | Quét các gateway HiLink phổ biến (`192.168.8.1`, `192.168.0.1`, `192.168.1.1`, `192.168.100.1`, `192.168.9.1`) và gửi lệnh tắt/bật `mobile-dataswitch` để reset mạng đổi IP di động. *(Tab UI mặc định đang ẩn bằng CSS `display: none !important` trong `static/index.html`, API vẫn hoạt động).* |
| **⚡ Check Live thời gian thực** | Kết nối qua WebSocket `/ws/check-live`, kiểm tra bất đồng bộ với `asyncio.Semaphore`, tự dò giao thức **SOCKS5 → HTTP CONNECT**, trả về trạng thái `live`/`die`, WAN IP thực, quốc gia và độ trễ RTT thực tế tính bằng giây. |
| **🛡️ Anti-Leak Shield & Leak Test** | Rule chặn toàn bộ các domain STUN phổ biến (`stun.l.google.com`, `stun.cloudflare.com`, `global.stun.twilio.com`, ...) ở tầng `sing-box` để ngăn rò rỉ WebRTC; endpoint `/api/leak/check/{port}` và `/api/leak/check-all` kiểm tra IP thực qua `rdns=True`. |
| **📊 Đánh giá chất lượng IP (Trust / Fraud Score)** | Kiểm tra DNSBL (`zen.spamhaus.org`, `b.barracudacentral.org`, `dnsbl.sorbs.net`), truy vấn ASN/ISP (`ip-api.com`, fallback `ipwho.is`), chấm điểm `trust_score` (0–100), phân loại mức độ rủi ro (`CLEAN`, `MODERATE`, `HIGH_RISK`, `DEAD`), gợi ý mức độ phù hợp cho **Gmail, Facebook/Instagram, TikTok, Stripe/PayPal**, và hỗ trợ xoay hàng loạt IP bẩn (`/api/proxy/quality/rotate-dirty`). |
| **🧩 Đồng bộ GPMLogin + Anti-Leak** | Kết nối trực tiếp với GPMLogin qua MCP JSON-RPC (`http://127.0.0.1:9495/mcp`) để tạo/cập nhật proxy hàng loạt theo IP LAN, gắn tag `anti-leak-protected` và chèn flag chống rò rỉ WebRTC/DoH (`disable_non_proxied_udp`, `dnsOverHttps`) vào profile trình duyệt. |

---

## 3. Cấu trúc thư mục dự án

```text
OCProxyManager/
├── run.py                          # Entry point khởi chạy Uvicorn & tự mở trình duyệt
├── OCProxyManager.spec             # Cấu hình PyInstaller đóng gói thành file .exe
├── sing-box.exe                    # Core proxy engine (Go 1.25.6 windows/amd64)
├── wintun.dll                      # Driver mạng TUN đi kèm sing-box
│
├── app/
│   ├── main.py                     # Khởi tạo FastAPI, lifespan (restore/stop), WebSocket /ws/check-live
│   ├── api/
│   │   └── routes.py               # Toàn bộ REST API endpoints (/api/*)
│   ├── core/
│   │   ├── config.py               # Quản lý đường dẫn (BASE_DIR, DATA_DIR, CONFIGS_DIR) & settings.json
│   │   ├── database.py             # Thread-safe JSON database (data/db.json) + chuẩn hóa schema
│   │   ├── licensing.py            # LicenseManager (offline Special Tier 2, HWID SHA-256)
│   │   ├── provider_servers.py     # Nạp danh sách server VPN & thuật toán chọn server chống trùng IP
│   │   ├── proxy_quality.py        # ProxyQualityChecker (DNSBL, ASN Intel, Trust/Fraud Score)
│   │   └── singbox.py              # SingBoxManager: sinh JSON config & quản lý subprocess sing-box
│   └── services/
│       ├── auto_rotate.py          # AutoRotateScheduler (vòng lặp kiểm tra chu kỳ xoay IP)
│       ├── dcom_service.py         # Quét & xoay IP modem USB 4G/5G Huawei HiLink
│       ├── gpm_service.py          # Tích hợp GPMLogin MCP (port 9495) & Anti-Leak flags
│       ├── ipv6_service.py         # Quản lý interface IPv6 Windows & sinh IPv6 ngẫu nhiên
│       └── pia_service.py          # Sinh cặp khóa X25519 WireGuard & lấy token/region PIA
│
├── core/
│   └── licensing.py                # Module license độc lập phục vụ override bản gốc
│
├── static/
│   ├── index.html                  # Giao diện Dashboard chính (Single-page Tailwind/JS, v2.2)
│   ├── license.html                # Giao diện kích hoạt bản quyền
│   └── *.ico / *.png               # Biểu tượng & bộ nhận diện OCProxy
│
├── data/
│   ├── resources/
│   │   ├── servers/                # Danh sách node JSON: protonvpn.json, pia.json, surfshark.json
│   │   └── pia_ovpn/               # Tập cấu hình OpenVPN & chứng chỉ của PIA
│   ├── db.json                     # (Runtime, bị gitignore) Dữ liệu accounts, groups, bridges, dcom
│   ├── settings.json               # (Runtime, bị gitignore) Cấu hình port, auto_startup, tray
│   └── app.log                     # (Runtime, bị gitignore) File nhật ký hệ thống
│
├── configs/                        # (Runtime, bị gitignore) Config JSON sinh cho từng instance sing-box
├── decompli/                       # Hiện vật dịch ngược & tái dựng từ bản Nuitka gốc
└── *.md                            # Bộ tài liệu phân tích & thiết kế chi tiết từng module
```

---

## 4. Yêu cầu hệ thống & Môi trường

- **Hệ điều hành:** Windows 10 / Windows 11 (x64). Cần quyền phù hợp nếu thao tác gán địa chỉ IPv6 lên card mạng hệ thống (`netsh`).
- **Python:** **Python 3.11** (khuyến nghị `3.11.9` 64-bit).
- **Binary lõi:** `sing-box.exe` và `wintun.dll` đặt cùng thư mục gốc (`BASE_DIR`).
- **Thư viện Python chính (đã kiểm chứng trên môi trường chạy):**
  - `fastapi` (`0.141.1`)
  - `uvicorn` (`0.52.4`)
  - `aiohttp` (`3.14.3`)
  - `aiohttp-socks` (`0.12.0`)
  - `cryptography` (`50.0.1`)
  - `pydantic` (`2.13.5`)
  - Các gói phụ trợ cho build/desktop nếu đóng gói: `pystray`, `pillow`, `wmi`, `pywin32`, `psutil`, `requests`, `jinja2`, `pyyaml`, `schedule`, `python-dotenv`.

---

## 5. Cài đặt & Khởi chạy

### Bước 1: Cài đặt dependencies

```powershell
py -3.11 -m pip install fastapi uvicorn aiohttp aiohttp-socks cryptography pydantic requests psutil pyyaml jinja2 schedule python-dotenv pystray pillow pywin32 wmi
```

### Bước 2: Đảm bảo binary lõi

Đảm bảo hai tệp sau nằm ngay tại thư mục gốc của project (`OCProxyManager/`):
- `sing-box.exe`
- `wintun.dll`

### Bước 3: Khởi chạy ứng dụng

```powershell
py -3.11 run.py
```

Khi khởi chạy thành công:
- Backend lắng nghe tại `http://0.0.0.0:8000` (hoặc port cấu hình trong `data/settings.json`).
- Trình duyệt mặc định sẽ tự động mở `http://localhost:8000/`.
- Tài liệu API tương tác (Swagger UI) có tại `http://localhost:8000/docs`.
- Trong sự kiện `lifespan` của FastAPI, hệ thống tự gọi `singbox_manager.restore_all(db)` để khôi phục toàn bộ proxy VPN và Bridge đang bật (`enabled: true`) từ `data/db.json`, và tự `stop_all()` khi tắt server.

---

## 6. Cấu hình & Lưu trữ dữ liệu

### 6.1. Cấu hình hệ thống (`data/settings.json`)

File này do `app/core/config.py` quản lý tự động:

```json
{
  "port": 8000,
  "auto_startup": false,
  "auto_start": false,
  "minimize_to_tray": true
}
```

| Khóa | Mặc định | Ý nghĩa |
| :--- | :--- | :--- |
| `port` | `8000` | Cổng HTTP cho Web UI và REST/WebSocket API. |
| `auto_startup` / `auto_start` | `false` | Cờ tự khởi động cùng hệ thống. |
| `minimize_to_tray` | `true` | Thu nhỏ xuống khay hệ thống. |

### 6.2. Cơ sở dữ liệu runtime (`data/db.json`)

File được khóa bằng `threading.RLock()` trong `app/core/database.py` gồm 5 nhánh chính:
- `accounts`: Danh sách tài khoản VPN đã nạp (PIA username/password/token hoặc WireGuard `private_key`, `public_key`, `server_ip`, `address`, `config_content`).
- `groups`: Nhóm proxy VPN cùng mảng `proxies` (gồm `local_port`, `server_ip`, `private_key`, `public_key`, `auth_user`, `auth_pass`, `status`, `enabled`, `auto_rotate`, `interval`).
- `bridges`: Danh sách cầu nối SOCKS-to-HTTP (`local_port`, `upstream_socks`, thông tin auth, trạng thái).
- `dcom_proxies`: Danh sách proxy DCOM 4G/5G (`local_port`, `gateway`, `auto_rotate`).
- `server_usage`: Bộ đếm số lần sử dụng của từng IP server (`{ "ip": count }`) để ưu tiên chia tải đều và hạn chế trùng IP giữa các port.

> ⚠️ **Bảo mật:** `data/db.json` và `configs/*.json` chứa khóa bí mật WireGuard (`private_key`) và thông tin xác thực proxy/VPN. Cả hai đã được đưa vào `.gitignore` — **không commit lên repository công khai**.

---

## 7. Chi tiết các phân hệ chức năng

### 7.1. Proxy via VPN (`app/core/singbox.py` & `app/core/provider_servers.py`)

1. Người dùng nhập tài khoản PIA hoặc dán nội dung file `.conf` WireGuard (`[Interface]` / `[Peer]`) của ProtonVPN, Surfshark, NordVPN hoặc Custom WireGuard (`parse_wg_conf`).
2. Khi tạo nhóm proxy (`POST /api/groups`), `ProviderServerRegistry.select_servers()` đọc dữ liệu node từ `data/resources/servers/<provider>.json`:
   - Lọc theo quốc gia (`country_code` / `country`) và `vpn_type` (`wireguard` cần có `wgpubkey`).
   - Nếu số lượng server tại quốc gia yêu cầu ít hơn `count`, hệ thống tự động lấy bổ sung từ các quốc gia khác để đảm bảo không trùng IP và trả về thông báo `warning`.
   - Sắp xếp ưu tiên server có `server_usage` thấp nhất và không nằm trong `exclude_ips`.
3. `SingBoxManager.generate_vpn_config()` sinh file `configs/vpn-<port>.json`:
   - **Inbound:** `type: "mixed"` trên `0.0.0.0:<port>` (dùng chung được cho cả HTTP và SOCKS5, có hỗ trợ `users` nếu bật auth).
   - **Endpoint:** `type: "wireguard"`, `allowed_ips: ["0.0.0.0/0", "::/0"]`.
   - **Route rules:** Chặn 12 domain STUN phổ biến bằng `action: "reject"` trước khi đẩy toàn bộ lưu lượng còn lại qua `wg-out`.

### 7.2. Check Live Engine (`app/main.py` — `/ws/check-live`)

1. Client gửi JSON qua WebSocket:
   ```json
   {
     "action": "start",
     "proxies": ["127.0.0.1:10000", "ip:port:user:pass"],
     "concurrency": 10,
     "timeout": 5.0,
     "proxy_type": "auto"
   }
   ```
2. Backend chuẩn hóa định dạng (`ip:port`, `ip:port:user:pass`, `user:pass@ip:port`, quy đổi `0.0.0.0` $\rightarrow$ `127.0.0.1`).
3. Giới hạn luồng đồng thời bằng `asyncio.Semaphore(concurrency)`.
4. Dò 2 pha (`proxy_type="auto"`):
   - **Pha 1:** Thử `socks5://` qua `aiohttp_socks.ProxyConnector`.
   - **Pha 2:** Nếu pha 1 thất bại, tự động fallback sang `http://` qua `aiohttp`.
5. Gọi lần lượt `http://ip-api.com/json/?fields=status,query,country,countryCode` và `http://api.ipify.org?format=json` để xác nhận HTTP 200 và lấy `real_ip`, `country`, `country_code`, `type` (`SOCKS5`/`HTTP`) và `latency` (đo bằng `time.perf_counter()`).

### 7.3. Proxy Quality & Fraud Score (`app/core/proxy_quality.py`)

Quy trình chấm điểm một proxy port qua `ProxyQualityChecker.evaluate_proxy()`:
1. Lấy Exit IP (dùng `known_ip` hoặc probe qua SOCKS5 `rdns=True` / HTTP fallback).
2. Truy vấn thông tin ASN/ISP từ `http://ip-api.com/json/<ip>` (fallback `http://ipwho.is/<ip>`, cache trong RAM 1 giờ).
3. Kiểm tra blacklist DNSBL đồng thời trên 3 danh sách: `zen.spamhaus.org`, `b.barracudacentral.org`, `dnsbl.sorbs.net`.
4. Tính điểm `trust_score` (khởi đầu `100`, giới hạn `[5, 100]`):
   - Hosting / Datacenter ASN: `-35đ`
   - Cờ Proxy / VPN (`proxy=true`): `-15đ`
   - Dính DNSBL Blacklist: `-40đ`
   - IP Mobile (`mobile=true`): `+10đ`
   - `fraud_score = 100 - trust_score`
5. Phân tầng rủi ro & khuyến nghị nền tảng:
   - `CLEAN`: Không dính blacklist, `trust_score >= 75`, không phải hosting.
   - `MODERATE`: `50 <= trust_score < 75` hoặc là IP hosting/datacenter.
   - `HIGH_RISK`: Dính blacklist hoặc `trust_score < 50`.
   - Đánh giá riêng cho 4 nhóm nền tảng: `gmail`, `facebook`, `tiktok`, `payments`.

### 7.4. Đồng bộ GPMLogin & Anti-Leak (`app/services/gpm_service.py`)

Giao tiếp với GPMLogin đang chạy tại `127.0.0.1:9495` thông qua:
- Kiểm tra kết nối: `GET http://127.0.0.1:9495/api/v1/proxies?page=1&page_size=1`
- Gọi công cụ MCP (`POST http://127.0.0.1:9495/mcp`): `list_proxies`, `create_proxy`, `update_proxy`, `get_profile`, `update_profile`.
- Khi đồng bộ kèm Anti-Leak (`/api/gpm/anti-leak/sync` hoặc `/api/gpm/anti-leak/apply/{profile_id}`), chèn các cờ bảo vệ trình duyệt Chromium:
  - `"webRtcIpHandlingPolicy": "disable_non_proxied_udp"`
  - `"dnsMode": "secure"`, `"dnsOverHttps": True`, `"dnsOverHttpsProvider": "https://1.1.1.1/dns-query"`
  - `"disableWebRtcHwDecoding": True`, `"disableWebRtcHwEncoding": True`

---

## 8. Tài liệu API (REST & WebSocket)

Toàn bộ REST routes được gắn dưới prefix `/api` (lưu ý một số route hỗ trợ alias `/api/api/...` để tương thích ngược với client cũ).

### 8.1. Hệ thống, Cài đặt & Bản quyền

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` | `/` | Trả về giao diện Dashboard (`static/index.html`) |
| `GET` | `/license.html` | Trả về trang bản quyền (`static/license.html`) |
| `GET` | `/api/system/status` | Trạng thái hệ thống, LAN IP, tổng group/proxy, số process `sing-box` đang chạy, trạng thái license |
| `GET` | `/api/system/recovery-status` | Trạng thái khôi phục hệ thống |
| `POST` | `/api/system/clean` | Dừng toàn bộ `sing-box` và xóa toàn bộ file trong `configs/*.json` |
| `POST` | `/api/system/factory-reset` | Dừng toàn bộ proxy và reset trắng `data/db.json` |
| `POST` | `/api/system/enable-whpx` | Trả trạng thái sẵn sàng của WHPX |
| `GET` / `DELETE` | `/api/system/logs` | Đọc (`?lines=150`) hoặc xóa sạch `data/app.log` |
| `GET` / `POST` | `/api/settings` | Đọc / cập nhật `port`, `auto_startup`, `minimize_to_tray` |
| `GET` | `/api/license-status` | Lấy trạng thái bản quyền & HWID |
| `POST` | `/api/activate` | Kích hoạt bản quyền |

### 8.2. Tài khoản VPN & Máy chủ

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` / `POST` | `/api/accounts` | Lấy danh sách hoặc thêm tài khoản (`pia`, `protonvpn`, `nordvpn`, `surfshark`, `custom_wg`) |
| `POST` | `/api/accounts/check-all` | Kiểm tra trạng thái toàn bộ tài khoản |
| `POST` | `/api/accounts/{account_id}/check` | Kiểm tra một tài khoản theo `id` hoặc `username` |
| `DELETE` | `/api/accounts/{account_id}` | Xóa tài khoản |
| `GET` | `/api/servers/countries?provider=protonvpn` | Thống kê danh sách quốc gia và số lượng server theo provider |

### 8.3. Nhóm Proxy VPN & Xoay IP

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` / `POST` | `/api/groups` | Lấy danh sách hoặc khởi tạo nhóm proxy VPN (`start_port`, `count`, `country`, `protocol`, `auth_enabled`, ...) |
| `POST` | `/api/groups/{group_name}/stop` | Dừng toàn bộ proxy trong nhóm (hoặc `ALL`) |
| `DELETE` | `/api/groups/{group_name}` | Dừng process và xóa nhóm (hoặc xóa tất cả nếu truyền `all`/`*`) |
| `GET` | `/api/proxies/{port}` | Lấy thông tin chi tiết một proxy port |
| `POST` | `/api/proxies/{port}/toggle` | Bật/tắt một proxy port |
| `GET` / `POST` | `/api/proxies/{port}/rotate` | Xoay sang server/IP khác cho port chỉ định |
| `GET` / `POST` | `/api/rotate?port=10000` | API rút gọn để tool ngoài gọi xoay IP nhanh theo query `port` hoặc `proxy` |
| `POST` | `/api/proxies/{port}/auto-rotate` | Bật/tắt auto-rotate và đặt `interval` (giây) cho port |
| `DELETE` | `/api/proxies/{port}` | Dừng và xóa proxy port khỏi nhóm |

### 8.4. Proxy IPv6, Bridge & DCOM

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `GET` | `/api/v6/interfaces` | Liệt kê card mạng IPv6 qua `netsh` |
| `POST` | `/api/v6/select-interface` | Chọn interface mạng IPv6 |
| `POST` | `/api/v6/custom-prefix` | Đặt prefix IPv6 tùy chỉnh |
| `GET` / `POST` | `/api/v6/groups` | Lấy hoặc tạo nhóm proxy IPv6 |
| `POST` | `/api/v6/groups/toggle` | Bật/tắt nhóm proxy IPv6 |
| `POST` | `/api/v6/groups/{group_name}/rotate` | Sinh lại dải IPv6 mới cho cả nhóm |
| `POST` | `/api/v6/proxy/rotate` | Sinh một địa chỉ IPv6 ngẫu nhiên theo prefix |
| `DELETE` | `/api/v6/groups/{group_name}` | Xóa nhóm proxy IPv6 |
| `GET` / `POST` / `DELETE` | `/api/bridges` | Quản lý danh sách cầu nối SOCKS $\rightarrow$ HTTP |
| `POST` / `DELETE` | `/api/bridges/{bridge_id}/toggle`, `/{bridge_id}` | Bật/tắt hoặc xóa một bridge |
| `GET` | `/api/dcom/scan` | Quét modem USB 4G/5G HiLink trên các gateway phổ biến |
| `GET` / `POST` / `DELETE` | `/api/dcom` | Quản lý danh sách proxy DCOM |
| `POST` | `/api/dcom/{dcom_id}/rotate` | Reset kết nối di động trên HiLink để đổi IP |

### 8.5. Check Live, Leak Test, Quality Score & GPMLogin

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `WS` | `/ws/check-live` | WebSocket stream kiểm tra live/die, WAN IP, quốc gia, loại giao thức và độ trễ |
| `GET` | `/api/leak/check/{port}` | Kiểm tra IP thoát (`rdns=True`), giao thức và trạng thái WebRTC/DNS leak của 1 port |
| `GET` | `/api/leak/check-all` | Kiểm tra rò rỉ đồng loạt tất cả proxy đang bật |
| `GET` / `POST` | `/api/proxy/quality/check-all` | Chấm điểm Trust/Fraud Score và đánh giá nền tảng cho tất cả proxy đang bật |
| `GET` | `/api/proxy/quality/{port}` | Chấm điểm chi tiết Trust/Fraud Score cho một port |
| `POST` | `/api/proxy/quality/rotate-dirty` | Tự động xoay IP cho mọi proxy có `trust_score < 60` hoặc `HIGH_RISK` / `DEAD` |
| `GET` | `/api/gpm/status` | Kiểm tra kết nối tới GPMLogin (port `9495`) |
| `POST` | `/api/gpm/sync` | Đồng bộ các proxy đang chạy sang GPMLogin |
| `GET` / `POST` | `/api/gpm/proxies`, `/api/gpm/check-live` | Lấy danh sách & trạng thái live của proxy trong GPMLogin |
| `GET` | `/api/gpm/anti-leak/status` | Xem cấu hình cờ Anti-Leak sẽ áp dụng cho GPMLogin |
| `POST` | `/api/gpm/anti-leak/apply/{profile_id}` | Áp dụng cờ chống rò rỉ WebRTC/DoH lên 1 profile GPMLogin |
| `POST` | `/api/gpm/anti-leak/sync` | Đồng bộ proxy sang GPMLogin kèm áp dụng cờ Anti-Leak |

---

## 9. Đóng gói executable (PyInstaller)

Dự án đi kèm file cấu hình [OCProxyManager.spec](OCProxyManager.spec) để đóng gói `run.py` cùng `static/` và `data/resources/` thành một file `.exe`:

```powershell
py -3.11 -m PyInstaller OCProxyManager.spec --clean
```

> Lưu ý: Sau khi đóng gói, khi chạy file `.exe` cần đặt `sing-box.exe` và `wintun.dll` ở **cùng thư mục chứa `.exe`**, vì khi `sys.frozen` là `True`, `app/core/config.py` lấy `BASE_DIR = Path(sys.executable).resolve().parent`.

---

## 10. Lưu ý kỹ thuật & Giới hạn hiện tại

Các điểm dưới đây được ghi nhận trực tiếp từ mã nguồn hiện tại để người phát triển nắm rõ khi vận hành hoặc nâng cấp:

1. **Chạy trực tiếp qua Python vs file đóng gói UPX:** Nếu build `.exe` bằng `OCProxyManager.spec` với `upx=True` và chạy trong thư mục chứa sẵn các `.dll`/`.pyd` từ bản cũ, PyInstaller onefile có thể xung đột thư viện và crash `0xC0000005` tại `python311.dll`. Cách chạy ổn định nhất trên máy dev là `py -3.11 run.py` (hoặc tắt `upx=False` và chạy `.exe` trong thư mục sạch chỉ gồm `OCProxyManager.exe`, `sing-box.exe`, `wintun.dll`, `data/`, `static/`).
2. **Header CSP lớn khi check một số website:** `app/main.py` (`test_single_proxy`) và `proxy_quality.py` đang dùng `aiohttp.ClientSession` với `max_line_size` mặc định (`8190 bytes`) để gọi `ip-api.com` / `api.ipify.org`. Nếu mở rộng Check Live theo URL tùy chỉnh tới các site có header `Content-Security-Policy` rất dài (như `fr.ixl.com`), cần cấu hình `aiohttp.ClientSession(max_line_size=65536, max_field_size=65536)` để tránh lỗi `400 Got more than 8190 bytes`.
3. **Trình tự giữ WireGuard config khi `restore_all`:** `SingBoxManager.restore_all()` trong `app/core/singbox.py` hiện gọi `generate_vpn_config()` với `local_ip="10.2.0.2/32"` và `server_port=51820` mặc định; nếu dùng provider khác yêu cầu địa chỉ interface hoặc cổng riêng, cần lưu và đọc `local_ip` / `server_port` từ từng proxy object.
4. **Dữ liệu IPv6 lưu trong RAM:** Các nhóm trong `IPv6Service.groups` hiện lưu trong bộ nhớ (`ipv6_service.py`) chứ chưa ghi vào `data/db.json`, nên sẽ mất khi restart server.
5. **Auto-Rotate Scheduler (`app/services/auto_rotate.py`):** Vòng lặp kiểm tra chu kỳ hiện cập nhật mốc `last_rotated` và lưu `db.json`, chưa tự kích hoạt `do_rotate_proxy(port)` (và chưa được spawn trong `lifespan` của `app/main.py`); xoay IP hiện chạy qua API `/api/rotate` hoặc `/api/proxies/{port}/rotate`.
6. **System Tray & `data/app.log`:** `run.py` hiện khởi chạy Uvicorn dạng console + mở trình duyệt; các endpoint `/api/system/logs` đọc `data/app.log` nếu có process/logger ghi vào file này.
7. **Token/Port GPMLogin cố định:** `app/services/gpm_service.py` kết nối tới `http://127.0.0.1:9495` với `GPM_AUTH` token cấu hình sẵn trong mã nguồn.

---

## 11. Tài liệu chuyên sâu đi kèm

Trong repository có sẵn bộ tài liệu phân tích kiến trúc chi tiết từng thành phần:

- [REBUILD_PROMPT.md](REBUILD_PROMPT.md) — Đặc tả kiến trúc tái dựng toàn hệ thống OCProxy Manager.
- [ProxyviaVPN.md](ProxyviaVPN.md) — Kiến trúc luồng tạo & điều phối VPN Proxy (`sing-box` + WireGuard).
- [ProxyIPv6.md](ProxyIPv6.md) — Cơ chế sinh & gán proxy IPv6 LAN trên Windows.
- [SockstoHTTP.md](SockstoHTTP.md) — Kiến trúc cầu nối chuyển đổi SOCKS5 sang HTTP Proxy.
- [CheckLive.md](CheckLive.md) — Chi tiết bộ máy dò giao thức & kiểm tra live/die thời gian thực qua WebSocket.
- [NhatKyXoayIP.md](NhatKyXoayIP.md) — Thiết kế nhật ký xoay IP và cơ chế lọc/theo dõi.
- [CaiDatVaTaiKhoan.md](CaiDatVaTaiKhoan.md) — Quy trình quản lý tài khoản VPN và cấu hình hệ thống.
- [REPORT.md](REPORT.md) — Báo cáo phân tích kỹ thuật và dịch ngược bản gốc.
