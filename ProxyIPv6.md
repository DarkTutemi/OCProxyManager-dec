# Kiến Trúc & Cơ Chế Hoạt Động Của Tab "Proxy IPv6"
**OCProxy Manager v2.2 — High-Concurrency IPv6 Subnet LAN Proxy Architecture**

---

## 1. Giới Thiệu & Mục Đích Kiến Trúc

### 1.1. Bài toán kỹ thuật thực tế
* **Sự khan hiếm và đắt đỏ của IPv4:** Địa chỉ IPv4 công cộng trên toàn cầu đã cạn kiệt. Chi phí thuê proxy IPv4 dân cư hoặc datacenter ngày càng tăng cao, trong khi nhiều nền tảng (Facebook, Google, TikTok, Instagram, YouTube) đã hỗ trợ 100% giao thức **IPv6**.
* **Tiềm năng vô tận của mạng IPv6:** Hầu hết các nhà mạng cáp quang dân dụng tại Việt Nam (Viettel, VNPT, FPT) và các nhà cung cấp VPS/Server quốc tế hiện nay đều tự động cấp phát cho mỗi đường truyền một **dải mạng IPv6 tiền tố `/64`** (IPv6 Prefix Delegation).
* **Con số khổng lồ từ subnet `/64`:** Một dải mạng `/64` sở hữu:
  $$2^{128 - 64} = 2^{64} = 18,446,744,073,709,551,616 \text{ địa chỉ IP công cộng sạch}$$
  (Hơn **18.4 tỷ tỷ** địa chỉ IP hoàn toàn miễn phí trên chính đường truyền Internet nhà bạn).
* **Rào cản trên Windows:** Mặc định hệ điều hành Windows chỉ tự sinh 1 hoặc 2 địa chỉ IPv6 tạm thời (Temporary SLAAC Address). Windows không có công cụ dựng sẵn để tạo ra hàng ngàn địa chỉ IPv6 và biến chúng thành các cổng Proxy riêng lẻ để nuôi tài khoản hay chạy bot.

### 1.2. Giải pháp của OCProxyManager
Tab **"Proxy IPv6"** giải quyết trọn vẹn rào cản trên:
* Tự động quét card mạng vật lý (Ethernet/Wi-Fi), phát hiện tiền tố IPv6 `/64` do nhà mạng cấp.
* Sử dụng công nghệ **Win32 IPHLPAPI C-Level Bindings** kết hợp xử lý song song đa luồng để **gán hàng trăm/hàng ngàn địa chỉ IPv6 ngẫu nhiên trực tiếp vào Card mạng Windows**.
* Mở các cổng Proxy SOCKS5/HTTP cục bộ (dải mặc định `20000 – 29999`). Mỗi cổng khi có kết nối sẽ **ép buộc gói tin đi ra ngoài Internet bằng một địa chỉ IPv6 riêng biệt**.
* Hỗ trợ tự động mở Windows Firewall, xoay IPv6 tức thì (1-Click Rotate) hoặc hẹn giờ tự động đổi dải IPv6 ngầm.

---

## 2. Sơ Đồ Kiến Trúc Hệ Thống (Architecture Flowchart)

```mermaid
flowchart TD
    subgraph ClientLayer ["1. Tầng Client & Ứng Dụng (User Applications)"]
        Browser1["Profile Trình duyệt 1<br/>(IPv4: 192.168.1.x:20000)"]
        Browser2["Profile Trình duyệt 2<br/>(IPv4: 192.168.1.x:20001)"]
        BrowserN["Tool Tự Động / Bot MMO N<br/>(IPv4: 192.168.1.x:2000N)"]
    end

    subgraph ProxyManagerLayer ["2. Tầng OCProxyManager (Local Core Engine)"]
        Browser1 -->|"SOCKS5 / HTTP Inbound"| ProxyInst1["ProxyInstance 1 (Port :20000)"]
        Browser2 -->|"SOCKS5 / HTTP Inbound"| ProxyInst2["ProxyInstance 2 (Port :20001)"]
        BrowserN -->|"SOCKS5 / HTTP Inbound"| ProxyInstN["ProxyInstance 3 (Port :2000N)"]
        
        subgraph SocketBindingEngine ["Lõi Socket Source-Binding Engine"]
            ProxyInst1 -->|"Bind Outbound Socket<br/>setsockopt(AF_INET6)"| IPv6_1["IPv6 Address 1<br/>2001:ee0:1234:5678:a1b2:c3d4:e5f6:0001"]
            ProxyInst2 -->|"Bind Outbound Socket<br/>setsockopt(AF_INET6)"| IPv6_2["IPv6 Address 2<br/>2001:ee0:1234:5678:f7e8:d9c0:b1a2:0002"]
            ProxyInstN -->|"Bind Outbound Socket<br/>setsockopt(AF_INET6)"| IPv6_N["IPv6 Address N<br/>2001:ee0:1234:5678:1122:3344:5566:000N"]
        end

        subgraph ManagementModules ["Các Module Quản Lý Cốt Lõi"]
            IPv6Mgr["IPv6Manager<br/>(Quét /64 Prefix & Gán IP)"]
            FirewallMgr["FirewallManager<br/>(Mở port Windows Defender)"]
            GroupMgr["GroupManager<br/>(Quản lý vòng đời & Timer)"]
        end
    end

    subgraph WindowsKernelNIC ["3. Tầng Kernel & Card Mạng Windows (Win32 IPHLPAPI)"]
        IPv6_1 --> Adapter["Card Mạng Vật Lý (Ethernet / Wi-Fi)<br/>Gán hàng ngàn địa chỉ Unicast IPv6<br/>(SkipAsSource = True)"]
        IPv6_2 --> Adapter
        IPv6_N --> Adapter
    end

    subgraph ISPAndInternet ["4. Nhà Mạng & Internet Đích (ISP Fiber & Target Websites)"]
        Adapter -->|"Đường truyền Cáp quang (Viettel/VNPT/FPT)<br/>Subnet /64 Delegated"| FiberRouter["Modem / Gateway Nhà Mạng"]
        FiberRouter -->|"IPv6 Exit 1"| Meta["Facebook / Instagram / Threads"]
        FiberRouter -->|"IPv6 Exit 2"| Google["Google / YouTube / Gmail"]
        FiberRouter -->|"IPv6 Exit N"| TikTok["TikTok / Douyin"]
    end
```

---

## 3. Các Thành Phần Cốt Lõi (Core Components)

### 3.1. IPv6 Manager (`core/ipv6/ipv6_manager.py` & `app/services/ipv6_service.py`)
Là module trung tâm phụ trách tương tác trực tiếp với giao thức mạng cấp hệ điều hành:
1. **Tự động nhận diện Card mạng & Prefix (Auto-Detection):**
   - Quét danh sách giao diện mạng qua lệnh: `netsh interface ipv6 show interfaces`.
   - Lọc các địa chỉ IPv6 Global Unicast (bỏ qua các địa chỉ nội bộ `fe80::` Link-Local, `::1` Loopback).
   - Trích xuất tiền tố mạng công cộng 64-bit do modem/router cấp (ví dụ: `2001:ee0:abcd:1234::/64`).
   - Cho phép người dùng nhập thủ công **Custom Prefix** hoặc **Custom Interface** nếu dùng mạng chuyên biệt.
2. **Sinh ngẫu nhiên địa chỉ IPv6 chuẩn mật mã:**
   - Cố định 64 bit đầu của mạng (`Network Prefix`).
   - Sử dụng thư viện mật mã an toàn `secrets.randbits(64)` để sinh 64 bit định danh máy trạm (`Interface Identifier / Host ID`).
   - Kết hợp thành địa chỉ IPv6 hợp lệ 128-bit:
     $$\text{Full IPv6} = \text{Prefix}_{64} \;\|\; \text{HostID}_{64}$$
3. **Cơ chế gán IP tốc độ cao (High-Performance Batch Binding):**
   - **Tầng ưu tiên 1 (Win32 Native API):** Sử dụng `iphlpapi.dll` qua `ctypes`:
     - Hàm `ConvertInterfaceAliasToLuid` chuyển đổi tên Card mạng sang định danh LUID.
     - Hàm `CreateUnicastIpAddressEntry` gán trực tiếp địa chỉ vào kernel mạng với cờ:
       * `SkipAsSource = True`: Cực kỳ quan trọng! Giúp các phần mềm thông thường trên máy tính không bị nhận nhầm các IP này làm IP mặc định.
       * `ValidLifetime = Infinite (0xFFFFFFFF)`: Địa chỉ tồn tại vĩnh viễn cho đến khi xóa nhóm.
   - **Tầng dự phòng 2 (Fallback Netsh):** Nếu Win32 API bị chặn quyền, tự động chuyển sang luồng lệnh đa luồng:
     ```cmd
     netsh interface ipv6 add address interface="Ethernet" address=2001:ee0:...
     ```
4. **Dọn dẹp tự động (Auto-Flush & Cleanup):**
   - Khi xóa nhóm hoặc tắt phần mềm, hàm `flush_all_manual_addresses` sử dụng `DeleteUnicastIpAddressEntry` gỡ bỏ toàn bộ IP đã gán, trả card mạng về trạng thái sạch sẽ ban đầu, không để lại rác trong Windows Registry.

### 3.2. Proxy Instance (`core/ipv6/proxy_instance.py`)
Module đảm nhiệm vai trò máy chủ trung chuyển gói tin:
* **Lắng nghe (Inbound):** Mở socket TCP trên `0.0.0.0:{port}` (hỗ trợ cả kết nối IPv4 từ mạng nội bộ LAN, 127.0.0.1 hoặc các thiết bị khác trong cùng Wi-Fi/Switch).
* **Định tuyến nguồn (Source Binding):**
  - Khi có request gửi tới từ Client, tiến trình tạo một socket đi ra Internet (`AF_INET6`, `SOCK_STREAM`).
  - Gọi lệnh `bind((source_ipv6, 0))` để ép buộc gói tin phải mang đúng địa chỉ IPv6 được chỉ định làm địa chỉ nguồn.
* **Xác thực bảo mật:** Tích hợp kiểm tra User / Password (Basic Authentication cho HTTP và Subnegotiation RFC 1929 cho SOCKS5).

### 3.3. Firewall Manager (`core/ipv6/firewall_manager.py`)
* Tự động tạo rule trên Windows Defender Firewall:
  ```cmd
  netsh advfirewall firewall add rule name="OCProxy_IPv6_Port_{port}" dir=in action=allow protocol=TCP localport={port}
  ```
* Đảm bảo các máy ảo (VMware, LDPlayer, Nox), điện thoại hoặc máy tính khác trong mạng LAN có thể kết nối mượt mà tới các cổng proxy mà không bị tường lửa Windows chặn.

### 3.4. Group Manager (`core/ipv6/group_manager.py`)
* Điều phối số lượng cổng (Count), dải cổng bắt đầu (`start_port`, mặc định từ `20000`).
* Quản lý bộ đếm thời gian tự động xoay IP ngầm (`_rotate_timer`).

---

## 4. Chi Tiết Các Luồng Logic Hoạt Động (Detailed End-to-End Logic Flows)

### 4.1. Luồng Khởi Tạo Nhóm Proxy IPv6

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng (Frontend UI)
    participant API as Backend FastAPI (/api/v6/groups)
    participant IPv6Mgr as IPv6Manager
    participant Kernel as Windows Network Stack (iphlpapi.dll)
    participant Proxy as ProxyInstance Core
    participant FW as FirewallManager

    User->>API: POST /api/v6/groups (Tên nhóm, Card mạng, Số cổng, Port bắt đầu, Auth)
    API->>IPv6Mgr: detect_interface_and_prefix()
    IPv6Mgr-->>API: Trả về Prefix khả dụng (vd: 2001:ee0:1234:5678::/64)
    
    API->>IPv6Mgr: generate_addresses(count=N)
    IPv6Mgr-->>API: Danh sách N địa chỉ IPv6 ngẫu nhiên
    
    API->>IPv6Mgr: add_addresses_batch(interface, addresses)
    loop N địa chỉ
        IPv6Mgr->>Kernel: CreateUnicastIpAddressEntry(IPv6, SkipAsSource=True)
    end
    Kernel-->>IPv6Mgr: Xác nhận đã gán thành công vào Card mạng

    loop Từng cổng từ start_port đến start_port + count - 1
        API->>Proxy: Start Instance(port, source_ipv6, auth_user, auth_pass)
        Proxy->>Proxy: Listen 0.0.0.0:port & Bind source_ipv6
        API->>FW: add_rule(port) -> Mở Windows Firewall
    end

    API-->>User: Trả về kết quả: Danh sách N Proxy IPv6 đang chạy (LIVE)
    User->>User: Hiển thị bảng danh sách Proxy và biểu tượng cờ mạng
```

### 4.2. Luồng Xoay Địa Chỉ IPv6 Tự Động & Thủ Công

Khi người dùng bấm **"Xoay ngay"** hoặc Timer tự động kích hoạt:
1. **Sinh địa chỉ mới:** `IPv6Manager` sinh một Host ID 64-bit ngẫu nhiên mới dưới dải Prefix hiện tại $\rightarrow$ `new_ipv6`.
2. **Gán IP mới vào Card mạng:** Gọi `CreateUnicastIpAddressEntry(new_ipv6)` vào Windows Network Stack.
3. **Cập nhật Proxy Instance:** Cập nhật biến `source_ipv6 = new_ipv6` trong tiến trình Proxy. Mọi kết nối mới từ thời điểm này sẽ lập tức mang địa chỉ IPv6 mới.
4. **Thu hồi IP cũ:** Gọi `DeleteUnicastIpAddressEntry(old_ipv6)` để giải phóng bộ nhớ card mạng.
5. **Thời gian chuyển đổi:** Diễn ra trong **dưới 0.1 giây**, không làm gián đoạn cổng proxy đang lắng nghe.

---

## 5. Bảng So Sánh Giữa Proxy via VPN và Proxy IPv6

| Tiêu Chí | Proxy via VPN (Tab 1) | Proxy IPv6 (Tab 2) |
| :--- | :--- | :--- |
| **Giao thức mạng ra Internet** | IPv4 (và IPv6 nếu VPN hỗ trợ) | **IPv6 thuần túy (Pure IPv6)** |
| **Nguồn cấp IP** | Cụm máy chủ của nhà cung cấp VPN | **Chính đường truyền Internet nhà bạn (ISP)** |
| **Số lượng IP tối đa** | Phụ thuộc vào số server VPN (~vài ngàn) | **Vô tận** ($18.4$ tỷ tỷ IP trên mỗi đường mạng) |
| **Chi phí duy trì** | Cần tài khoản VPN (Proton, PIA, Surfshark...) | **Hoàn toàn miễn phí 100%** |
| **Độ tin cậy của IP (Trust Score)** | IP Data Center (Hosting ASN) | **IP Dân cư thật 100% (Residential ISP ASN)** |
| **Phạm vi vị trí địa lý** | Đổi sang nhiều quốc gia (Mỹ, Nhật, Đức...) | **Cố định theo vị trí nhà mạng tại Việt Nam** |
| **Nền tảng hỗ trợ tốt nhất** | Mọi website trên Internet | Facebook, Google, YouTube, TikTok, Instagram |

---

## 6. Hướng Dẫn Tích Hợp Webhook Xoay Proxy IPv6 Cho Tool MMO

### 6.1. Gọi API xoay IPv6 cho một cổng cụ thể
```http
POST http://127.0.0.1:8000/api/v6/proxy/rotate
Content-Type: application/json

{
  "port": 20000
}
```

**JSON phản hồi:**
```json
{
  "status": "success",
  "message": "Proxy port 20000 rotated successfully",
  "old_ipv6": "2001:ee0:1234:5678:aaaa:bbbb:cccc:0001",
  "new_ipv6": "2001:ee0:1234:5678:9999:8888:7777:0002"
}
```

### 6.2. Đoạn mã Python tự động đổi IPv6 sau mỗi tác vụ
```python
import requests
import time

PROXY_PORT = 20000
ROTATE_API = "http://127.0.0.1:8000/api/v6/proxy/rotate"
PROXIES = {
    "http": f"socks5://127.0.0.1:{PROXY_PORT}",
    "https": f"socks5://127.0.0.1:{PROXY_PORT}"
}

def rotate_ipv6():
    # 1. Gửi lệnh đổi IPv6
    print(f"🔄 Đang xoay địa chỉ IPv6 cổng {PROXY_PORT}...")
    res = requests.post(ROTATE_API, json={"port": PROXY_PORT}).json()
    print(f"✅ IPv6 mới: {res.get('new_ipv6')}")

    # 2. Kiểm tra IP thực tế qua trang kiểm tra IPv6 công cộng
    try:
        check_res = requests.get("https://api64.ipify.org?format=json", proxies=PROXIES, timeout=5).json()
        print(f"🌐 IP nhận diện ngoài Internet: {check_res['ip']}")
    except Exception as e:
        print(f"Lỗi kiểm tra IP: {e}")

if __name__ == "__main__":
    rotate_ipv6()
```

---

## 7. Tổng Kết Ưu Thế Kỹ Thuật

1. **Khai thác tài nguyên vô tận:** Biến đường truyền gia đình thành mỏ proxy dân cư IPv6 chất lượng cao mà không tốn bất kỳ chi phí mua proxy hàng tháng nào.
2. **Công nghệ Win32 Native:** Gán hàng ngàn IP mượt mà, không giật lag, không xung đột bảng định tuyến Windows.
3. **Độ Trust IP tuyệt đối:** Là IP dân cư thật của các nhà mạng lớn (Viettel/VNPT/FPT), rất khó bị các nền tảng lớn checkpoint hoặc chặn dải IP.
4. **Tương thích toàn diện:** Nhận kết nối SOCKS5/HTTP từ mọi giả lập Android, Profile Antidetect và tool MMO trong mạng LAN.
