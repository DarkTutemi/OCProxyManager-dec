import os
import shutil
import struct

def find_offsets_by_strings(exe_data, strings):
    """Tìm offset của các chuỗi trong binary và trả về danh sách."""
    results = {}
    for s in strings:
        b = s.encode('utf-8')
        pos = exe_data.find(b)
        if pos != -1:
            results[s] = pos
    return results

def patch_exe_enhanced():
    src = r"H:\OCProxyManager_v2.0.0_Release\OCProxyManager\OCProxyManager.exe"
    dst = r"H:\OCProxyManager_v2.0.0_Release\OCProxyManager\OCProxyManager_patched_v2.exe"

    if os.path.exists(dst):
        os.remove(dst)
    shutil.copy2(src, dst)
    print(f"✅ Đã tạo bản sao: {dst}")

    with open(dst, "r+b") as f:
        data = f.read()
        
        # 1. Patch các hàm cốt lõi (đã biết offset)
        patch_bytes = bytes([0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3])
        
        offsets = [
            (0x0198C264, "is_activated"),
            (0x0198C60C, "verify_with_server"),
            # Dự phòng thêm một offset khác nếu có
        ]
        for off, name in offsets:
            f.seek(off)
            f.write(patch_bytes)
            print(f"✅ Patch {name} tại 0x{off:X}")

        # 2. Tìm và patch các tham chiếu đến chuỗi popup
        # Các chuỗi tiếng Việt trong popup (có thể được lưu dạng UTF-8)
        popup_strings = [
            "Kích hoạt bản quyền",
            "Vui lòng kích hoạt bản quyền ứng dụng",
            "Mã thiết bị (HWID)",
            "Nhập License Key",
            "Xác nhận kích hoạt"
        ]
        
        # Tìm vị trí của các chuỗi này trong exe
        found = find_offsets_by_strings(data, popup_strings)
        print(f"\n🔍 Tìm thấy {len(found)} chuỗi popup trong binary:")
        for s, off in found.items():
            print(f"   '{s}' tại offset 0x{off:X}")
            # Ghi đè 1 byte đầu của chuỗi thành 0x00 để vô hiệu hóa (hoặc thay đổi thành chuỗi rỗng)
            # Nhưng tốt hơn là tìm tham chiếu đến chuỗi và patch logic gọi popup.
            # Ở đây, ta sẽ ghi đè 2 byte đầu tiên để phá hủy chuỗi (không hiển thị được)
            f.seek(off)
            f.write(b'\x00\x00')

    print("\n🎯 Patch nâng cao hoàn tất! File mới: OCProxyManager_patched_v2.exe")
    print("🔹 Chạy file này và kiểm tra xem popup có biến mất không.")

if __name__ == "__main__":
    patch_exe_enhanced()