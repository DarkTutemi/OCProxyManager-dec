# MASTER BLUEPRINT & PROMPT TÁI CẤU TRÚC TOÀN BỘ HỆ THỐNG OCProxy Manager
**Dự án: OCProxy Manager v2.2 — High-Performance Multi-WAN VPN, IPv6 LAN, SOCKS Bridge & Proxy Management Ecosystem**

---

> [!IMPORTANT]
> **Mục đích tài liệu:** Tài liệu này chứa trọn vẹn đặc tả kiến trúc kỹ thuật (System Architecture Specification), logic nghiệp vụ (Business Logic), cấu trúc thư mục, luồng dữ liệu (Data Flow) và thuật toán cốt lõi của toàn bộ công cụ **OCProxyManager**. Được chia nhỏ thành **10 Task độc lập theo phương pháp TDD (Test-Driven Development)**, mỗi task đều có **Prompt thực thi** và **Prompt kiểm thử (Verification Prompt)** chi tiết để một kỹ sư phần mềm hoặc AI có thể tự động viết lại 100% ứng dụng mà không bị sót bất kỳ tính năng nào.

---

# PHẦN 1: TỔNG QUAN HỆ THỐNG & CÔNG NGHỆ CỐT LÕI (TECH STACK)

### 1. Công Nghệ & Nền Tảng
* **Ngôn ngữ Backend:** Python 3.11+ (kiến trúc thuần Asynchronous Non-blocking I/O).
* **Web Framework:** `FastAPI` + `Uvicorn` (kết hợp RESTful API và hai chiều WebSocket).
* **Lõi Định Tuyến Mạng (Network Core):** `sing-box` (Engine mã nguồn mở viết bằng Go siêu nhẹ, quản lý qua tiến trình con `subprocess.Popen`).
* **Thư viện Kiểm thử & Kết nối:** `aiohttp`, `aiohttp-socks`, `pydantic v2`, `psutil`.
* **Giao diện Người dùng (Frontend):** Single-Page Application (SPA) viết bằng HTML5, CSS thuần (Glassmorphism Dark Theme hiện đại, TailwindCSS utility classes) và Vanilla JavaScript tương tác DOM trực tiếp không qua build step phức tạp.
* **Tích Hợp Hệ Điều Hành Windows:** Windows Registry API (`winreg`), Windows Netsh CLI (`netsh interface ipv6`), Windows Hypervisor Platform (WHPX), System Tray (`pystray`).

---

### 2. Cấu Trúc Thư Mục Chuẩn (Project Structure)
```text
OCProxyManager/
├── run.py                          # File thực thi khởi chạy chính, mở trình duyệt tự động
├── sing-box.exe                    # Lõi chuyển tiếp proxy nhị phân (v1.8.0 trở lên)
├── data/                           # Thư mục lưu trữ trạng thái & cấu hình (Local JSON DB)
│   ├── db.json                     # Database chứa accounts, groups, bridges, server_usage
│   ├── settings.json               # Cấu hình port, auto_startup, minimize_to_tray
│   └── app.log                     # Nhật ký hoạt động & lỗi hệ thống xoay vòng
├── configs/                        # Thư mục chứa các file .json runtime của sing-box
├── app/                            # Mã nguồn backend chính
│   ├── main.py                     # Khởi tạo FastAPI app, lifespan, CORS, WebSockets
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes.py               # Toàn bộ router REST endpoints
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py               # Quản lý hằng số, đường dẫn PATH và Settings
│   │   ├── database.py             # Lớp quản lý db.json tự động đồng bộ thread-safe
│   │   ├── licensing.py            # Quản lý kiểm tra bản quyền thiết bị (License Key)
│   │   ├── singbox.py              # Bộ quản lý tiến trình con & sinh cấu hình sing-box
│   │   ├── provider_servers.py     # Cơ sở dữ liệu danh mục máy chủ VPN & giải thuật Unique Real IP
│   │   └── tray_icon.py            # Quản lý biểu tượng khay hệ thống Windows
│   └── services/
│       ├── __init__.py
│       ├── pia_service.py          # Service xác thực & lấy WireGuard token API (PIA, Nord, etc.)
│       └── ipv6_service.py         # Service quét card mạng, gán IPv6 qua netsh
└── static/                         # Giao diện web người dùng
    ├── index.html                  # Giao diện Dashboard SPA toàn diện
    ├── license.html                # Giao diện kích hoạt bản quyền
    ├── app.ico / favicon.ico       # Tài nguyên đồ họa
    └── logo.png / banner.png
```

---

# PHẦN 2: CHI TIẾT LOGIC 7 PHÂN HỆ CỐT LÕI (CORE SUBSYSTEMS)

### Phân hệ 1: Lõi Quản Lý Sing-box Subprocess (`app/core/singbox.py`)
1. **Khởi tạo tiến trình:** Quản lý một `dict` lưu trữ các tiến trình con `processes: Dict[str, subprocess.Popen]`. Mỗi instance đại diện cho một cổng proxy hoặc một bridge.
2. **Sinh cấu hình JSON động:**
   * **Inbound:** Khối `inbounds` luôn lắng nghe trên `0.0.0.0:{port}` với loại giao thức `mixed` (hỗ trợ đồng thời cả HTTP và SOCKS5) hoặc `http`.
   * **Outbound WireGuard:** Cấu hình khóa `type: "wireguard"`, `server`, `server_port`, `private_key`, `peer_public_key`, `local_address` (`10.0.0.2/32`), `mtu: 1420`.
   * **Outbound SOCKS5:** Cấu hình khóa `type: "socks"`, trỏ tới upstream server kèm thông tin xác thực user/pass.
   * **Outbound Direct IPv6:** Cấu hình khóa `type: "direct"`, gán `inet6_address: "{ipv6_address}"` để buộc gói tin đi ra từ IP nguồn tương ứng.
3. **Thu hồi tài nguyên:** Khi dừng proxy, gửi tín hiệu `terminate()`, đợi 1.5s, nếu không dừng thì gọi `kill()`, sau đó xóa file cấu hình JSON tạm trong `configs/`.

---

### Phân hệ 2: Proxy via VPN & Bộ Điều Phối Multi-WAN Unique IP (`app/core/provider_servers.py`)
1. **Thuật toán đảm bảo 100% Unique Real WAN IP:**
   * Mỗi server VPN có một địa chỉ IP Public ra ngoài Internet (`Real WAN IP`).
   * Khi người dùng tạo một nhóm gồm $N$ proxy (ví dụ: 10 proxy), hệ thống duyệt qua danh sách máy chủ của quốc gia được chọn.
   * Sử dụng thuật toán `select_servers(provider, country, count)`: Lọc toàn bộ các server có `server_ip` (hoặc WAN IP) chưa bị chiếm dụng bởi bất kỳ proxy nào đang chạy trên toàn hệ thống.
   * Nếu số lượng server khả dụng nhiều hơn $N$: Lấy ngẫu nhiên $N$ server khác nhau hoàn toàn.
   * Nếu số lượng server ít hơn $N$: Báo cảnh báo hoặc xoay vòng sau khi đã sử dụng hết toàn bộ IP độc nhất.
2. **Cơ chế Xoay IP (Rotation Engine):**
   * **Xoay thủ công (Manual):** Endpoint `/api/proxies/{port}/rotate` dừng tiến trình cũ trên cổng đó, chọn một server VPN mới trong cùng quốc gia (khác IP hiện tại), tạo file cấu hình mới và khởi chạy lại `sing-box`.
   * **Xoay tự động (Auto Countdown):** Mỗi card proxy lưu trường `auto_rotate: true/false`, `interval_minutes` (5, 10, 15, 30, 60 phút) và `last_rotated: timestamp`. Frontend chạy bộ đếm lùi, khi về 0 sẽ tự động gọi API rotate.
   * **Xoay qua URL API:** Hỗ trợ link webhook dạng `http://localhost:8000/api/rotate?port=10000` để các phần mềm bên ngoài (MMO tool, anti-detect browser) chủ động ra lệnh đổi IP.

---

### Phân hệ 3: Proxy IPv6 Subnet Generator (`app/services/ipv6_service.py`)
1. **Quét Card Mạng:** Thực thi lệnh `netsh interface ipv6 show addresses` và PowerShell `Get-NetIPAddress` để phát hiện Card mạng đang kết nối Internet và Subnet Prefix IPv6 được nhà mạng cấp (thường là `/64` dạng `2402:800:6xxx:xxxx::/64` hoặc `/48`).
2. **Sinh Địa Chỉ IPv6 Hàng Loạt:**
   * Cố định phần tiền tố Network Prefix (64-bit đầu).
   * Tạo ngẫu nhiên hoặc tuần tự phần Interface Identifier (64-bit sau) bằng thuật toán mã hóa ngẫu nhiên an toàn (`secrets.token_hex(4)` chia thành 4 nhóm hextet `xxxx:xxxx:xxxx:xxxx`).
3. **Gán Vào Card Mạng Windows:**
   * Thực thi lệnh: `netsh interface ipv6 add address interface="{interface_name}" address={ipv6_addr}/64 type=unicast validlifetime=infinite preferredlifetime=infinite`.
4. **Ánh Xạ Vào Sing-box:**
   * Mỗi cổng IPv4 cục bộ (`127.0.0.1:20000..20xxx`) được ánh xạ tới một Outbound Direct gắn chặt với một địa chỉ IPv6 vừa tạo.
   * Bất kỳ request nào từ các tool MMO gửi vào cổng đó khi ra ngoài Internet sẽ mang địa chỉ IPv6 tương ứng.

---

### Phân hệ 4: SOCKS to HTTP Protocol Bridge (`app/core/singbox.py` & `routes.py`)
1. **Phân tích cú pháp linh hoạt (Smart Parser):** Bóc tách tự động mọi biến thể: `ip:port`, `ip:port:user:pass`, `user:pass@ip:port`, `socks5://user:pass@ip:port`.
2. **Biến áp giao thức:**
   * Inbound: Lắng nghe HTTP Proxy trên dải cổng `30000..39999` (`0.0.0.0:{listen_port}`).
   * Outbound: Kết nối SOCKS5 ra máy chủ nguồn.
   * Sing-box tự động dịch chuyển Layer 7 (HTTP CONNECT/GET/POST) thành Layer 5 (SOCKS5 Handshake & Relay) trong bộ nhớ RAM với độ trễ chuyển đổi cực thấp (< 2ms).

---

### Phân hệ 5: Check Live Proxy Real Probing (`app/main.py`)
1. **Thăm dò thực tế ra Internet (Real Internet Probing):**
   * Endpoint mục tiêu: `http://ip-api.com/json/?fields=status,query,country,countryCode`.
   * Gửi request HTTP/SOCKS thực tế qua proxy ra ngoài Internet. Nhận phản hồi HTTP 200 kèm payload JSON hợp lệ mới đánh dấu `LIVE`.
2. **Cơ chế Thử nghiệm 2 giai đoạn (Two-Phase):**
   * Giai đoạn 1: Dùng `aiohttp-socks` thử nghiệm bắt tay SOCKS5.
   * Giai đoạn 2: Nếu lỗi/timeout, tự động fallback sang `aiohttp` HTTP CONNECT.
3. **Kiểm soát luồng & Đo độ trễ:**
   * Sử dụng `asyncio.Semaphore(concurrency)` kiểm soát từ 5 đến 50 luồng đồng thời, tránh nghẽn Socket OS.
   * Dùng `time.perf_counter()` đo chính xác thời gian trễ khứ hồi RTT thực tế.
4. **WebSocket Streaming (`/ws/check-live`):**
   * Server đẩy trực tiếp kết quả từng proxy về client qua WebSocket ngay khi worker hoàn thành để cập nhật giao diện thời gian thực.

---

### Phân hệ 6: Nhật Ký Xoay IP & Chẩn Đoán Lỗi (`app/main.py` & `routes.py`)
1. **Lưu trữ tập trung:** Ghi toàn bộ hoạt động vào `data/app.log`.
2. **API Truy xuất:** `GET /api/system/logs?lines=150` (lấy 150 dòng cuối) và `DELETE /api/system/logs` (làm rỗng file).
3. **Bộ xử lý Frontend:** Regex bóc tách `[HH:MM:SS]`, phân loại màu (ERROR đỏ, WARN vàng, SUCCESS xanh, INFO lam) và tự động cuộn xuống cuối màn hình terminal.

---

### Phân hệ 7: Quản Lý Tài Khoản, Cài Đặt & Hạ Tầng (`app/api/routes.py`)
1. **Kho Tài Khoản Đa Nhà Cung Cấp:** Lưu danh sách tài khoản VPN trong `data/db.json` với cơ chế kiểm tra Live/Hết hạn hàng loạt (`/api/accounts/check-all`).
2. **Cấu hình Cổng Web & Khởi động Windows:** Thay đổi port linh hoạt trong `data/settings.json`, đăng ký khóa Registry `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.
3. **Tăng tốc WHPX:** Kích hoạt Windows Hypervisor Platform để chạy mạng tăng tốc trực tiếp trên CPU.
4. **Cứu hộ hệ thống:** Cung cấp `/api/system/clean` (diệt process rác, xóa json thừa) và `/api/system/factory-reset` (khôi phục cài đặt gốc).

---

# PHẦN 3: LỘ TRÌNH 10 TASK CHIA NHỎ & PROMPT KIỂM THỬ TỪNG BƯỚC

---

## TASK 1: Khởi Tạo Nền Tảng Dự Án, Cấu Hình, Database & Lõi Quản Lý Sing-box Subprocess
* **Mục tiêu:** Xây dựng khung ứng dụng FastAPI, hệ thống cấu hình `Settings`, bộ lưu trữ `db.json` thread-safe, và lớp quản lý tiến trình con `SingboxManager` (chạy, dừng, sinh file JSON cấu hình và giám sát tiến trình `sing-box.exe`).
* **Các file cần tạo:** `run.py`, `app/main.py`, `app/core/config.py`, `app/core/database.py`, `app/core/singbox.py`.

#### Prompt Thực Thi Task 1:
```text
Hãy khởi tạo cấu trúc dự án OCProxyManager với Python 3.11 và FastAPI:
1. Tạo 'app/core/config.py': Khai báo Settings (port=8000, auto_startup=False, minimize_to_tray=True), các biến PATH tới thư mục data/, configs/, static/, và file sing-box.exe.
2. Tạo 'app/core/database.py': Tạo lớp JsonDatabase đọc/ghi file data/db.json an toàn với thread-lock. Khởi tạo schema mặc định: {"accounts": [], "groups": [], "bridges": [], "dcom_proxies": [], "server_usage": {}}.
3. Tạo 'app/core/singbox.py': Tạo lớp SingboxManager quản lý dict processes: Dict[str, subprocess.Popen].
   - Viết hàm generate_basic_config(inbound_port, inbound_type='mixed') trả về dict cấu hình JSON sing-box cơ bản.
   - Viết hàm start_process(instance_name, config_dict) ghi file configs/{instance_name}.json và gọi subprocess.Popen([singbox_exe, "run", "-c", config_path]).
   - Viết hàm stop_process(instance_name), stop_all(), và restore_all(db).
4. Tạo 'app/main.py' với FastAPI app, lifespan tự động restore proxy khi bật và stop_all khi tắt, mount router cơ bản và CORS middleware.
5. Tạo 'run.py' khởi chạy uvicorn server trên port cấu hình.
```

#### Prompt Kiểm Thử Task 1 (Verification):
```text
Kiểm thử Task 1 bằng script Python:
1. Khởi chạy server FastAPI bằng lệnh 'py -3.11 run.py'.
2. Gửi request GET tới http://127.0.0.1:8000/ kiểm tra HTTP 200 và chuỗi thông điệp 'OCProxy Manager Backend Online'.
3. Khởi tạo thử 1 tiến trình sing-box qua API nội bộ trên cổng 10005: Kiểm tra file configs/test-10005.json được sinh ra đúng cú pháp JSON.
4. Dùng lệnh 'netstat -ano | findstr :10005' xác nhận cổng 10005 đang ở trạng thái LISTENING.
5. Gọi stop_process('test-10005'), xác nhận tiến trình tắt và cổng 10005 được giải phóng hoàn toàn.
```

---

## TASK 2: Xây Dựng Kho Máy Chủ VPN & Thuật Toán Phân Bổ 100% Unique Real WAN IP
* **Mục tiêu:** Tạo cơ sở dữ liệu danh mục máy chủ VPN (`provider_servers.py`) chứa danh sách server của hơn 10 nhà cung cấp VPN (PIA, NordVPN, ProtonVPN, Mullvad...) và triển khai thuật toán chọn server cam kết **100% Real WAN IP khác nhau**.
* **Các file cần tạo:** `app/core/provider_servers.py`, `app/services/pia_service.py`.

#### Prompt Thực Thi Task 2:
```text
Xây dựng phân hệ máy chủ VPN và giải thuật Unique IP:
1. Tạo 'app/core/provider_servers.py':
   - Định nghĩa lớp ProviderServerRegistry lưu trữ danh bạ hàng ngàn server VPN theo quốc gia (US, SG, JP, DE, UK...) cho các nhà cung cấp: PIA (157 WG servers), NordVPN (8,552 servers), ProtonVPN, Mullvad, Surfshark...
   - Mỗi server record phải chứa: server_id, name, country, country_code, server_ip, wireguard_pubkey, wg_endpoint_port, real_wan_ip.
   - Viết phương thức 'select_servers(provider, country, count, used_ips)': Lọc và chọn ra danh sách đúng 'count' máy chủ sao cho các server được chọn có Real WAN IP KHÁC NHAU HOÀN TOÀN và KHÔNG TRÙNG với bất kỳ server nào trong tập 'used_ips'.
2. Tạo 'app/services/pia_service.py': Hỗ trợ lấy token WireGuard động từ Private Internet Access API (generate_token, register_key, get_wireguard_config).
```

#### Prompt Kiểm Thử Task 2 (Verification):
```text
Viết script kiểm thử unittest/python:
1. Gọi 'provider_servers.select_servers("pia", "us", 10, set())'.
2. Kiểm tra kết quả trả về đúng 10 servers.
3. Trích xuất danh sách Real WAN IP của 10 server này và assert: 'len(set(wan_ips)) == 10' (100% IP duy nhất).
4. Giả lập một nhóm proxy khác đang dùng 5 IP trong số đó, gọi lại select_servers và assert các IP mới không bị trùng với 5 IP đã cấp.
```

---

## TASK 3: Triển Khai Tính Năng "Proxy via VPN" & Động Cơ Xoay IP (Manual / Auto / API)
* **Mục tiêu:** Xây dựng API tạo nhóm Proxy VPN, sinh cấu hình WireGuard/OpenVPN cho sing-box, gán cổng proxy cục bộ (`10000..10xxx`), và thiết lập động cơ xoay IP.
* **Các file cần tạo:** Bổ sung vào `app/api/routes.py`, `app/core/singbox.py`.

#### Prompt Thực Thi Task 3:
```text
Hiện thực hóa tính năng Proxy via VPN trong 'app/api/routes.py':
1. API Tạo Nhóm Proxy: POST /api/groups
   - Input: group_name, provider, country, protocol ('wireguard'/'openvpn'), proxy_count, start_port (mặc định 10000).
   - Logic: Sử dụng select_servers để lấy N server có Unique IP. Tạo N tiến trình sing-box với Inbound mixed trên 0.0.0.0:{port} và Outbound wireguard/openvpn tương ứng. Lưu vào db.json.
2. API Xoay IP:
   - POST /api/proxies/{port}/rotate hoặc GET /api/rotate?port={port}: Tìm proxy theo port, chọn server mới cùng quốc gia có Real IP khác hiện tại, khởi động lại tiến trình sing-box với config mới, cập nhật last_rotated = time.time().
   - POST /api/proxies/{port}/auto-rotate: Bật/tắt chế độ tự động xoay IP và lưu interval_minutes vào db.json.
3. API Dừng/Xóa: POST /api/groups/{group_name}/stop, DELETE /api/groups/{group_name}.
```

#### Prompt Kiểm Thử Task 3 (Verification):
```text
Kiểm thử tạo proxy và xoay IP:
1. Gửi request POST /api/groups tạo 3 proxy PIA US bắt đầu từ cổng 10000.
2. Kiểm tra cổng 10000, 10001, 10002 đều LISTENING.
3. Gửi request cURL qua proxy: 'curl --proxy http://127.0.0.1:10000 http://ip-api.com/json' kiểm tra xem IP trả về có đúng là IP VPN US không.
4. Gửi request POST /api/proxies/10000/rotate, đợi 2 giây rồi curl lại qua cổng 10000. Xác nhận IP mới khác hoàn toàn IP trước khi xoay.
```

---

## TASK 4: Triển Khai Tính Năng Proxy IPv6 LAN Subnet Generator
* **Mục tiêu:** Tự động phát hiện subnet IPv6 của card mạng Windows, sinh hàng trăm địa chỉ IPv6 ngẫu nhiên, gán vào card mạng qua lệnh `netsh` và ánh xạ cổng IPv4 cục bộ thành proxy IPv6 ra ngoài Internet.
* **Các file cần tạo:** `app/services/ipv6_service.py`, bổ sung endpoints `/api/v6/*` vào `app/api/routes.py`.

#### Prompt Thực Thi Task 4:
```text
Xây dựng phân hệ Proxy IPv6 LAN Subnet:
1. Tạo 'app/services/ipv6_service.py':
   - Hàm 'detect_ipv6_interfaces()': Chạy netsh hoặc PowerShell để tìm các Network Adapter có dải IPv6 Public hợp lệ (bỏ qua link-local fe80::), trích xuất Subnet Prefix (/64).
   - Hàm 'generate_ipv6_addresses(prefix, count)': Giữ nguyên 64-bit đầu của prefix, sinh 64-bit sau ngẫu nhiên bằng secrets.token_hex(4).
   - Hàm 'bind_ipv6_to_interface(interface_name, ipv6_addr)': Thực thi lệnh 'netsh interface ipv6 add address ...'.
   - Hàm 'unbind_ipv6_from_interface(interface_name, ipv6_addr)': Gỡ bỏ IP khi hủy proxy.
2. Cập nhật 'app/core/singbox.py': Viết hàm 'generate_ipv6_proxy_config(listen_port, ipv6_source_addr)' với Inbound mixed :port và Outbound direct có tham số 'inet6_address: ipv6_source_addr'.
3. Thêm Router Endpoints trong routes.py:
   - GET /api/v6/interfaces: Danh sách card mạng & dải IPv6.
   - POST /api/v6/groups: Tạo N proxy IPv6 gắn vào cổng 20000..20xxx.
   - POST /api/v6/proxy/rotate: Đổi địa chỉ IPv6 nguồn của cổng proxy sang một IPv6 mới trong subnet.
```

#### Prompt Kiểm Thử Task 4 (Verification):
```text
Kiểm thử tạo Proxy IPv6:
1. Chạy lệnh GET /api/v6/interfaces kiểm tra hệ thống phát hiện đúng tên card mạng và Prefix /64.
2. Gửi request POST /api/v6/groups tạo 2 proxy trên cổng 20000 và 20001.
3. Chạy lệnh 'netsh interface ipv6 show address' xác nhận 2 địa chỉ IPv6 mới đã được thêm vào Windows.
4. Gửi request: 'curl --proxy http://127.0.0.1:20000 https://api64.ipify.org?format=json' xác nhận IP trả về là địa chỉ IPv6 độc nhất vừa sinh.
```

---

## TASK 5: Triển Khai Tính Năng SOCKS to HTTP Protocol Bridge
* **Mục tiêu:** Cho phép người dùng dán danh sách proxy SOCKS5 từ bất kỳ nhà cung cấp bên thứ 3 nào, chuyển đổi thành các cổng HTTP Proxy cục bộ (`30000..39999`) không làm giảm tốc độ.
* **Các file cần tạo:** Bổ sung vào `app/core/singbox.py` và `app/api/routes.py`.

#### Prompt Thực Thi Task 5:
```text
Xây dựng tính năng SOCKS to HTTP Bridge:
1. Trong 'app/core/singbox.py': Viết hàm 'generate_bridge_config(listen_port, upstream_host, upstream_port, user=None, password=None)'.
   - Inbound: type 'http', listen '0.0.0.0', port listen_port.
   - Outbound: type 'socks', server upstream_host, server_port upstream_port, có user/password nếu có.
2. Thêm Router Endpoints trong routes.py:
   - GET /api/bridges: Lấy danh sách bridge đang chạy.
   - POST /api/bridges: Nhận danh sách chuỗi proxy đầu vào (textarea nhiều dòng). Hỗ trợ parse đa định dạng: ip:port, ip:port:user:pass, user:pass@ip:port. Khởi chạy hàng loạt instance sing-box 'bridge-{port}' trên dải 30000+.
   - POST /api/bridges/{bridge_id}/toggle: Tạm dừng hoặc bật lại một cầu nối.
   - DELETE /api/bridges/{bridge_id}: Hủy cầu nối và giải phóng cổng.
```

#### Prompt Kiểm Thử Task 5 (Verification):
```text
Kiểm thử chuyển đổi giao thức:
1. Gửi request POST /api/bridges với chuỗi proxy SOCKS5 thử nghiệm (ví dụ: một public SOCKS5 hoặc mock socks server).
2. Kiểm tra cổng 30000 được mở ở chế độ HTTP.
3. Gửi request HTTP CONNECT qua cURL: 'curl -x http://127.0.0.1:30000 http://httpbin.org/ip'.
4. Xác nhận kết nối thành công và dữ liệu được truyền tải trơn tru qua upstream SOCKS5.
```

---

## TASK 6: Triển Khai Động Cơ Check Live Proxy Đa Luồng Real Probing & WebSocket
* **Mục tiêu:** Xây dựng công cụ kiểm định chất lượng proxy chuẩn công nghiệp, thăm dò thực tế ra Internet qua `ip-api.com`, tự động nhận diện HTTP/SOCKS5, đo độ trễ RTT và stream kết quả về qua WebSocket.
* **Các file cần tạo:** Bổ sung vào `app/main.py`.

#### Prompt Thực Thi Task 6:
```text
Xây dựng động cơ Check Live chuyên nghiệp trong 'app/main.py':
1. Hàm 'parse_proxy_string(proxy_str)': Chuẩn hóa chuỗi proxy thành (host, port, user, password).
2. Hàm 'test_single_proxy(proxy_str, timeout_sec=5.0, preferred_type="auto")':
   - Chuyển host '0.0.0.0' thành '127.0.0.1' nếu test proxy nội bộ.
   - Bắt đầu đo t0 = time.perf_counter().
   - Phase 1 (SOCKS5): Dùng 'aiohttp-socks' ProxyConnector gửi GET tới 'http://ip-api.com/json/?fields=status,query,country,countryCode'. Nếu status 200 và có IP, ghi nhận Type='SOCKS5'.
   - Phase 2 (Fallback HTTP): Nếu Phase 1 lỗi, dùng 'aiohttp' standard proxy gửi lại request. Nếu 200, ghi nhận Type='HTTP'.
   - Tính latency = round(time.perf_counter() - t0, 2). Trả về status 'live'/'die', real_ip, country, country_code, type, latency.
3. WebSocket Endpoint '@app.websocket("/ws/check-live")':
   - Nhận message JSON: { action: "start", proxies: [...], concurrency: 10, timeout: 5.0, proxy_type: "auto" }.
   - Khởi tạo semaphore = asyncio.Semaphore(concurrency).
   - Tạo worker async gửi kết quả từng proxy về client: await websocket.send_json(res).
   - Kết thúc danh sách, gửi message: { type_msg: "done" }. Hỗ trợ nhận message { action: "stop" } để hủy sớm.
```

#### Prompt Kiểm Thử Task 6 (Verification):
```text
Kiểm thử WebSocket Check Live bằng script Python:
1. Kết nối tới ws://127.0.0.1:8000/ws/check-live qua thư viện 'websockets'.
2. Gửi payload start với 3 proxy (1 proxy live đã tạo ở Task 3, 1 proxy die 1.1.1.1:9999, 1 proxy HTTP cục bộ).
3. Đọc các message JSON trả về theo thời gian thực:
   - Proxy live: assert status == 'live', real_ip hợp lệ, latency > 0.
   - Proxy die: assert status == 'die', real_ip == '-'.
4. Xác nhận nhận được message { type_msg: "done" } khi hoàn tất.
```

---

## TASK 7: Triển Khai Hệ Thống Ghi Log Tập Trung & Terminal Chẩn Đoán Lỗi
* **Mục tiêu:** Ghi nhận toàn bộ sự kiện xoay IP, kết nối VPN, cảnh báo bản quyền vào `data/app.log`, cung cấp API streaming log và dọn dẹp log.
* **Các file cần tạo:** Bổ sung cấu hình logging và endpoints trong `app/api/routes.py`.

#### Prompt Thực Thi Task 7:
```text
Hiện thực hóa hệ thống Logging & Diagnostic Terminal:
1. Cấu hình Python logging chuẩn trong app: Định dạng log: 'YYYY-MM-DD HH:MM:SS,mmm - module - LEVEL - message', ghi vào file 'data/app.log'.
2. Thêm Endpoints vào 'app/api/routes.py':
   - GET /api/system/logs?lines=150: Mở file data/app.log, đọc N dòng cuối cùng (tail), trả về JSON: { "logs": ["line1", "line2", ...] }. Xử lý lỗi encoding='utf-8', errors='replace'.
   - DELETE /api/system/logs: Xóa rỗng file data/app.log, trả về { "status": "success", "message": "Cleared system logs" }.
```

#### Prompt Kiểm Thử Task 7 (Verification):
```text
Kiểm thử đọc và xóa log:
1. Ghi một log giả lập vào logger: 'logger.info("[ROTATE] Proxy 10000 rotated to 1.2.3.4")'.
2. Gửi GET /api/system/logs?lines=10, kiểm tra dòng log vừa ghi xuất hiện trong mảng JSON trả về.
3. Gửi DELETE /api/system/logs, xác nhận file data/app.log rỗng và API GET sau đó trả về danh sách trống.
```

---

## TASK 8: Triển Khai Quản Lý Tài Khoản VPN Đa Nhà Mạng, Cài Đặt Hệ Thống & WHPX
* **Mục tiêu:** Quản lý kho tài khoản VPN trong `data/db.json`, kiểm tra hạn dùng tài khoản (`check-all`), đổi port Web Server, tự khởi động cùng Windows qua Registry, tăng tốc phần cứng WHPX, Dọn dẹp hệ thống (Clean System) và Khôi phục gốc (Factory Reset).
* **Các file cần tạo:** Hoàn thiện `app/api/routes.py`.

#### Prompt Thực Thi Task 8:
```text
Hoàn thiện cài đặt và quản trị tài khoản trong 'app/api/routes.py':
1. Tài khoản VPN:
   - GET /api/accounts: Danh sách tài khoản đã lưu.
   - POST /api/accounts: Thêm tài khoản (provider, username, password, token, private_key...).
   - POST /api/accounts/check-all: Kiểm tra hạn sử dụng và tính hợp lệ của toàn bộ tài khoản.
   - DELETE /api/accounts/{account_id}: Xóa tài khoản.
2. Cấu hình Cổng & Startup:
   - GET/POST /api/settings: Đọc/ghi file data/settings.json (port, auto_startup).
   - Tự khởi động Windows: Khi auto_startup=True, gọi winreg ghi vào HKCU\Software\Microsoft\Windows\CurrentVersion\Run.
3. Tăng tốc phần cứng WHPX:
   - POST /api/system/enable-whpx: Kích hoạt tính năng Windows Hypervisor Platform qua DISM/PowerShell.
4. Cứu hộ hệ thống:
   - POST /api/system/clean: Dừng toàn bộ tiến trình sing-box, xóa toàn bộ file configs/*.json.
   - POST /api/system/factory-reset: stop_all() và reset data/db.json về trắng ban đầu.
```

#### Prompt Kiểm Thử Task 8 (Verification):
```text
Kiểm thử cài đặt và dọn dẹp:
1. Gửi POST /api/accounts thêm 1 tài khoản PIA test. Xác nhận tài khoản được lưu trong data/db.json.
2. Gửi POST /api/system/clean, xác nhận các file trong configs/ bị xóa sạch và không còn tiến trình sing-box nào chạy ngầm.
3. Gửi POST /api/system/factory-reset, mở data/db.json kiểm tra các mảng dữ liệu đã được đưa về rỗng.
```

---

## TASK 9: Xây Dựng Giao Diện Người Dùng Toàn Diện (SPA Dashboard Glassmorphism Dark UI)
* **Mục tiêu:** Xây dựng toàn bộ giao diện điều khiển `static/index.html` hiện đại, mượt mà, hỗ trợ 7 tab chức năng với thiết kế Glassmorphism chuẩn quốc tế.
* **Các file cần tạo:** `static/index.html`.

#### Prompt Thực Thi Task 9:
```text
Xây dựng Single-Page Application 'static/index.html' với phong cách Dark Mode Glassmorphism:
1. Navigation Bar: Gồm 7 tab: 'Proxy via VPN', 'Proxy IPv6', 'SOCKS to HTTP', 'Check Live', 'Nhật ký xoay IP', 'Cài đặt & Tài khoản', cùng nút chuyển đổi nhanh.
2. Tab 'Proxy via VPN': Hiển thị danh sách card proxy theo lưới (Grid 4 cột). Mỗi card có badge trạng thái (Đang chạy/Đã tắt/Đang xoay IP), cờ quốc gia, Real WAN IP, bộ đếm ngược tự động xoay, nút 'Xoay ngay', 'Tắt/Bật', 'Xóa'. Form modal thêm nhóm proxy với thanh trượt số lượng proxy.
3. Tab 'Proxy IPv6': Quét danh sách card mạng, hiển thị Prefix /64, bảng danh sách proxy IPv6 kèm tính năng 1-Click Copy toàn bộ.
4. Tab 'SOCKS to HTTP': Textarea nhập hàng loạt proxy SOCKS5, bảng hiển thị danh sách cổng cầu nối 30000+.
5. Tab 'Check Live': Textarea dán proxy, lựa chọn số luồng (5..50), timeout, loại proxy (Auto/HTTP/SOCKS5). Bảng hiển thị kết quả stream qua WebSocket với hiệu ứng nhấp nháy 'Đang kiểm tra...', thống kê Total / Live / Die, nút 'Copy Live', 'Copy Die', 'Xóa Die'.
6. Tab 'Nhật ký xoay IP': Terminal console nền đen font monospace, tích hợp hàm 'formatGuiLogLine' dùng Regex tô màu thời gian thực, nút 'Làm mới Log' và 'Xóa nhật ký'.
7. Tab 'Cài đặt & Tài khoản': Grid danh sách tài khoản VPN, form thêm tài khoản với trường nhập động theo Provider, cấu hình Port, toggle Khởi động cùng Windows, nút kích hoạt WHPX, nút 'Dọn dẹp hệ thống' và 'Khôi phục gốc'.
```

#### Prompt Kiểm Thử Task 9 (Verification):
```text
Kiểm thử giao diện người dùng:
1. Khởi chạy app, mở trình duyệt tại http://127.0.0.1:8000/.
2. Bấm chuyển đổi lần lượt qua 7 tab, xác nhận nội dung chuyển đổi mượt mà không có lỗi JavaScript console (F12).
3. Thử dán 5 proxy vào tab Check Live, bấm 'Bắt đầu kiểm tra', xác nhận bảng kết quả render ngay lập tức và các dòng chuyển sang màu xanh/đỏ theo đúng luồng WebSocket.
4. Chuyển sang tab Nhật ký, xác nhận log được tải và hiển thị đúng màu sắc.
```

---

## TASK 10: Tích Hợp Đóng Gói Hoàn Thiện, Khóa Đa Phiên & System Tray Icon
* **Mục tiêu:** Ngăn chặn chạy đè nhiều phiên bản phần mềm (Single-Instance Mutex), thu nhỏ xuống khay hệ thống (System Tray Icon với pystray) và đóng gói thành tệp chạy độc lập `OCProxyManager.exe` (qua PyInstaller hoặc Nuitka).
* **Các file cần tạo:** `app/core/tray_icon.py`, cấu hình script đóng gói.

#### Prompt Thực Thi Task 10:
```text
Hoàn thiện tích hợp & đóng gói:
1. Khóa phiên làm việc đơn (Single-Instance Mutex): Trong 'run.py', sử dụng socket binding tại cổng quản trị cục bộ (hoặc Windows Named Mutex) để phát hiện nếu ứng dụng đã mở. Nếu đã mở, gửi thông báo cảnh báo và kích hoạt cửa sổ hiện tại thay vì khởi chạy tiến trình thứ hai.
2. System Tray Icon ('app/core/tray_icon.py'): Dùng thư viện 'pystray' tạo icon trên thanh taskbar Windows. Menu gồm: 'Mở Dashboard', 'Tạm dừng tất cả proxy', 'Dọn dẹp hệ thống', 'Thoát hoàn toàn'. Khi người dùng đóng trình duyệt, app vẫn chạy ngầm dưới khay hệ thống.
3. Viết script build đóng gói (Nuitka / PyInstaller):
   - Bao gồm toàn bộ static/, data/, sing-box.exe.
   - Biên dịch thành file thực thi duy nhất 'OCProxyManager.exe'.
```

#### Prompt Kiểm Thử Task 10 (Verification):
```text
Kiểm thử đóng gói & vận hành tổng thể:
1. Chạy file 'OCProxyManager.exe'.
2. Mở thêm 1 cửa sổ terminal và gõ lại 'OCProxyManager.exe' -> Xác nhận ứng dụng phát hiện phiên bản đang chạy và không bị xung đột cổng.
3. Thu nhỏ ứng dụng, kiểm tra icon xuất hiện dưới System Tray, chuột phải bấm 'Mở Dashboard' xem trình duyệt có bật lại không.
4. Kiểm tra toàn bộ 7 tab hoạt động đồng bộ, không phát sinh memory leak sau 30 phút chạy tải 20 proxy liên tục.
```

---

# PHẦN 4: HƯỚNG DẪN BẮT ĐẦU SỬ DỤNG PROMPT NÀY

Khi bạn giao prompt này cho bất kỳ kỹ sư phần mềm hoặc AI nào để viết lại toàn bộ tool:
1. **Yêu cầu tuân thủ nghiêm ngặt thứ tự từ Task 1 đến Task 10.** Không được nhảy cóc task.
2. **Sau mỗi Task, BẮT BUỘC phải chạy "Prompt Kiểm Thử" của task đó.** Khi toàn bộ các assertion vượt qua thành công 100% thì mới được chuyển sang task tiếp theo.
3. Bộ tài liệu này đảm bảo sau khi hoàn thành Task 10, bạn sẽ có một bản sao hoàn hảo của **OCProxy Manager v2.2** với đầy đủ tính năng, hiệu năng cực cao và độ ổn định chuẩn thương mại.
