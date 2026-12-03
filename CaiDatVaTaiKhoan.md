# Kiến Trúc & Cơ Chế Hoạt Động Của Tab "Cài Đặt & Tài Khoản"
**OCProxy Manager v2.2 — Multi-Provider Account Hub & System Infrastructure Core**

---

## 1. Giới Thiệu & Mục Đích Kiến Trúc

### 1.1. Vai trò của Tab Cài Đặt & Tài Khoản
Tab **"Cài đặt & Tài khoản"** (`#content-settings`) đóng vai trò là **Bộ não trung tâm (Core Infrastructure Control Center)** của toàn bộ giải pháp OCProxy Manager:
* **Kho quản lý tài khoản VPN tập trung:** Nơi lưu trữ, cấu hình, giải mã và xác thực thông tin tài khoản của hơn 20 nhà cung cấp VPN hàng đầu thế giới (hỗ trợ cả giao thức siêu tốc WireGuard lẫn giao thức bảo mật cao OpenVPN).
* **Quản trị tham số Web Server:** Điều chỉnh cổng lắng nghe của bảng điều khiển (Port mặc định `8000`), cấu hình tự khởi động cùng hệ điều hành Windows khi bật máy.
* **Tăng tốc phần cứng cấp thấp (WHPX / Hyper-V):** Kích hoạt cơ chế ảo hóa Windows Hypervisor Platform để bộ điều phối mạng chạy trực tiếp trên tập lệnh CPU phần cứng, loại bỏ độ trễ và hỗ trợ hàng trăm luồng proxy đồng thời.
* **Giám sát tải phần cứng (Resource Telemetry):** Theo dõi mức tiêu thụ CPU (%), dung lượng RAM khả dụng, tổng số Group và Proxy đang hoạt động theo thời gian thực.
* **Công cụ cứu hộ & Bảo trì (Maintenance & Rescue Toolkit):** Cung cấp các thao tác 1-Click để dọn dẹp các tiến trình con mồ côi (Clean System) hoặc khôi phục toàn bộ phần mềm về trạng thái xuất xưởng ban đầu (Factory Reset).

---

## 2. Sơ Đồ Kiến Trúc Hệ Thống (Architecture Flowchart)

```mermaid
flowchart TD
    subgraph UI_Settings ["1. Giao Diện Quản Trị (Frontend Settings & Account Hub)"]
        UI_AccountList["Danh sách tài khoản VPN<br/>(Hiển thị Grid 4 card/hàng)"]
        UI_AccountForm["Form thêm tài khoản động<br/>(Dynamic Fields theo từng Provider)"]
        UI_ServerPort["Cấu hình Server Port<br/>(Đổi port web: 8000 ➔ ...)"]
        UI_AutoStart["Toggle Tự khởi động Windows<br/>(Tạo shortcut vào Windows Startup)"]
        UI_WHPX["Khối Tăng tốc WHPX<br/>(Kiểm tra & Bật Hypervisor)"]
        UI_HardwareMonitor["Đồng hồ đo CPU & RAM<br/>(Giám sát tải thời gian thực)"]
        UI_Maintenance["Khu vực Cứu hộ & Dọn dẹp<br/>- Clean System<br/>- Factory Reset"]
    end

    subgraph Backend_Routes ["2. Tầng Điều Hướng Backend (app/api/routes.py)"]
        API_Accounts["/api/accounts<br/>(GET, POST, DELETE, check-all)"]
        API_Settings["/api/settings<br/>(GET, POST đổi port / auto-start)"]
        API_WHPX["/api/system/enable-whpx<br/>(Kích hoạt ảo hóa Windows)"]
        API_Clean["/api/system/clean<br/>(Xóa config rác, diệt tiến trình sing-box)"]
        API_Reset["/api/system/factory-reset<br/>(Xóa sạch db.json, đưa về ban đầu)"]
    end

    subgraph DataStorage ["3. Tầng Lưu Trữ & Cấu Hình Cục Bộ (data/)"]
        DB_JSON["data/db.json<br/>- accounts: [...]<br/>- groups: [...]<br/>- bridges: [...]"]
        SETTINGS_JSON["data/settings.json<br/>- port: 8000<br/>- auto_startup: true/false"]
        CONFIGS_DIR["configs/<br/>(Chứa các file .json sing-box runtime)"]
    end

    subgraph OperatingSystem ["4. Tầng Hệ Điều Hành Windows (OS Kernel & Registry)"]
        WinRegistry["Registry Run Key:<br/>HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"]
        WinHypervisor["Windows Hypervisor Platform (WHPX)<br/>& Hyper-V Subsystem"]
        SingboxProcesses["Các tiến trình con độc lập:<br/>sing-box.exe (wg / ovpn / bridge)"]
    end

    UI_AccountForm -->|"POST /api/accounts"| API_Accounts
    API_Accounts -->|"Lưu tài khoản"| DB_JSON

    UI_ServerPort & UI_AutoStart -->|"POST /api/settings"| API_Settings
    API_Settings -->|"Lưu cấu hình"| SETTINGS_JSON
    API_Settings -->|"Ghi/Xóa Registry Startup"| WinRegistry

    UI_WHPX -->|"POST /api/system/enable-whpx"| API_WHPX
    API_WHPX -->|"Bật tính năng hệ điều hành"| WinHypervisor

    UI_Maintenance -->|"POST /api/system/clean"| API_Clean
    API_Clean -->|"Xóa sạch file json"| CONFIGS_DIR
    API_Clean -->|"Dừng toàn bộ process"| SingboxProcesses

    UI_Maintenance -->|"POST /api/system/factory-reset"| API_Reset
    API_Reset -->|"Xóa sạch toàn bộ dữ liệu"| DB_JSON
```

---

## 3. Khối Quản Lý Tài Khoản VPN (Multi-Provider Account Hub)

### 3.1. Danh Mục Các Nhà Cung Cấp Hỗ Trợ
Hệ thống tích hợp sẵn danh mục máy chủ khổng lồ của các nhà cung cấp VPN uy tín trên toàn cầu:

#### Nhóm Giao thức WireGuard (Tốc độ cao, độ trễ thấp):
1. **Private Internet Access (PIA):** 157 máy chủ WG, hỗ trợ trích xuất Token API tự động.
2. **NordVPN (NordLynx):** 8,552 máy chủ WG.
3. **ProtonVPN:** 1,048 máy chủ WG.
4. **Mullvad:** 542 máy chủ WG (đăng nhập bằng Account Number 16 số).
5. **AirVPN:** 514 máy chủ WG.
6. **OVPN.com:** 384 máy chủ WG.
7. **Windscribe:** 345 máy chủ WG.
8. **Surfshark:** 178 máy chủ WG.
9. **IVPN:** 89 máy chủ WG.
10. **FastestVPN:** 68 máy chủ WG.
11. **VyprVPN:** 73 máy chủ WG.

#### Nhóm Giao thức OpenVPN (Tính tương thích và bảo mật cao):
* Bao gồm 22 nhà cung cấp (IPVanish, CyberGhost, ExpressVPN, PureVPN, PrivadoVPN, TorGuard, VPN Unlimited...) và hỗ trợ nạp cấu hình **Custom OpenVPN** (`.ovpn` file tùy biến).

### 3.2. Form Nhập Liệu Động (Dynamic Form Fields)
Tùy vào việc người dùng chọn nhà cung cấp nào, hàm JavaScript `renderProviderFields(provider)` sẽ tự động thay đổi các ô nhập liệu phù hợp:
* **PIA:** Username (`pXXXXXXX`) + Password.
* **Mullvad:** Chỉ yêu cầu 1 ô `Account Number` (16 chữ số).
* **NordVPN / Surfshark:** Yêu cầu `Service Credentials` (Username/Password tạo từ bảng điều khiển tài khoản của trang chủ, khác với email đăng nhập).
* **WireGuard Private Key:** Cho phép nạp trực tiếp cặp `PrivateKey` + `Address` được tạo thủ công.
* **Custom OpenVPN:** Cung cấp ô upload hoặc dán toàn bộ nội dung file `.ovpn` cấu hình riêng.

### 3.3. Tính Năng "Kiểm Tra Tài Khoản" (`checkAllAccounts`)
Người dùng có thể bấm nút **"Kiểm tra tài khoản"** (`POST /api/accounts/check-all` hoặc từng tài khoản `POST /api/accounts/{id}/check`):
* Hệ thống sẽ gửi request bất đồng bộ tới API xác thực của nhà cung cấp tương ứng.
* Trích xuất ngày hết hạn gói cước, số lượng thiết bị đang kết nối và tình trạng tài khoản (`Live / Expired / Invalid Credentials`).
* Cập nhật badge xanh lá (`Hoạt động`) hoặc đỏ (`Hết hạn / Lỗi`) trên từng thẻ tài khoản.

---

## 4. Khối Cấu Hình Hệ Thống & Cổng (Port Settings)

Tọa lạc tại phần bên trái của trang cài đặt:

### 4.1. Đổi Cổng Web Server (`/api/settings`)
* Mặc định OCProxy Manager phục vụ Dashboard tại `http://localhost:8000/`.
* Nếu cổng 8000 bị xung đột với các phần mềm khác (ví dụ: máy chủ web XAMPP, Docker, hoặc một tool proxy khác), người dùng có thể nhập số cổng mới (ví dụ: `8080`, `9000`) và bấm **"Lưu"**.
* Cấu hình được ghi ngay vào `data/settings.json`:
  ```json
  {
    "port": 9000,
    "auto_startup": true,
    "minimize_to_tray": true
  }
  ```

### 4.2. Khởi Động Cùng Windows (Auto-Startup)
* Khi bật công tắc **"Tự khởi động cùng Windows"**, backend sẽ tự động cập nhật vào Windows Registry:
  - Đường dẫn: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`
  - Khóa: `OCProxyManager`
  - Giá trị: `"C:\...\OCProxyManager\OCProxyManager.exe" --minimized`
* Khi máy tính khởi động lại, OCProxy Manager sẽ tự động chạy ngầm trên Khay hệ thống (System Tray Icon) và tự động khôi phục lại toàn bộ dàn proxy đang chạy mà không cần người dùng thao tác thủ công.

---

## 5. Khối Tăng Tốc Phần Cứng WHPX (Windows Hypervisor Platform)

### 5.1. Khái niệm & Cơ chế hoạt động
* **Vấn đề:** Khi mở đồng thời 50 – 100 proxy VPN/IPv6, việc xử lý mã hóa AES/ChaCha20 và phân luồng mạng hoàn toàn bằng phần mềm có thể gây nghẽn cổ chai CPU và tăng độ trễ (jitter).
* **Giải pháp:** Windows Hypervisor Platform (WHPX) cho phép các lõi mạng cấp thấp truy cập trực tiếp vào tập lệnh tăng tốc phần cứng của vi xử lý (Intel VT-x / AMD-V).
* **Kích hoạt 1-Click (`POST /api/system/enable-whpx`):**
  - Hệ thống gọi lệnh kích hoạt tính năng Windows Feature `HypervisorPlatform`.
  - Giúp tối ưu hóa toàn bộ luồng mạng của lõi Sing-box chạy trên CPU với hiệu suất tối đa.

---

## 6. Khối Giám Sát Tài Nguyên Phần Cứng (Telemetry Monitor)

Giao diện hiển thị 4 thông số sức khỏe hệ thống:
1. **Sử dụng CPU (%):** Đo lường tổng mức tải CPU của hệ thống theo chu kỳ 3 giây.
2. **Bộ nhớ trống khả dụng (RAM):** Báo cáo dung lượng RAM thực tế còn lại của máy (ví dụ: `8.45 GB`).
3. **Số Group đang chạy:** Tổng số nhóm Proxy VPN hoặc IPv6 đang hoạt động.
4. **Số Proxy đang chạy:** Tổng số cổng proxy thực tế đang lắng nghe và sẵn sàng truyền tải dữ liệu.

---

## 7. Khối Bảo Trì & Cứu Hộ Hệ Thống (Maintenance & Rescue)

Cung cấp 2 công cụ vận hành sống còn:

### 7.1. Dọn Dẹp Hệ Thống (Clean System — `POST /api/system/clean`)
Dùng khi máy tính bị tắt đột ngột, mất điện hoặc xảy ra lỗi xung đột cổng:
1. **Dừng toàn bộ tiến trình con:** Quét và hủy toàn bộ các tiến trình `sing-box.exe` đang chạy ngầm trong Task Manager.
2. **Xóa sạch file cấu hình tạm:** Quét thư mục `configs/*.json` và dọn sạch các tệp cấu hình thừa.
3. **Giải phóng RAM & Socket:** Đưa tài nguyên mạng về trạng thái sạch sẽ mà không làm mất thông tin tài khoản hay các group proxy đã lưu.

### 7.2. Khôi Phục Gốc (Factory Reset — `POST /api/system/factory-reset`)
Dùng khi muốn chuyển nhượng máy tính hoặc làm mới toàn bộ phần mềm:
1. Ngắt toàn bộ dịch vụ mạng đang chạy.
2. Đặt lại nội dung file `data/db.json` về trạng thái ban đầu:
   ```json
   {
     "accounts": [],
     "groups": [],
     "bridges": [],
     "dcom_proxies": [],
     "server_usage": {}
   }
   ```
3. Xóa toàn bộ tài khoản, proxy và lịch sử, đưa phần mềm về trạng thái như vừa mới cài đặt.

---

## 8. Tóm Tắt & Kết Luận
Tab **Cài Đặt & Tài Khoản** là bệ đỡ vững chắc cho toàn bộ hệ thống **OCProxy Manager v2.2**. Với khả năng hỗ trợ đa dạng hơn 20 nhà cung cấp VPN quốc tế, tính năng tăng tốc phần cứng WHPX hiện đại và các công cụ cứu hộ 1-Click tin cậy, người dùng có thể làm chủ hoàn toàn hạ tầng proxy của mình với độ ổn định cao nhất.
