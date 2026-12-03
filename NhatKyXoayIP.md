# Kiến Trúc & Cơ Chế Hoạt Động Của Tab "Nhật Ký Xoay IP & Lỗi Hệ Thống"
**OCProxy Manager v2.2 — Real-time Event Streaming & Diagnostic Terminal**

---

## 1. Giới Thiệu & Mục Đích Kiến Trúc

### 1.1. Tầm quan trọng của Nhật ký trong hệ thống Proxy quy mô lớn
Khi vận hành cùng lúc hàng chục đến hàng trăm proxy (qua WireGuard, OpenVPN, IPv6 LAN hoặc SOCKS Bridge):
* **Xoay IP liên tục (High-Frequency Rotation):** Mỗi cổng proxy có chu kỳ xoay IP riêng (xoay thủ công, xoay qua API URL, hoặc xoay định kỳ 5p/10p/30p). Người vận hành cần biết chính xác proxy cổng nào vừa xoay, sang IP mới nào, tại quốc gia nào và vào thời điểm nào.
* **Chẩn đoán sự cố (Root Cause Diagnostics):** Khi một proxy bị đứt kết nối (Handshake failure, DNS leak, TLS timeout, Adapter crash, Hết hạn tài khoản VPN), hệ thống cần một "hộp đen" ghi lại toàn bộ nhật ký chi tiết thay vì để lỗi âm thầm xảy ra.
* **Phát hiện cảnh báo bản quyền & tiến trình:** Cảnh báo khi bản quyền sắp hết hạn, ứng dụng bị chạy trùng lặp (Multi-instance lock), hoặc lỗi quyền Administrator khi can thiệp Card mạng.

### 1.2. Giải pháp của OCProxyManager
Tab **"Nhật ký xoay IP"** được xây dựng như một **Terminal điều khiển trực quan (Interactive Diagnostic Console)**:
1. **Lưu trữ chuẩn công nghiệp:** Ghi nhận toàn bộ sự kiện vào file `data/app.log` với bộ lọc log cấp độ nghiêm ngặt (`INFO`, `WARNING`, `ERROR`, `DEBUG`).
2. **REST API Streaming:** Cung cấp endpoint truy xuất log động `GET /api/system/logs?lines=150` và dọn dẹp `DELETE /api/system/logs`.
3. **Bộ phân tích cú pháp thời gian thực (Smart GUI Log Formatter):** Tự động bóc tách định dạng thô của Python logging, trích xuất thời gian, loại bỏ các chuỗi rác `__main__ - INFO`, và gắn nhãn màu trực quan (Color-coded Badges).
4. **Trải nghiệm tương tác tiện lợi:** Hỗ trợ nút **"Làm mới Log" (Refresh)**, **"Xóa nhật ký" (Clean Log)** và tự động cuộn màn hình (`Auto-scroll to bottom`).

---

## 2. Sơ Đồ Kiến Trúc Hệ Thống (Architecture Flowchart)

```mermaid
flowchart TD
    subgraph EventSources ["1. Các Nguồn Phát Sinh Sự Kiện (Event Sources)"]
        RotateTrigger["Bộ Xoay IP:<br/>- Xoay thủ công (Button Click)<br/>- Xoay tự động (Countdown Timer)<br/>- Xoay qua API (/api/rotate?port=...)"]
        VPNCore["Lõi VPN Client:<br/>- WireGuard handshake<br/>- OpenVPN process logs<br/>- PIA / NordVPN API token refresh"]
        IPv6Core["Lõi IPv6 LAN:<br/>- Netsh interface add address<br/>- NDP Neighbor Discovery"]
        BridgeCore["Lõi SOCKS to HTTP:<br/>- Khởi tạo tiến trình bridge-{port}<br/>- Lỗi kết nối upstream"]
        Licensing["Lõi Bản Quyền:<br/>- Kích hoạt key, kiểm tra hạn dùng"]
    end

    subgraph LoggingSubsystem ["2. Hệ Thống Ghi Log Tập Trung (Backend Logger)"]
        PyLogger["Python Logging Module<br/>(RotatingFileHandler / StreamHandler)"]
        LogFile["File Lưu Trữ Vật Lý:<br/>data/app.log<br/>(Định dạng chuẩn: YYYY-MM-DD HH:MM:SS)"]
    end

    subgraph APILayer ["3. Tầng Giao Tiếp API (app/api/routes.py)"]
        GetLogs["GET /api/system/logs?lines=150<br/>(Đọc N dòng cuối, bọc JSON)"]
        DeleteLogs["DELETE /api/system/logs<br/>(Truncate làm rỗng file log)"]
    end

    subgraph TerminalGUI ["4. Giao Diện Terminal Trực Quan (Frontend Vue/JS)"]
        FetchTimer["fetchSystemBackendLogs()<br/>(Gọi API nạp log)"]
        Parser["formatGuiLogLine(rawLine)<br/>(Regex bóc tách & lọc rác)"]
        ColorEngine["Engine Phân Loại Màu Sắc:<br/>- ERROR: Đỏ Ruby & Badge<br/>- WARN: Vàng Amber<br/>- SUCCESS: Xanh Emerald<br/>- ROTATE/START: Xanh Cyan<br/>- INFO: Xanh Lam"]
        LogTerminal["#logTerminal<br/>(Màn hình Console đen chuyên nghiệp)"]
    end

    EventSources -->|"log.info() / log.error()"| PyLogger
    PyLogger -->|"Ghi đĩa liên tục"| LogFile

    LogFile -->|"Đọc nội dung"| GetLogs
    DeleteLogs -->|"Xóa sạch log"| LogFile

    GetLogs -->|"JSON { logs: [...] }"| FetchTimer
    FetchTimer --> Parser
    Parser --> ColorEngine
    ColorEngine -->|"Render từng dòng DOM"| LogTerminal
```

---

## 3. Quy Cách Lưu Trữ & Định Dạng Dữ Liệu

### 3.1. Cấu Trúc Bản Ghi Log Thô (Raw Log Format)
Mỗi dòng trong `data/app.log` tuân thủ tiêu chuẩn:
```text
YYYY-MM-DD HH:MM:SS,mmm - [Module] - [LEVEL] - [Message]
```

**Ví dụ thực tế:**
```text
2026-09-26 08:24:10,210 - app.api.routes - INFO - [ROTATE] Cổng 10000 đã xoay thành công sang IP 156.146.54.12 (US:United States)
2026-09-26 08:24:15,340 - core.singbox - INFO - 🚀 Khởi chạy thành công tiến trình proxy singbox-wg-10001 trên cổng 10001
2026-09-26 08:24:22,890 - core.licensing - WARNING - ⚠️ Bản quyền thiết bị sẽ hết hạn trong 3 ngày nữa.
2026-09-26 08:24:30,105 - core.openvpn_mgr - ERROR - ❌ Không thể bắt tay OpenVPN tới server US-NewYork (TLS handshake timeout)
```

---

## 4. Tầng Giao Tiếp Backend API

Tọa lạc tại file [app/api/routes.py](file:///H:/OCProxyManager_v2.0.0_Release/OCProxyManager/app/api/routes.py):

### 4.1. Lấy Danh Sách Log Mới Nhất
```python
@router.get("/system/logs")
@router.get("/api/system/logs")
async def get_system_logs(lines: int = 150):
    log_file = DATA_DIR / "app.log"
    if not log_file.exists():
        return {"logs": []}
    try:
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            all_lines = f.readlines()
            # Chỉ lấy số dòng theo yêu cầu (mặc định 150 dòng cuối)
            return {"logs": [line.rstrip() for line in all_lines[-lines:]] if len(all_lines) > lines else [line.rstrip() for line in all_lines]}
    except Exception as e:
        return {"logs": [f"[ERROR] Failed to read logs: {e}"]}
```
* **Tham số `lines`:** Giới hạn số dòng đọc từ cuối file (Tail buffer), giúp tránh việc truyền tải file log quá lớn gây tốn băng thông và đơ trình duyệt.
* **Cơ chế xử lý lỗi `errors="replace"`:** Ngăn chặn tuyệt đối các lỗi giải mã ký tự đặc biệt (UnicodeDecodeError).

### 4.2. Xóa Sạch Nhật Ký Hệ Thống
```python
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
```

---

## 5. Thuật Toán Xử Lý & Hiển Thị Trên Frontend (UI/UX Engine)

Tọa lạc trong file [static/index.html](file:///H:/OCProxyManager_v2.0.0_Release/OCProxyManager/static/index.html):

### 5.1. Bóc Tách & Làm Sạch Log (`formatGuiLogLine`)
Thay vì in thẳng chuỗi log thô khô khan, frontend sử dụng thuật toán Regex để làm đẹp giao diện:

```javascript
function formatGuiLogLine(rawLine) {
    if (!rawLine) return '';
    const line = String(rawLine).trim();

    let colorClass = 'text-gray-300';
    let levelBadge = '';

    // 1. Nhận diện cấp độ lỗi và gắn màu tương ứng
    if (line.includes(' - ERROR - ') || line.includes('❌') || line.includes('Lỗi') || line.includes('Traceback')) {
        colorClass = 'text-red-400 bg-red-500/10 px-1 py-0.5 rounded border border-red-500/20';
        levelBadge = '<span class="px-1.5 py-0.2 bg-red-600/30 text-red-300 rounded text-[10px] font-bold mr-1.5">ERROR</span>';
    } else if (line.includes(' - WARNING - ') || line.includes('⚠️') || line.includes('CẢNH BÁO')) {
        colorClass = 'text-yellow-400';
        levelBadge = '<span class="px-1.5 py-0.2 bg-yellow-600/30 text-yellow-300 rounded text-[10px] font-bold mr-1.5">WARN</span>';
    } else if (line.includes('✅') || line.includes('thành công') || line.includes('success')) {
        colorClass = 'text-emerald-400';
    } else if (line.includes('🚀') || line.includes('⚡') || line.includes('Start proxy') || line.includes('rotated')) {
        colorClass = 'text-cyan-300';
    } else if (line.includes(' - INFO - ')) {
        colorClass = 'text-blue-300';
    }

    // 2. Regex bóc tách thời gian và loại bỏ tên module kỹ thuật (__main__, core.openvpn_mgr...)
    const match = line.match(/^(\d{4}-\d{2}-\d{2}\s+)?(\d{2}:\d{2}:\d{2})(?:,\d+)?\s+-\s+[\w\.]+\s+-\s+(INFO|WARNING|ERROR|DEBUG)\s+-\s+(.*)$/s);
    if (match) {
        const timePart = match[2];
        const cleanMsg = match[4];
        return `<div class="${colorClass} font-mono text-xs leading-relaxed"><span class="text-gray-500 mr-2">[${timePart}]</span>${levelBadge}${cleanMsg}</div>`;
    }

    // 3. Fallback xử lý chuỗi tự do
    let cleaned = line
        .replace(/\s+-\s+[\w\.]+\s+-\s+INFO\s+-\s+/g, ' ')
        .replace(/\s+-\s+[\w\.]+\s+-\s+WARNING\s+-\s+/g, ' [WARN] ')
        .replace(/\s+-\s+[\w\.]+\s+-\s+ERROR\s+-\s+/g, ' [ERROR] ');

    return `<div class="${colorClass} font-mono text-xs leading-relaxed">${cleaned}</div>`;
}
```

### 5.2. Đồng Bộ Tự Động & Cuộn Màn Hình
Khi người dùng chuyển sang tab **"Nhật ký xoay IP"** hoặc bấm nút **"Làm mới Log"**:
1. Frontend thực hiện `fetch('/api/system/logs?lines=150')`.
2. Toàn bộ mảng log được chuyển đổi qua `formatGuiLogLine` và đưa vào container `#logTerminal`.
3. Lệnh `term.scrollTop = term.scrollHeight` lập tức kéo thanh cuộn xuống dòng mới nhất, giúp người dùng theo dõi tiến trình xoay IP trong thời gian thực mà không cần cuộn chuột bằng tay.

---

## 6. Bảng Phân Loại Cảnh Báo & Hướng Xử Lý

| Cấp độ | Biểu tượng & Màu | Ý nghĩa trong hệ thống | Hành động khuyến nghị |
| :--- | :--- | :--- | :--- |
| **ROTATE / SUCCESS** | 🔄 🟢 Xanh lục / Cyan | Proxy vừa xoay đổi Real IP thành công sang node mới | Tiếp tục vận hành công cụ MMO bình thường. |
| **START** | 🚀 ⚡ Xanh Cyan | Đã khởi tạo thành công tiến trình proxy trên cổng mới | Proxy sẵn sàng tiếp nhận kết nối HTTP/SOCKS. |
| **WARN** | ⚠️ 🟡 Vàng Amber | Cảnh báo bản quyền, hết server dự phòng, hoặc ping cao | Kiểm tra hạn sử dụng tài khoản hoặc chọn lại quốc gia. |
| **ERROR** | ❌ 🔴 Đỏ Ruby | Không thể kết nối VPN, xung đột cổng, lỗi Card mạng | Bấm nút "Dọn dẹp hệ thống" hoặc kiểm tra lại tài khoản VPN. |

---

## 7. Tóm Tắt & Kết Luận
Tab **Nhật ký xoay IP & Lỗi Hệ Thống** là cửa sổ điều khiển trung tâm giúp người dùng nắm bắt 100% tình trạng "sức khỏe" của toàn bộ dàn proxy. Mọi thao tác xoay IP, khởi động lại luồng và bắt tay mạng đều được lưu vết minh bạch, hỗ trợ tối đa cho việc kiểm soát chất lượng và bảo trì hệ thống.
