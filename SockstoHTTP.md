# Kiến Trúc & Cơ Chế Hoạt Động Của Tab "SOCKS to HTTP Bridge"
**OCProxy Manager v2.2 — High-Performance Protocol Bridge Engine**

---

## 1. Giới Thiệu & Mục Đích Kiến Trúc

### 1.1. Bài toán kỹ thuật thực tế
Trong hệ sinh thái phần mềm tự động hóa (MMO, Marketing, Bot, Crawler, Giả lập Android, Tools SEO...):
* **Sự phân mảnh giao thức:** 
  - **SOCKS5:** Là giao thức proxy linh hoạt, hỗ trợ cả TCP và UDP ở tầng Transport (Layer 5). Rất nhiều nguồn proxy chất lượng cao (Proxy dân cư xoay, Proxy SSH, 911/Pia, Private Socks) **chỉ cung cấp đầu ra SOCKS5**.
  - **HTTP Proxy:** Là giao thức proxy ở tầng ứng dụng (Application Layer 7). Tuy nhiên, có rất nhiều công cụ MMO cổ điển, bot crawl dữ liệu, app Android cũ hoặc thư viện lập trình đời đầu **CHỈ HỖ TRỢ HTTP PROXY**, hoàn toàn không có khả năng bắt tay SOCKS5.
* **Hậu quả:** Người dùng sở hữu danh sách proxy SOCKS5 xịn nhưng không thể nạp vào các phần mềm yêu cầu định dạng HTTP Proxy truyền thống.

### 1.2. Giải pháp của OCProxyManager
Tab **"SOCKS to HTTP"** (Bridge Engine) hoạt động như một **trạm biến áp giao thức cục bộ**:
* Tiếp nhận danh sách proxy SOCKS5 từ bất kỳ nhà cung cấp bên thứ 3 nào (dạng `IP:Port` hoặc có tài khoản mật khẩu `User:Pass`).
* Tự động khởi tạo hàng loạt **Cầu nối cục bộ (Local Bridges)** lắng nghe trên dải cổng mặc định `30000 – 39999` của máy tính.
* Chuyển đổi hai chiều mượt mà giữa **HTTP Inbound $\longleftrightarrow$ SOCKS5 Outbound** theo thời gian thực mà không làm giảm tốc độ đường truyền.
* Cho phép toàn bộ dàn máy ảo, điện thoại trong mạng LAN (`192.168.1.x:30000..39999`) sử dụng proxy HTTP thành phẩm một cách dễ dàng.

---

## 2. Sơ Đồ Kiến Trúc Hệ Thống (Architecture Flowchart)

```mermaid
flowchart TD
    subgraph ClientLayer ["1. Tầng Client & Ứng Dụng (Chỉ hỗ trợ HTTP Proxy)"]
        ToolOld["Tool MMO / Bot Cũ<br/>(Chỉ nhận HTTP Proxy)"]
        Scraper["Crawler / Script Python<br/>(urllib / requests HTTP)"]
        AndroidEmu["Giả Lập Android / Phone LAN<br/>(Cấu hình Wi-Fi Manual HTTP)"]
    end

    subgraph BridgeEngineLayer ["2. Tầng OCProxyManager (Local Bridge Engine - Port 30000+)"]
        ToolOld -->|"HTTP CONNECT :30000"| Inbound1["Inbound HTTP Listener :30000<br/>(Sing-box Bridge Instance 1)"]
        Scraper -->|"HTTP GET/POST :30001"| Inbound2["Inbound HTTP Listener :30001<br/>(Sing-box Bridge Instance 2)"]
        AndroidEmu -->|"HTTP CONNECT :3000N"| InboundN["Inbound HTTP Listener :3000N<br/>(Sing-box Bridge Instance N)"]
        
        subgraph ProtocolTranslation ["Lõi Dịch Giao Thức (Sing-box Protocol Translation)"]
            Inbound1 -->|"Bóc tách HTTP Payload<br/>Đóng gói SOCKS5 Frame"| Outbound1["Outbound SOCKS5 Client 1"]
            Inbound2 -->|"Bóc tách HTTP Payload<br/>Đóng gói SOCKS5 Frame"| Outbound2["Outbound SOCKS5 Client 2"]
            InboundN -->|"Bóc tách HTTP Payload<br/>Đóng gói SOCKS5 Frame"| OutboundN["Outbound SOCKS5 Client N"]
        end

        AuthModule["Bộ Xác Thực Nội Bộ (Tùy chọn)<br/>User/Pass Authentication"] -.-> Inbound1
    end

    subgraph UpstreamSOCKS ["3. Nhà Cung Cấp SOCKS5 Nguồn (Third-Party SOCKS5 Providers)"]
        Outbound1 -->|"SOCKS5 Handshake"| UpstreamNode1["Upstream SOCKS5 Server 1<br/>(1.2.3.4:1080)"]
        Outbound2 -->|"SOCKS5 Auth (User/Pass)"| UpstreamNode2["Upstream SOCKS5 Server 2<br/>(5.6.7.8:1080)"]
        OutboundN -->|"SOCKS5 Handshake"| UpstreamNodeN["Upstream SOCKS5 Server N<br/>(9.10.11.12:8080)"]
    end

    subgraph InternetExit ["4. Internet Đích (Target Websites)"]
        UpstreamNode1 --> Target1["Facebook / Google"]
        UpstreamNode2 --> Target2["Amazon / eBay"]
        UpstreamNodeN --> Target3["Website cần Crawl"]
    end
```

---

## 3. Các Thành Phần Cốt Lõi (Core Components)

### 3.1. Bộ Phân Tích Định Dạng Proxy Nguồn (Proxy String Parser)
Hỗ trợ tự động nhận diện và bóc tách mọi biến thể cú pháp của proxy SOCKS5 đầu vào:
1. `ip:port` (Proxy SOCKS5 không có user/pass).
2. `ip:port:username:password` (Định dạng phổ biến nhất của các shop bán proxy).
3. `username:password@ip:port` (Định dạng URL chuẩn RFC).
4. `socks5://username:password@ip:port` (Định dạng có kèm giao thức).

### 3.2. Lõi Chuyển Đổi Sing-box (`app/core/singbox.py` & `sing-box.exe`)
Mỗi cầu nối là một tiến trình con siêu nhẹ (`bridge-{port}`), được điều khiển qua file cấu hình JSON:
* **Khối `inbounds` (Đón nhận HTTP):**
  - Giao thức: `"type": "http"`.
  - Lắng nghe: `0.0.0.0:{listen_port}` (mặc định bắt đầu từ `30000`).
  - Hỗ trợ đầy đủ các phương thức HTTP tiêu chuẩn: `GET`, `POST`, `PUT`, `DELETE` và đặc biệt là `HTTP CONNECT` (dùng cho các kết nối HTTPS / SSL Tunneling).
  - Tích hợp lớp bảo mật xác thực nội bộ: Cho phép đặt tài khoản/mật khẩu riêng để bảo vệ proxy khỏi bị người khác quét lén trong mạng LAN.
* **Khối `outbounds` (Phát ra SOCKS5):**
  - Giao thức: `"type": "socks"` (SOCKS Version 5).
  - Trỏ thẳng tới địa chỉ máy chủ SOCKS5 nguồn (`server`, `server_port`).
  - Tự động nạp tài khoản/mật khẩu của SOCKS5 nguồn (`username`, `password`) nếu có.
* **Khối `route`:**
  - Khớp trực tiếp luồng traffic từ Inbound HTTP sang Outbound SOCKS5 mà không qua bất kỳ bộ lọc trung gian nào, đảm bảo tốc độ tối đa.

### 3.3. Cơ Chế Khởi Động Song Song (Non-Blocking Batch Startup)
Khi người dùng nạp danh sách 50 hay 100 proxy SOCKS5 cùng lúc:
* Thay vì khởi động tuần tự từng tiến trình làm đơ giao diện, hệ thống áp dụng cơ chế **Spawn Batch Đa Nhiệm**:
  - Toàn bộ file cấu hình JSON được ghi ra đĩa `configs/config_bridge_{port}.json`.
  - Các tiến trình Sing-box được gọi chạy đồng thời không đợi (`wait_ms = 0`).
  - Chỉ mất khoảng **1–2 giây** để toàn bộ 100 cầu nối cùng hoạt động.

### 3.4. Kiểm Tra IP Tự Động Trong Nền (Background WAN IP Probing)
Ngay sau khi các cầu nối mở cổng thành công:
* Backend kích hoạt tác vụ ngầm kiểm tra kết nối xuyên qua từng bridge tới `http://ip-api.com` hoặc `http://api.ipify.org`.
* Tự động xác định xem proxy SOCKS5 nguồn còn sống (`Live`) hay đã chết (`Die`), đồng thời lấy chính xác Real WAN IP và cờ quốc gia hiển thị lên giao diện.

---

## 4. Chi Tiết Các Luồng Logic Hoạt Động (Detailed End-to-End Logic Flows)

### 4.1. Luồng Tạo Cầu Nối (Bridge Creation Flow)

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng (Frontend UI)
    participant API as Backend FastAPI (/api/bridges)
    participant Singbox as SingBoxManager
    participant DB as Database (db.json)

    User->>API: POST /api/bridges (Danh sách SOCKS5, Port bắt đầu, Auth User/Pass)
    API->>API: Phân tách danh sách SOCKS5 từng dòng
    
    loop Với từng dòng proxy SOCKS5
        API->>API: Bóc tách host, port, user, pass nguồn
        API->>Singbox: generate_bridge_config(listen_port, host, port, user, pass, auth)
        Singbox->>Singbox: Ghi configs/config_bridge_{listen_port}.json
        Singbox->>Singbox: Khởi chạy tiến trình sing-box.exe bridge-{listen_port}
        API->>DB: add_bridge({id, local_port, upstream_socks, status="live"})
    end

    API->>DB: Lưu dữ liệu vào db.json
    API-->>User: Trả về danh sách cầu nối đã tạo thành công
    User->>User: Cập nhật bộ đếm & Hiển thị danh sách cầu nối
```

### 4.2. Luồng Xử Lý Gói Tin Thời Gian Thực (Data Relay Flow)

Khi một phần mềm (Client) gửi request qua cổng HTTP Bridge:

```mermaid
sequenceDiagram
    autonumber
    participant Client as Tool MMO / Trình duyệt
    participant Bridge as Cầu Nối Local (Port 30000)
    participant Upstream as SOCKS5 Nguồn
    participant Web as Trang Web Đích (Facebook/Google)

    Client->>Bridge: HTTP CONNECT www.facebook.com:443 HTTP/1.1
    Note over Bridge: Sing-box chuyển đổi lệnh HTTP CONNECT sang gói SOCKS5 CMD 0x01 (CONNECT)
    Bridge->>Upstream: SOCKS5 Request: Connect to www.facebook.com:443
    Upstream->>Web: TCP Handshake tới Facebook
    Web-->>Upstream: TCP SYN-ACK
    Upstream-->>Bridge: SOCKS5 Response: Connection Established (0x00)
    Bridge-->>Client: HTTP/1.1 200 Connection Established
    
    Note over Client,Web: Đường hầm SSL/TLS mã hóa end-to-end bắt đầu truyền dữ liệu
    Client->>Bridge: Encrypted TLS Traffic (HTTPS)
    Bridge->>Upstream: SOCKS5 Raw TCP Stream
    Upstream->>Web: Encrypted TLS Traffic
```

---

## 5. Đặc Tả File Cấu Hình Cầu Nối Sing-box

Mỗi cổng bridge được cấu hình tại file `configs/config_bridge_{port}.json`:

```json
{
  "log": {
    "level": "warn",
    "timestamp": true
  },
  "inbounds": [
    {
      "type": "http",
      "tag": "in-http-30000",
      "listen": "0.0.0.0",
      "listen_port": 30000,
      "users": [
        {
          "username": "my_user",
          "password": "my_password"
        }
      ]
    }
  ],
  "outbounds": [
    {
      "type": "socks",
      "tag": "out-socks-upstream",
      "server": "103.149.28.10",
      "server_port": 1080,
      "username": "socks_user_123",
      "password": "socks_password_abc"
    }
  ],
  "route": {
    "rules": [
      {
        "inbound": ["in-http-30000"],
        "outbound": "out-socks-upstream"
      }
    ]
  }
}
```

* **`users` trong Inbound:** Nếu không bật xác thực, mảng `users` để rỗng, cho phép kết nối trực tiếp không cần mật khẩu.
* **`outbounds.type = "socks"`:** Tự động bắt tay SOCKS5 theo chuẩn RFC 1928, tương thích với cả IPv4 và tên miền (FQDN).

---

## 6. So Sánh Giao Thức HTTP Proxy vs SOCKS5 Proxy

| Tiêu Chí | HTTP Proxy (Thành Phẩm Bridge) | SOCKS5 Proxy (Nguồn Cấp) |
| :--- | :--- | :--- |
| **Tầng mạng (OSI Layer)** | Tầng 7 (Application Layer) | Tầng 5 (Session / Transport Layer) |
| **Phương thức hỗ trợ** | HTTP, HTTPS (qua `CONNECT`), FTP | Bất kỳ luồng TCP nào (và cả UDP) |
| **Mức độ tương thích tool** | **Tương thích 100%** với mọi phần mềm từ cổ điển đến hiện đại | Một số tool bot / script đời cũ không hỗ trợ |
| **Bảo mật Header** | Có thể bị soi các trường `Via`, `X-Forwarded-For` (nếu proxy đểu) | Trong suốt hoàn toàn, không can thiệp nội dung |
| **Xác thực User/Pass** | Basic Authentication (`Proxy-Authorization`) | SOCKS5 Subnegotiation (RFC 1929) |

---

## 7. Hướng Dẫn Sử Dụng & Tích Hợp Lập Trình

### 7.1. Định dạng xuất để copy nạp vào Tool MMO
Sau khi tạo cầu nối, người dùng bấm nút **"Copy Tất Cả HTTP"** trên giao diện:
* Nếu không đặt mật khẩu nội bộ:
  ```text
  192.168.1.192:30000
  192.168.1.192:30001
  192.168.1.192:30002
  ```
* Nếu có đặt mật khẩu nội bộ (`user:pass`):
  ```text
  192.168.1.192:30000:admin:secret123
  192.168.1.192:30001:admin:secret123
  192.168.1.192:30002:admin:secret123
  ```

### 7.2. Code mẫu Python sử dụng HTTP Bridge thành phẩm
```python
import requests

# Cổng HTTP Bridge do OCProxyManager tạo ra
HTTP_PROXY = "http://192.168.1.192:30000"
# Nếu có mật khẩu nội bộ: "http://admin:secret123@192.168.1.192:30000"

proxies = {
    "http": HTTP_PROXY,
    "https": HTTP_PROXY
}

def check_traffic():
    print("🚀 Gửi request qua cổng HTTP Proxy :30000...")
    # Thư viện requests chỉ cần kết nối HTTP Proxy thông thường
    # Sing-box sẽ tự động dịch sang SOCKS5 nguồn để ra Internet
    resp = requests.get("https://api.ipify.org?format=json", proxies=proxies, timeout=10)
    print("🌐 Real WAN IP nhận diện ngoài Internet:", resp.json()["ip"])

if __name__ == "__main__":
    check_traffic()
```

### 7.3. Lệnh kiểm tra nhanh bằng cURL
```bash
curl -x http://192.168.1.192:30000 https://api.ipify.org
```

---

## 8. Tổng Kết Ưu Thế Kỹ Thuật

1. **Khắc phục triệt để sự không tương thích:** Biến mọi nguồn proxy SOCKS5 thành HTTP Proxy để sử dụng cho 100% các phần mềm MMO hiện có.
2. **Độ trễ chuyển đổi cực thấp (< 2ms):** Lõi Sing-box được viết bằng ngôn ngữ Go tối ưu bộ nhớ đệm, chuyển đổi giao thức trực tiếp trong RAM mà không làm suy hao băng thông mạng.
3. **Quản lý tập trung tiện lợi:** Hỗ trợ tạo hàng loạt, kiểm tra Live/Die tự động, bật/tắt từng cổng và 1-Click Copy toàn bộ danh sách.
4. **Chia sẻ mạng nội bộ mạnh mẽ:** Cho phép nhiều máy tính, máy ảo (VMware, LDPlayer) hoặc điện thoại thông minh cùng mạng Wi-Fi/LAN cùng khai thác chung kho proxy.
