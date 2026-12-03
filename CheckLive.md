# Kiến Trúc & Cơ Chế Hoạt Động Của Tab "Check Live Proxy"
**OCProxy Manager v2.2 — High-Concurrency Real Probing Engine**

---

## 1. Giới Thiệu & Mục Đích Kiến Trúc

### 1.1. Thực trạng & Hạn chế của các công cụ Check Proxy thông thường
Trong các hoạt động MMO, tự động hóa, cào dữ liệu (scraping) và nuôi tài khoản:
* **Check giả lập / Mocking:** Một số phần mềm trên thị trường kiểm tra proxy bằng cách chỉ "ping" ICMP hoặc mở TCP socket cơ bản tới `IP:Port`. Proxy mở cổng TCP nhưng upstream đã chết, tài khoản bị khóa hoặc proxy không thể ra được Internet thực tế vẫn bị báo nhầm là "Live".
* **Độ trễ đo sai (Fake Latency):** Báo ping 0.00s hoặc vài mili-giây cục bộ thay vì đo thời gian khứ hồi (Round-Trip Time - RTT) từ máy tính $\rightarrow$ Proxy $\rightarrow$ Server Internet $\rightarrow$ Proxy $\rightarrow$ Máy tính.
* **Nghẽn luồng & Treo UI (Blocking I/O):** Sử dụng thư viện đồng bộ (synchronous requests) gây đơ giật giao diện khi kiểm tra hàng trăm, hàng nghìn proxy cùng lúc.
* **Thiếu khả năng tự động nhận diện giao thức:** Bắt buộc người dùng phải tự phân loại thủ công đâu là proxy HTTP, đâu là SOCKS5.

### 1.2. Giải pháp của OCProxyManager (Tab Check Live)
Tab **"Check Live"** được thiết kế như một **công cụ kiểm thử proxy chuẩn công nghiệp** với các cam kết:
1. **100% Real Internet Probing:** Kiểm tra thực tế bằng cách gửi request qua proxy ra ngoài Internet tới các dịch vụ IP Echo công cộng (`ip-api.com`, `api.ipify.org`). Chỉ khi nhận được phản hồi HTTP 200 kèm payload IP hợp lệ mới đánh dấu `LIVE`.
2. **Kiến trúc Bất đồng bộ Non-blocking:** Kết hợp **FastAPI + AsyncIO + Aiohttp + Aiohttp-Socks** với cơ chế **WebSocket 2 chiều (`/ws/check-live`)** truyền tải kết quả thời gian thực về giao diện người dùng.
3. **Bộ điều phối luồng linh hoạt (Dynamic Semaphore):** Hỗ trợ tùy chỉnh từ 5 đến 50 luồng đồng thời, kiểm soát chặt chẽ Socket File Descriptors của hệ điều hành, không gây sập mạng hoặc drop gói tin.
4. **Auto Protocol Detection:** Tự động bắt tay SOCKS5, nếu không thành công sẽ tự động fallback sang HTTP CONNECT mà không cần người dùng can thiệp.
5. **Thước đo độ trễ thực tế (Precision RTT Timer):** Sử dụng `time.perf_counter()` đo lường chính xác từng phần trăm giây (độ trễ bao gồm cả thời gian bắt tay SSL/TLS và DNS lookup).

---

## 2. Sơ Đồ Kiến Trúc Hệ Thống (Architecture Flowchart)

```mermaid
flowchart TD
    subgraph ClientUI ["1. Giao Diện Người Dùng (Frontend Vue / Tailwind / WebSocket)"]
        UI_Input["Nhập danh sách proxy<br/>(Textarea hàng loạt)"]
        UI_Config["Cấu hình kiểm tra:<br/>- Luồng: 5..50<br/>- Timeout: 3s..15s<br/>- Loại: Auto / HTTP / SOCKS5"]
        UI_PreRender["Pre-render bảng kết quả<br/>(Hiệu ứng 'Checking...' Pulse)"]
        UI_Table["Bảng hiển thị kết quả thời gian thực<br/>(Status, WAN IP, Quốc gia, Type, Latency)"]
        UI_Export["Bộ lọc & Xuất dữ liệu:<br/>- Copy Live<br/>- Copy Die<br/>- Xóa Die"]
    end

    subgraph WSTransport ["2. Kênh Giao Tiếp Thời Gian Thực (WebSocket Layer)"]
        WS_Start["Gửi lệnh bắt đầu:<br/>{action: 'start', proxies, concurrency, timeout, proxy_type}"]
        WS_Stream["Nhận Stream Kết Quả JSON<br/>{index, status, real_ip, country, type, latency}"]
        WS_Stop["Gửi lệnh hủy:<br/>{action: 'stop'}"]
    end

    subgraph BackendEngine ["3. Động Cơ Kiểm Thử Bất Đồng Bộ (app/main.py)"]
        Parser["Parser chuẩn hóa định dạng<br/>ip:port / ip:port:user:pass"]
        LocalHostRoute["Smart Localhost Resolver<br/>0.0.0.0 ➔ 127.0.0.1"]
        AsyncSemaphore["Bộ giới hạn luồng Asyncio Semaphore<br/>max_concurrency: 5..50"]
        Timer["Bộ bấm giờ chuẩn xác cao<br/>time.perf_counter()"]
    end

    subgraph ProbingCore ["4. Lõi Dò Thăm Giao Thức (Two-Phase Protocol Probing)"]
        direction TB
        Phase1["Phase 1: Thử SOCKS5 Handshake<br/>(aiohttp-socks ProxyConnector)"]
        Phase2["Phase 2: Fallback HTTP CONNECT<br/>(aiohttp standard HTTP Proxy)"]
    end

    subgraph ExternalVerify ["5. Điểm Kiểm Tra Internet Thực Tế (Internet Target)"]
        TargetAPI1["http://ip-api.com/json/...<br/>(Truy xuất Real IP, Quốc gia, Country Code)"]
        TargetAPI2["http://api.ipify.org?format=json<br/>(Dự phòng fallback)"]
    end

    UI_Input & UI_Config -->|"Bấm 'Bắt đầu kiểm tra'"| UI_PreRender
    UI_PreRender --> WS_Start
    WS_Start --> AsyncSemaphore

    AsyncSemaphore -->|"Phân phối từng Proxy Task"| Parser
    Parser --> LocalHostRoute
    LocalHostRoute --> Timer

    Timer --> Phase1
    Phase1 -->|"Thành công (HTTP 200)"| RecordSuccess["Xác nhận SOCKS5 Live<br/>Trích xuất Real WAN IP & Quốc gia"]
    Phase1 -->|"Thất bại / Timeout"| CheckPreferred{"Chế độ kiểm tra?"}
    CheckPreferred -->|"Auto hoặc HTTP"| Phase2
    CheckPreferred -->|"Chỉ định SOCKS5"| RecordDie["Xác nhận DIE"]

    Phase2 -->|"Thành công (HTTP 200)"| RecordSuccess2["Xác nhận HTTP Live<br/>Trích xuất Real WAN IP & Quốc gia"]
    Phase2 -->|"Thất bại / Timeout"| RecordDie

    RecordSuccess & RecordSuccess2 --> CalcLatency["Tính RTT: round(t1 - t0, 2)s"]
    RecordDie --> CalcLatency2["Latency: '-'"]

    CalcLatency & CalcLatency2 --> WS_Stream
    WS_Stream -->|"Cập nhật từng dòng ngay lập tức"| UI_Table
    UI_Table --> UI_Export
```

---

## 3. Các Thành Phần Kỹ Thuật Chi Tiết

### 3.1. Chuẩn Hóa Cú Pháp Proxy (`parse_proxy_string`)
Hệ thống tiếp nhận danh sách proxy không đồng nhất từ nhiều nhà cung cấp và chuẩn hóa thành 4 thành phần cơ bản: `(host, port, user, password)`.

```python
def parse_proxy_string(proxy_str: str):
    # Loại bỏ tiền tố giao thức nếu người dùng dán vào
    s = proxy_str.strip().replace("http://", "").replace("https://", "").replace("socks5://", "")
    user, password = None, None
    host, port = "127.0.0.1", 10000

    if "@" in s:
        # Dạng RFC: user:pass@host:port hoặc user@host:port
        auth_part, host_port = s.split("@", 1)
        if ":" in auth_part:
            user, password = auth_part.split(":", 1)
        else:
            user = auth_part
        hp_parts = host_port.split(":")
        host = hp_parts[0]
        port = int(hp_parts[1]) if len(hp_parts) > 1 and hp_parts[1].isdigit() else 80
    elif ":" in s:
        # Dạng phổ thông: host:port:user:pass hoặc host:port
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
```

### 3.2. Xử Lý Cục Bộ Thông Minh (Smart Localhost Routing)
Khi người dùng kiểm tra các proxy do chính OCProxyManager tạo ra ở các tab khác:
* Tab **Proxy via VPN** hoặc **Socks to HTTP** thường sinh proxy lắng nghe trên `0.0.0.0:10000` (để cho phép cả máy mạng LAN kết nối).
* Nếu dùng client gửi request tới `0.0.0.0`, một số phiên bản Windows Socket API sẽ báo lỗi `WSAEADDRNOTAVAIL (10049)`.
* **Cơ chế xử lý:** Hệ thống tự động chuyển đổi `0.0.0.0` $\rightarrow$ `127.0.0.1`, đảm bảo kiểm tra mượt mà cả proxy nội bộ lẫn proxy internet bên ngoài.

---

## 4. Cơ Chế Thử Nghiệm 2 Giai Đoạn (Two-Phase Protocol Probing)

Hàm `test_single_proxy` triển khai cơ chế kiểm tra đa tầng, ưu tiên tốc độ và độ chính xác:

```mermaid
sequenceDiagram
    autonumber
    actor Worker as Asyncio Worker
    participant SOCKS as aiohttp-socks (ProxyConnector)
    participant HTTP as aiohttp (HTTP Proxy)
    participant Echo as ip-api.com Target

    Worker->>Worker: Ghi nhận t0 = time.perf_counter()
    alt Chế độ Auto hoặc SOCKS5
        Worker->>SOCKS: Khởi tạo kết nối SOCKS5 handshake
        SOCKS->>Echo: Gửi HTTP GET /json/?fields=...
        alt SOCKS5 Bắt tay thành công & nhận HTTP 200
            Echo-->>SOCKS: Payload JSON chứa IP & Quốc gia
            SOCKS-->>Worker: Trả về kết quả
            Worker->>Worker: Ghi nhận Type = SOCKS5, tính Latency
        else Thất bại (Connect failed / Timeout)
            SOCKS-->>Worker: Ném ngoại lệ (Exception)
        end
    end

    alt Nếu chưa thành công và Chế độ là Auto hoặc HTTP
        Worker->>HTTP: Fallback khởi tạo kết nối HTTP CONNECT
        HTTP->>Echo: Gửi HTTP GET /json/?fields=...
        alt HTTP CONNECT thành công & nhận HTTP 200
            Echo-->>HTTP: Payload JSON chứa IP & Quốc gia
            HTTP-->>Worker: Trả về kết quả
            Worker->>Worker: Ghi nhận Type = HTTP, tính Latency
        else Thất bại
            HTTP-->>Worker: Ném ngoại lệ (Exception)
            Worker->>Worker: Đánh dấu DIE, Latency = "-"
        end
    end
```

### 4.1. Danh mục Endpoint Dò Thăm (IP Verification Endpoints)
Hệ thống sử dụng các máy chủ cung cấp phản hồi IP tin cậy:
1. `http://ip-api.com/json/?fields=status,query,country,countryCode`: Trả về địa chỉ IP thực tế qua proxy, tên quốc gia và mã ISO 2 ký tự (phục vụ hiển thị cờ quốc gia).
2. `http://api.ipify.org?format=json`: Endpoint dự phòng nếu dịch vụ thứ nhất bị quá tải hoặc chặn rate-limit.

### 4.2. Thời Gian Chờ & Bấm Giờ (Timeout & Precision Latency)
* **Timeout kép (Dual Timeout):**
  ```python
  timeout = aiohttp.ClientTimeout(
      total=timeout_sec, 
      connect=min(3.0, timeout_sec)
  )
  ```
  - `connect=3.0s`: Giới hạn thời gian kết nối TCP ban đầu tới proxy, loại bỏ ngay các proxy "chết hẳn" mà không cần đợi hết toàn bộ `total timeout`.
  - `total=timeout_sec`: Giới hạn tổng thời gian nhận trọn vẹn phản hồi HTTP.
* **Thời gian trễ (RTT Latency):** Được tính bằng sự chênh lệch `time.perf_counter() - t0`. Giá trị này phản ánh đúng 100% tốc độ thực tế mà người dùng sẽ trải nghiệm khi duyệt web qua proxy đó.

---

## 5. Kiến Trúc WebSocket Song Song & Quản Lý Luồng

Giao tiếp giữa giao diện người dùng và backend được thực hiện hoàn toàn qua WebSocket endpoint `/ws/check-live`.

### 5.1. Cấu Trúc Message Trao Đổi

#### 1. Client Gửi Lệnh Bắt Đầu (`start`):
```json
{
  "action": "start",
  "proxies": [
    "1.2.3.4:8080",
    "5.6.7.8:1080:user1:pass1"
  ],
  "concurrency": 10,
  "timeout": 5.0,
  "proxy_type": "auto"
}
```

#### 2. Server Stream Kết Quả Từng Dòng (Ngay khi có kết quả):
```json
{
  "index": 0,
  "status": "live",
  "proxy": "1.2.3.4:8080",
  "real_ip": "1.2.3.4",
  "country": "United States",
  "country_code": "us",
  "type": "HTTP",
  "latency": "1.24",
  "check_time": "08:15:30"
}
```

Nếu proxy chết:
```json
{
  "index": 1,
  "status": "die",
  "proxy": "5.6.7.8:1080:user1:pass1",
  "real_ip": "-",
  "country": "-",
  "country_code": "",
  "type": "-",
  "latency": "-",
  "check_time": "08:15:35"
}
```

#### 3. Server Thông Báo Hoàn Tất:
```json
{
  "type_msg": "done"
}
```

### 5.2. Cơ chế Điều Phối Luồng (`asyncio.Semaphore`)
Để tránh tình trạng gửi hàng ngàn HTTP request đồng thời làm cạn kiệt tài nguyên máy tính (Socket Exhaustion / Memory Spike), backend sử dụng Semaphore:

```python
semaphore = asyncio.Semaphore(max(1, concurrency))

async def worker(idx, p_str):
    async with semaphore:
        res = await test_single_proxy(p_str, timeout_sec=timeout_val, preferred_type=p_type)
        res["index"] = idx
        await websocket.send_json(res)

tasks = [worker(idx, p) for idx, p in enumerate(proxies)]
await asyncio.gather(*tasks)
```
- Khi một tác vụ kiểm tra kết thúc, Semaphore lập tức giải phóng cho proxy tiếp theo trong hàng đợi thực thi mà không có độ trễ nghỉ.

---

## 6. Trải Nghiệm Giao Diện Người Dùng (UI/UX Logic)

1. **Pre-rendering Tức Thì (Instant Feedback):**
   - Khi bấm **"Bắt đầu kiểm tra"**, toàn bộ bảng danh sách lập tức được tạo sẵn với badge trạng thái nhấp nháy `ĐANG KIỂM TRA...`.
   - Người dùng biết ngay hệ thống đã tiếp nhận đúng số lượng dòng và thứ tự index.
2. **Cập nhật theo thời gian thực (Zero Lag In-place Update):**
   - Ngay khi nhận được gói tin WebSocket có trường `"index": N`, hàm JavaScript truy xuất trực tiếp `document.getElementById('live-row-' + N)` và thay thế nội dung ô trạng thái thành `LIVE` (xanh ngọc lục bảo) hoặc `DIE` (đỏ ruby).
   - Thống kê tổng số `Total / Live / Die` tăng dần theo từng giây.
3. **Cơ chế Dừng An Toàn (Stop on Demand):**
   - Nút **"Dừng"** gửi tín hiệu `{action: "stop"}` lên server và lập tức đóng WebSocket client. Các tác vụ đang chạy nền sẽ tự động hủy mà không làm treo ứng dụng.
4. **Bộ Công Cụ Xuất Dữ Liệu (1-Click Data Actions):**
   - **Copy Live:** Trích xuất mảng `liveProxiesList` vào Clipboard, sẵn sàng dán vào các tool MMO.
   - **Copy Die:** Trích xuất các proxy lỗi để gửi trả shop hoặc lọc danh sách.
   - **Xóa Die:** Tự động loại bỏ các dòng bị Die trong ô Textarea nhập liệu, giữ lại danh sách proxy sạch.

---

## 7. Bảng So Sánh Cơ Chế Check Cũ vs Cơ Chế Check Live Mới

| Đặc tính kỹ thuật | Cơ Chế Cũ (Trước Khi Nâng Cấp) | Cơ Chế Check Live v2.2 Hiện Tại |
| :--- | :--- | :--- |
| **Bản chất kiểm tra** | Mock ping cục bộ / Fake response | **100% Real HTTP/SOCKS Request ra Internet** |
| **Địa chỉ IP trả về** | Trích xuất chuỗi thô từ cổng | **Truy vấn Real WAN IP từ `ip-api.com`** |
| **Độ trễ (Latency)** | `0.00s` (Không có ý nghĩa đo đạc) | **Đo RTT thực tế (`0.45s - 4.20s`)** |
| **Nhận diện giao thức** | Gán cứng hoặc không phân biệt | **Tự động bắt tay SOCKS5 $\rightarrow$ Fallback HTTP** |
| **Giao thức truyền dữ liệu**| Polling HTTP định kỳ (Chậm, nặng) | **WebSocket nhị phân 2 chiều (Siêu tốc)** |
| **Quản lý tài nguyên** | Dễ bị quá tải cổng TCP | **Asyncio Semaphore kiểm soát luồng chặt chẽ** |
| **Tương thích nội bộ** | Lỗi khi kiểm tra IP `0.0.0.0` | **Tự động map sang `127.0.0.1`** |

---

## 8. Tóm Tắt & Kết Luận
Tab **Check Live** trong **OCProxy Manager v2.2** không chỉ là một công cụ lọc danh sách proxy đơn thuần, mà là một **hệ thống kiểm định chất lượng kết nối chuyên nghiệp**. Với kiến trúc phản hồi thời gian thực qua WebSocket, bộ đo đạc độ trễ chuẩn xác cao và khả năng tự động thích ứng với cả 2 giao thức HTTP/SOCKS5, hệ thống mang lại độ tin cậy tuyệt đối cho mọi tác vụ MMO và tự động hóa quy mô lớn.
