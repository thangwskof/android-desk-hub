# AI Quota & Token Monitor Dashboard

Dashboard web siêu nhẹ (0 thư viện ngoài) hiển thị **mức sử dụng (`% Đã dùng`)** và **hạn mức còn trống (`% Còn trống`)** theo chu kỳ **5 giờ (5H)** và **7 ngày (Weekly)** cho cả **Claude** và **Antigravity**. Thiết kế tối ưu riêng để chạy ngang toàn màn hình (1 màn hình duy nhất, không cuộn) trên điện thoại Android/iPad đặt bàn làm màn hình phụ, đồng thời tương thích đầy đủ trên desktop.

## Tính năng chính
- **Zero Dependencies:** Backend viết bằng Python 3 stdlib thuần (`server.py`), giao diện ~14 KB HTML/CSS/SVG thuần (`index.html`), không CDN, không `backdrop-filter: blur`, ~0% CPU nhờ cache theo `mtime`.
- **Nguồn dữ liệu thực tế trên macOS:**
  - **Claude:** Tự đọc `%` chính thức từ server trong `~/Library/Application Support/Claude/plan-usage-history.json` (Claude Desktop) kết hợp log chi tiết từ `~/.claude/projects/**/*.jsonl` (Claude Code CLI, tự chống đếm trùng streaming).
  - **Antigravity:** Đọc trực tiếp `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl`, tính chu kỳ 5 giờ và 7 ngày theo token quy đổi, chọn nhanh gói (`Free / AI Pro / AI Ultra`) ngay trên màn hình qua nút `⚙ Gói`.
- **Thiết kế chuẩn hóa:** Tuân thủ hệ thống Design Tokens trong [DESIGN.md](./DESIGN.md) (IBM Carbon 2x spacing + Apple HIG concentric geometry + Material Design 3 breakpoints), đóng gói sẵn thành Workspace Skill tại `.agents/skills/frontend-design-system/`.

---

## Cài đặt & Chạy trên MacBook Pro (hoặc bất kỳ máy Mac nào)

### 1. Clone dự án
```bash
git clone https://github.com/thangwskof/ai-token-dashboard.git
cd ai-token-dashboard
```

### 2. Chạy thử ngay (không cần cài thêm package)
```bash
./start.sh
```
- Mở trên máy Mac: `http://127.0.0.1:8787`
- Mở trên điện thoại/iPad cùng Wi-Fi: `http://<IP-MacBook-Pro>:8787` *(xem IP bằng `ipconfig getifaddr en0`)*

### 3. Tự khởi chạy ngầm mỗi khi bật MacBook Pro (`launchd`)
```bash
./install-autostart.sh
```
Script sẽ tạo và kích hoạt LaunchAgent tại `~/Library/LaunchAgents/com.local.ai-token-dashboard.plist`, tự chạy nền ở cổng `8787` mỗi khi đăng nhập macOS và tự khởi động lại nếu gặp lỗi.

- Xem log chạy nền:
  ```bash
  tail -f ~/Library/Logs/ai-token-dashboard.log
  ```
- Gỡ tự khởi chạy:
  ```bash
  ./uninstall-autostart.sh
  ```

> **Lưu ý quyền macOS:** Nếu lần đầu chạy `launchd` hoặc Terminal mà macOS hỏi quyền đọc thư mục `~/Library/Application Support/Claude`, hãy chọn **Allow** (hoặc cấp quyền đọc cho Terminal/python3 nếu cần).

### 4. Tự động đánh thức màn hình điện thoại khi gõ phím / di chuột trên Mac
`server.py` tích hợp sẵn bộ theo dõi `IOHIDSystem` (`HIDIdleTime`, không cần cấp quyền Accessibility):
- Khi bạn **gõ phím hoặc di chuột trên Mac**, màn hình điện thoại tự động sáng lên ngay lập tức và giữ sáng suốt lúc bạn đang làm việc.
- Khi bạn ngừng thao tác quá ~25 giây, điện thoại tự tắt màn hình theo thời gian chờ mặc định để tiết kiệm pin.
- **Hoạt động qua cáp USB** ngay lập tức (chỉ cần cắm cáp với USB Debugging).
- **Hoạt động không dây qua Wi-Fi** (không cần cắm cáp): cắm cáp 1 lần rồi chạy:
  ```bash
  ./enable-wireless-wake.sh
  ```
  Sau đó rút dây cáp — mỗi lần bạn gõ phím/di chuột trên Mac, màn hình điện thoại vẫn tự sáng qua Wi-Fi! *(Lưu ý: cần Wi-Fi nhà hoặc Wi-Fi không bật Client Isolation; tắt tính năng này bằng `AUTO_WAKE=0`).*

---

## Dùng với điện thoại Android làm màn hình phụ

### Cách 1: Qua Wi-Fi cùng mạng (đơn giản nhất — không cần `adb`)
Mở trình duyệt trên điện thoại và truy cập:
```text
http://<IP-MacBook-Pro>:8787
```

### Cách 2: Qua cáp USB (`adb reverse` — ổn định nhất, không phụ thuộc Wi-Fi)
1. Cài `adb` trên MacBook Pro (chỉ làm 1 lần):
   ```bash
   brew install --cask android-platform-tools
   ```
2. Bật **USB Debugging** trên điện thoại, cắm cáp và chạy:
   ```bash
   adb reverse tcp:8787 tcp:8787
   ```
   *(Hoặc chạy `./start.sh --open` để tự mở tunnel USB + bật màn hình + mở dashboard)*
3. Mở trên điện thoại:
   ```text
   http://127.0.0.1:8787
   ```

### Mẹo hiển thị ngang toàn màn hình đẹp nhất trên Android
- Dùng **Lightning Browser** (hoặc trình duyệt nhẹ) bật *Hide status bar while browsing*, *Full-screen mode*, *Black theme (AMOLED)*.
- Khóa màn hình xoay ngang và giữ sáng khi cắm USB (tuỳ chọn qua ADB):
  ```bash
  adb shell settings put system accelerometer_rotation 0
  adb shell settings put system user_rotation 1
  adb shell svc power stayon usb
  ```
- Khi muốn trả điện thoại về chế độ bình thường:
  ```bash
  adb shell settings put system accelerometer_rotation 1
  adb shell svc power stayon false
  ```

---

## Cấu trúc thư mục
```text
ai-token-dashboard/
├── server.py                  # Backend HTTP + đọc log Claude Desktop / CLI / Antigravity
├── index.html                 # Giao diện 1 màn hình ngang toàn bộ Design Tokens + SVG gauges
├── start.sh                   # Script chạy nhanh + tự tạo adb reverse nếu cắm Android
├── install-autostart.sh       # Cài đặt LaunchAgent tự chạy ngầm trên macOS
├── uninstall-autostart.sh     # Gỡ bỏ LaunchAgent
├── DESIGN.md                  # Bộ quy chuẩn thiết kế & Design Tokens thống nhất
├── AGENTS.md                  # Quy tắc bắt buộc tuân thủ DESIGN.md & Visual QA
└── .agents/skills/frontend-design-system/
    ├── SKILL.md               # Skill thiết kế frontend tái sử dụng
    └── scripts/visual_check.sh # Audit token + chụp ảnh kiểm chứng thực tế qua ADB
```
