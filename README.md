# ⚡ Windows Auto Clicker & Combo Macro

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.9+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python Version" />
  <img src="https://img.shields.io/badge/Platform-Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Platform" />
  <img src="https://img.shields.io/badge/Status-Active-success?style=for-the-badge" alt="Status" />
  <img src="https://img.shields.io/badge/License-MIT-green?style=for-the-badge" alt="License" />
</p>

Công cụ tự động hóa thao tác chuột và bàn phím (Macro / Combo Auto Click) nhẹ và mạnh mẽ trên Windows, có giao diện đồ họa (GUI) trực quan và bộ ghi macro thao tác thực tế theo thời gian thực.

---

## 🚀 Tính năng nổi bật

- 🖥️ **Giao diện trực quan**: Hỗ trợ tiếng Việt đầy đủ, dễ dàng tinh chỉnh từng bước trong combo.
- 🎯 **Chế độ nhận diện cửa sổ thông minh**: Tùy chọn chỉ kích hoạt khi đang ở đúng cửa sổ ứng dụng/game chỉ định (tránh click nhầm ra ngoài).
- 🔴 **Bộ ghi Combo thời gian thực (Live Recorder)**:
  - Bắt đầu ghi $	o$ thao tác trực tiếp trên game/ứng dụng.
  - Tự động tính toán độ trễ (delay, hold, gap) giữa các phím và nạp vào danh sách các bước.
- ⏱️ **Điều chỉnh độ trễ linh hoạt**:
  - Tăng/giảm thời gian giữ phím (`Hold`) và khoảng nghỉ (`Gap`) cho từng bước.
  - Phím tắt tăng/giảm nhanh $\pm 10\%$ độ trễ cho toàn bộ chuỗi combo.
- 📂 **Quản lý cấu hình đa dạng**: Lưu, tải, tạo mới và chuyển đổi linh hoạt giữa các bộ combo khác nhau (`config.json`).

---

## ⌨️ Phím tắt mặc định (Hotkeys)

| Phím tắt | Chức năng |
| :--- | :--- |
| **`F6`** | Bật / Tắt chạy Combo |
| **`F7`** | Bật / Tắt Auto Click |
| **`F8`** | Dừng khẩn cấp (Emergency Stop) |
| **`F9`** | Giảm độ trễ toàn bộ chuỗi combo |
| **`F11`** | Tăng độ trễ toàn bộ chuỗi combo |
| **`F10`** | Thoát ứng dụng |
| **`Mũi tên phải (→)`** | Bật / Dừng ghi thao tác combo nhanh |

---

## 🛠️ Hướng dẫn cài đặt & Chạy

### Cách 1: Chạy nhanh bằng script (Khuyên dùng)
1. Tải source code hoặc clone repository về máy:
   ```bash
   git clone https://github.com/WahuVN/windows-auto-clicker.git
   cd windows-auto-clicker
   ```
2. Nhấp đúp chuột vào file `run_auto_combo.bat` (khuyến khích chạy dưới quyền **Run as Administrator** để phím nóng hoạt động ổn định nhất).

### Cách 2: Cài đặt thủ công qua Python
```bash
# Tạo môi trường ảo
python -m venv .venv
.\.venv\Scripts\activate

# Cài đặt thư viện phụ thuộc
pip install -r requirements.txt

# Khởi chạy giao diện GUI
python auto_combo.py
```

---

## 💡 Mẹo sử dụng hiệu quả

1. **Ghi combo mượt mà**:
   - Tắt combo đang chạy trước khi bắt đầu ghi.
   - Bấm **Bắt đầu ghi** $	o$ `Alt + Tab` sang game và đánh combo thử nghiệm 1 vòng.
   - Quay lại tool bấm **Dừng ghi và nạp** để lưu các bước.
2. **Khắc phục khi phím nóng không nhận trong game**:
   - Chạy cả Tool và Game dưới quyền **Administrator**.
   - Kiểm tra dòng trạng thái `Cửa sổ đang dùng` trong app để đảm bảo focus đúng cửa sổ.

---

## 📜 Giấy phép (License)
Dự án được phân phối dưới giấy phép [MIT License](LICENSE).