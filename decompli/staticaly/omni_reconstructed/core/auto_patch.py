import os
import shutil

def patch_exe():
    src = r"H:\OCProxyManager_v2.0.0_Release\OCProxyManager\OCProxyManager.exe"
    dst = r"H:\OCProxyManager_v2.0.0_Release\OCProxyManager\OCProxyManager_patched.exe"
    
    # Tạo bản sao nếu chưa có
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print(f"✅ Đã tạo bản sao: {dst}")
    else:
        print(f"ℹ️ File đích đã tồn tại, sẽ ghi đè lên.")

    # Mở file nhị phân để đọc/ghi
    with open(dst, "r+b") as f:
        # === Patch hàm is_activated ===
        offset_is_activated = 0x0198C264
        f.seek(offset_is_activated)
        patch_bytes = bytes([0xB8, 0x01, 0x00, 0x00, 0x00, 0xC3])
        f.write(patch_bytes)
        print(f"✅ Đã patch is_activated tại offset 0x{offset_is_activated:X}")

        # === Patch hàm verify_with_server ===
        offset_verify = 0x0198C60C
        f.seek(offset_verify)
        f.write(patch_bytes)  # dùng cùng một mảng byte
        print(f"✅ Đã patch verify_with_server tại offset 0x{offset_verify:X}")

    print("\n🎯 Patch hoàn tất! File mới: OCProxyManager_patched.exe")
    print("🔹 Hãy chạy file đó để kiểm tra (không cần key).")

if __name__ == "__main__":
    patch_exe()