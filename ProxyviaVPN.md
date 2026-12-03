# Toàn Bộ Kiến Trúc & Logic Hoạt Động Của Hệ Thống Proxy via VPN
**OCProxy Manager v2.2 — High-Performance VPN-to-Proxy Architecture**

---

## 1. Giới Thiệu & Bài Toán Kỹ Thuật

### 1.1. Vấn đề của VPN truyền thống
Trong tự động hóa, nuôi tài khoản đa nền tảng (MMO, Facebook, Google, TikTok, eBay, Amazon, Dropshipping, Web Scraping), nhu cầu cốt lõi là cần **hàng chục đến hàng trăm địa chỉ IP sạch, độc lập** cùng hoạt động đồng thời trên một máy tính.

Tuy nhiên:
* **Ứng dụng VPN truyền thống:** Chiếm dụng toàn bộ card mạng ảo cấp hệ điều hành (Default Gateway qua TAP/Wintun Adapter). Toàn bộ máy tính bị ép vào **1 địa chỉ IP duy nhất**, không thể phân bổ đa IP cho từng profile trình duyệt hay từng tác vụ độc lập.
* **Xung đột driver mạng:** Khi mở nhiều card mạng ảo Wintun đồng thời, Windows thường xuyên gặp hiện tượng nghẽn bảng định tuyến (Route Table Conflict), rò rỉ DNS (DNS Leak) hoặc sập kết nối toàn hệ thống (BSOD).

### 1.2. Giải pháp kiến trúc của OCProxyManager
Hệ thống **"Proxy via VPN"** được xây dựng trên kiến trúc **Userspace Networking Stack**:
* Biến **1 tài khoản VPN duy nhất** thành **hàng loạt cổng Proxy SOCKS5/HTTP nội bộ** (`192.168.1.x:10000`, `10001`, `10002`,...).
* Mỗi cổng Proxy được gắn vào một **đường hầm mã hóa WireGuard độc lập** kết nối tới các Data Center khác nhau trên thế giới.
* Mỗi cổng sở hữu một **100% Unique Real WAN IP** hoàn toàn riêng biệt.
* Giữ nguyên 100% IP mạng gốc của máy tính cho các tác vụ thường ngày (không chiếm default gateway).

---

## 2. Sơ Đồ Kiến Trúc Hệ Thống (Architecture Flowchart)

```mermaid
flowchart TD
    subgraph ClientLayer ["1. Tầng Client & Ứng Dụng (User Applications)"]
        Browser1["Profile Trình duyệt 1<br/>(GPM / Genlogin / AdsPower)"]
        Browser2["Profile Trình duyệt 2<br/>(Antidetect Browser)"]
        BrowserN["Tool Tự Động / Bot MMO N<br/>(Python / C# / Node.js)"]
        HostPC["Ứng dụng máy chính<br/>(Game / Lướt web thường)"]
    end

    subgraph ProxyManagerLayer ["2. Tầng OCProxyManager (Local Host - 192.168.1.x)"]
        HostPC -->|"Không qua Proxy"| PhysicalNIC["Card Mạng Vật Lý (Ethernet/Wi-Fi)<br/>IP Gốc VNPT/Viettel/FPT"]
        
        Browser1 -->|"SOCKS5: 192.168.1.x:10000"| Inbound1["Inbound :10000<br/>(Sing-box Instance 1)"]
        Browser2 -->|"SOCKS5: 192.168.1.x:10001"| Inbound2["Inbound :10001<br/>(Sing-box Instance 2)"]
        BrowserN -->|"SOCKS5: 192.168.1.x:1000N"| InboundN["Inbound :1000N<br/>(Sing-box Instance N)"]
        
        subgraph EngineCore ["Lõi Định Tuyến Sing-box (Userspace Network Stack)"]
            Inbound1 --> Outbound1["Outbound WireGuard 1<br/>Endpoint: 149.40.51.226:51820"]
            Inbound2 --> Outbound2["Outbound WireGuard 2<br/>Endpoint: 45.134.140.59:51820"]
            InboundN --> OutboundN["Outbound WireGuard N<br/>Endpoint: 185.159.156.117:51820"]
        end
        
        API["Backend FastAPI (Port 8000)<br/>- routes.py<br/>- provider_servers.py<br/>- database.py"]
        Webhook["Webhook Rotation API<br/>/api/rotate?port=10000"] -.->|"Kích hoạt xoay IP"| Outbound1
    end

    subgraph GlobalVPNNetwork ["3. Mạng Lưới VPN Toàn Cầu (VPN Provider Data Centers)"]
        Outbound1 -->|"Đường hầm mã hóa 1"| VPNNode1["Server VPN: Seattle (US-WA#322)<br/>Peer PubKey: zAIZj..."]
        Outbound2 -->|"Đường hầm mã hóa 2"| VPNNode2["Server VPN: Atlanta (US-GA#298)<br/>Peer PubKey: yYcyN..."]
        OutboundN -->|"Đường hầm mã hóa N"| VPNNodeN["Server VPN: New York (SE-US#1)<br/>Peer PubKey: NfKOM..."]
    end

    subgraph InternetExit ["4. Internet Đích (Target Websites)"]
        VPNNode1 -->|"Real WAN IP: 149.40.51.226"| Target1["Google / YouTube"]
        VPNNode2 -->|"Real WAN IP: 45.134.140.59"| Target2["Facebook / Meta"]
        VPNNodeN -->|"Real WAN IP: 185.159.156.117"| Target3["TikTok / Amazon"]
        PhysicalNIC -->|"IP Nhà Mạng Việt Nam"| LocalWeb["Báo điện tử / Ngân hàng nội địa"]
    end
```

---

## 3. Các Thành Phần Mã Nguồn Cốt Lõi (Core Components)

### 3.1. Provider Server Registry (`app/core/provider_servers.py`)
Là module quản trị cơ sở dữ liệu máy chủ VPN toàn cầu của hơn 23 nhà cung cấp (ProtonVPN, PIA, Surfshark,...):
* **Kho dữ liệu máy chủ (`data/resources/servers/*.json`):** Chứa danh sách chi tiết các máy chủ toàn cầu, cấu trúc mỗi server gồm:
  - `country`: Tên quốc gia chuẩn hóa tiếng Anh (ví dụ: `United States`, `Netherlands`).
  - `country_code`: Mã ISO 2 ký tự (`us`, `nl`, `de`, `jp`,...).
  - `city` / `region`: Vị trí thành phố / khu vực Data Center.
  - `ips`: Danh sách địa chỉ IP công cộng của cụm máy chủ.
  - `wgpubkey`: Khóa công khai WireGuard của node máy chủ.
  - `port`: Cổng WireGuard handshake (mặc định `51820`).
* **Thuật toán chọn máy chủ thông minh (`select_servers`):**
  1. Lọc toàn bộ máy chủ hỗ trợ giao thức yêu cầu (`wireguard` hoặc `openvpn`).
  2. Lọc theo Quốc gia mục tiêu (hoặc chọn ngẫu nhiên toàn cầu nếu chọn `RANDOM` / `ALL`).
  3. Kiểm tra tần suất sử dụng IP qua bảng `server_usage` để ưu tiên các máy chủ chưa từng được sử dụng.
  4. Trả về $N$ máy chủ đảm bảo **100% Unique Real IP** không trùng lặp.
* **Cơ chế nạp đường dẫn linh hoạt (Multi-candidate Path Loader):**
  Tự động quét các vị trí tài nguyên:
  - Thư mục runtime của PyInstaller (`sys._MEIPASS/data/resources/servers`)
  - Thư mục cạnh file `.exe` (`sys.executable.parent/data/resources/servers`)
  - Thư mục mã nguồn (`__file__/../../../data/resources/servers`)
  - Thư mục làm việc hiện tại (`Path.cwd()`)

### 3.2. Lõi Quản Lý Thực Thi Sing-box (`app/core/singbox.py` & `sing-box.exe`)
Thay vì cài đặt Virtual Network Adapter, hệ thống sử dụng **Sing-box** chạy trên Userspace:
* Mỗi cổng Proxy là một tiến trình con độc lập (`vpn-{port}`):
  - **Inbound Block:** Mở cổng TCP/UDP trên `0.0.0.0:{port}`, hỗ trợ giao thức Mixed SOCKS5 & HTTP. Tích hợp sẵn cơ chế xác thực tài khoản (`auth_user`, `auth_pass`) nếu bật.
  - **Outbound Block:** Thiết lập kết nối WireGuard Client trực tiếp tới Server VPN đích bằng khóa cá nhân và khóa máy chủ.

### 3.3. Tầng Cơ Sở Dữ Liệu (`app/core/database.py` & `data/db.json`)
Lưu trữ trạng thái toàn hệ thống theo thời gian thực:
* Thông tin các nhóm proxy (`groups`).
* Danh sách cổng, IP nội bộ, IP Server VPN, vị trí địa lý, Real WAN IP, trạng thái hoạt động (`live` / `stopped`), cấu hình xoay tự động (`auto_rotate`, `interval`, `last_rotated`).
* Bảng thống kê tần suất sử dụng IP (`server_usage`).

---

## 4. Chi Tiết Các Luồng Logic Hoạt Động (Detailed End-to-End Logic Flows)

### 4.1. Luồng Khởi Tạo Nhóm Proxy (Group Creation Flow)

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng (Frontend UI)
    participant API as FastAPI Backend (/api/groups)
    participant Reg as ProviderServerRegistry
    participant Singbox as SingBoxManager
    participant DB as Database (db.json)

    User->>API: POST /api/groups (Tên nhóm, Provider, Quốc gia, Count, Start Port)
    API->>DB: Lấy tài khoản VPN đang kích hoạt (PrivateKey, Address)
    API->>Reg: select_servers(provider, country, count, vpn_type="wireguard")
    Reg-->>API: Trả về danh sách N server độc lập (IP, PubKey, Location)
    
    loop Với từng cổng i từ start_port đến start_port + count - 1
        API->>Singbox: generate_vpn_config(port, srv_ip, srv_port, priv_key, srv_pubkey)
        Singbox->>Singbox: Ghi file configs/config_{port}.json
        Singbox->>Singbox: Khởi chạy tiến trình sing-box.exe vpn-{port}
        API->>API: Đóng gói đối tượng Proxy (port, real_wan_ip, location, status="live")
    end

    API->>DB: add_group(group_data) & Lưu db.json
    API-->>User: Trả về kết quả khởi tạo thành công + Danh sách Proxy Cards
    User->>User: Render giao diện trực quan từng thẻ Proxy Card
```

### 4.2. Luồng Xoay IP Tức Thì (1-Click & Webhook IP Rotation)

Khi người dùng bấm nút **"Xoay ngay"** trên giao diện hoặc gửi request tới Webhook URL:
```http
POST /api/proxies/10000/rotate
HOẶC
GET /api/rotate?port=10000
```

1. **Tìm kiếm Proxy mục tiêu:** Backend xác định cổng `10000` thuộc nhóm nào, đang kết nối nhà mạng nào (`provider`) và quốc gia nào (`country`).
2. **Bốc máy chủ thay thế mới:**
   - Gọi `provider_servers.select_servers(..., count=1, exclude_ips=[ip_hien_tai])`.
   - Lựa chọn một máy chủ mới chưa từng trùng với IP đang chạy.
3. **Cập nhật đường hầm tức thì (< 1 giây):**
   - SingBoxManager dừng tiến trình `vpn-10000`.
   - Sinh lại cấu hình mới trỏ Endpoint và Peer PublicKey sang máy chủ mới.
   - Khởi động lại tiến trình `vpn-10000`.
4. **Đồng bộ cơ sở dữ liệu:** Cập nhật `real_wan_ip`, `server_ip`, `server_location`, `last_rotated` vào `db.json`.
5. **Phản hồi:** Trả về JSON chứa thông tin IP mới, thời gian thực thi và vị trí địa lý mới cho Tool / Giao diện.

### 4.3. Luồng Kiểm Tra Live Thực Tế (Real Internet Probing Flow)

Tại tab **Check Live**, khi nhấn **"Bắt đầu kiểm tra"**:
1. Frontend mở WebSocket kết nối tới `/ws/check-live`.
2. Backend chia luồng kiểm tra song song (tùy chỉnh 5 - 50 luồng) bằng `asyncio.Semaphore`.
3. Với mỗi proxy được gửi lên:
   - Sử dụng thư viện `aiohttp_socks.ProxyConnector` bắt tay kết nối SOCKS5/HTTP thực tế qua cổng nội bộ.
   - Gửi gói tin HTTP GET ra ngoài Internet xuyên qua đường hầm WireGuard tới máy chủ kiểm định quốc tế (`http://ip-api.com` hoặc `http://api.ipify.org`).
   - Đo lường độ trễ mạng thực tế khứ hồi:
     $$\text{Latency (s)} = \text{Time}_{\text{received}} - \text{Time}_{\text{sent}}$$
   - Phân tích JSON trả về để lấy **Real WAN IP thật**, **Quốc gia**, **Cờ quốc gia** và loại giao thức.
   - Gửi phản hồi theo thời gian thực về bảng giao diện qua WebSocket.

---

## 5. Đặc Tả File Cấu Hình Sing-box Cho Từng Cổng Proxy

Mỗi cổng proxy được lưu tại `configs/config_{port}.json` với cấu trúc chuẩn:

```json
{
  "log": {
    "level": "warn",
    "timestamp": true
  },
  "inbounds": [
    {
      "type": "mixed",
      "tag": "mixed-in-10000",
      "listen": "0.0.0.0",
      "listen_port": 10000,
      "users": []
    }
  ],
  "outbounds": [
    {
      "type": "wireguard",
      "tag": "wireguard-out-10000",
      "server": "185.159.156.73",
      "server_port": 51820,
      "local_address": [
        "10.2.0.2/32"
      ],
      "private_key": "yFViUQqYGYklLS74pagE6bHiN/fGLGsnlSLFQK+naX4=",
      "peer_public_key": "bMtZjBqTLqHPvDJXSZ81flOlYmH0kgU503KFpT8VIR8=",
      "mtu": 1420
    }
  ],
  "route": {
    "rules": [
      {
        "inbound": ["mixed-in-10000"],
        "outbound": "wireguard-out-10000"
      }
    ]
  }
}
```

* **`inbounds.type = "mixed"`:** Cho phép cổng `10000` nhận đồng thời cả kết nối **HTTP Proxy** lẫn **SOCKS5 Proxy**, tương thích 100% với mọi phần mềm trên thị trường.
* **`outbounds.type = "wireguard"`:** Đảm bảo toàn bộ dữ liệu đi ra được mã hóa bằng thuật toán ChaCha20-Poly1305 với tốc độ gần như không có độ trễ CPU.

---

## 6. Hướng Dẫn Tích Hợp Webhook Xoay IP Tự Động Cho Tool MMO

Mọi phần mềm tự động hóa (GPM-Login, Genlogin, Hidemyacc, Selenium, Puppeteer, C# HttpClient, Python Requests) đều có thể gọi lệnh xoay IP từ xa:

### 6.1. Xoay IP 1 cổng cụ thể
```http
GET http://127.0.0.1:8000/api/rotate?port=10000
```
**JSON phản hồi:**
```json
{
  "status": "success",
  "message": "Proxy 10000 rotated to 185.159.156.73 (Netherlands - Amsterdam (SE-NL#1))",
  "new_ip": "185.159.156.73",
  "checked_ip": "185.159.156.73",
  "real_wan_ip": "185.159.156.73",
  "country": "Netherlands",
  "country_code": "nl",
  "location": "Netherlands - Amsterdam (SE-NL#1)"
}
```

### 6.2. Đoạn mã mẫu Python tích hợp tự động xoay IP
```python
import requests
import time

PROXY_PORT = 10000
ROTATE_WEBHOOK = f"http://127.0.0.1:8000/api/rotate?port={PROXY_PORT}"
PROXIES = {
    "http": f"socks5://127.0.0.1:{PROXY_PORT}",
    "https": f"socks5://127.0.0.1:{PROXY_PORT}"
}

def rotate_and_check():
    # 1. Gọi Webhook đổi IP mới
    print(f"🔄 Đang xoay IP cổng {PROXY_PORT}...")
    res = requests.get(ROTATE_WEBHOOK).json()
    print(f"✅ Đã đổi sang Real WAN IP mới: {res['new_ip']} ({res['location']})")
    
    # 2. Đợi 1 giây để tunnel ổn định
    time.sleep(1)
    
    # 3. Sử dụng Proxy lướt web kiểm tra thực tế
    my_ip = requests.get("http://api.ipify.org?format=json", proxies=PROXIES).json()["ip"]
    print(f"🌐 IP thực tế nhận diện ngoài web: {my_ip}")

if __name__ == "__main__":
    rotate_and_check()
```

---

## 7. Tổng Kết Ưu Thế Kỹ Thuật

1. **Độc lập 100% (True Isolation):** Mỗi cổng là một tiến trình riêng, một cụm máy chủ riêng, một địa chỉ WAN IP riêng biệt.
2. **Hiệu năng cực cao (Zero Overhead):** Sử dụng lõi Go / Sing-box tối ưu RAM (chỉ chiếm ~15MB RAM cho mỗi tiến trình proxy).
3. **Không làm nghẽn máy (Safe Architecture):** Không tác động tới Default Gateway của Windows, mạng chính vẫn hoạt động ổn định ở tốc độ cao nhất.
4. **Tự động hóa hoàn toàn (Automation Ready):** Hỗ trợ đầy đủ REST API, Webhook 1-click, Auto-rotate timer và kiểm tra Live theo thời gian thực.
