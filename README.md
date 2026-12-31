# Android Desk Hub

Biến một chiếc **điện thoại Android cũ** không còn dùng nữa thành **màn hình thông tin để bàn (Desk Info Hub)** siêu nhẹ, chạy mượt cả trên máy RAM 2 GB / Android 9+ (WebView Chromium 71+).

Hỗ trợ đa nền tảng **macOS · Ubuntu/Linux · Windows** — **0 thư viện ngoài · 0 API key · 0 quảng cáo · Chạy nền ~0% CPU.**

---

## 3 Màn hình tích hợp (chạm nút hoặc vuốt ngang)

1. **AI Quota Monitor:**
   - Theo dõi **`% Còn trống` / `% Đã dùng`** theo chu kỳ **5 giờ (5H)** và **7 ngày (Weekly)** cho **Claude** và **Antigravity**.
   - Claude tự đọc `%` chính thức từ `plan-usage-history.json` của Claude Desktop (macOS: `~/Library/Application Support/Claude/`, Linux: `~/.config/Claude/`, Windows: `%APPDATA%\Claude\`) kết hợp log local `~/.claude/projects/**/*.jsonl`.
   - Antigravity đọc trực tiếp `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl`, chọn nhanh gói `Free / AI Pro / AI Ultra`.
2. **Đồng hồ StandBy + Âm lịch + Thời tiết + AQI:**
   - **Đồng hồ số lớn** chạy từng giây ngay trên điện thoại + **Âm lịch Việt Nam (UTC+7)** chính xác offline (tự hiển thị nhãn `Mùng 1`, `Rằm`, `Mùng 1 Tết` và Can Chi).
   - **Thời tiết & Chất lượng không khí (US AQI, PM2.5, PM10)** miễn phí từ Open-Meteo (không cần API key), kèm gợi ý mưa/UV 12 giờ tới và 4 mốc dự báo giờ.
   - **Hoạt động độc lập khi tắt máy tính:** Khi mất kết nối máy tính quá ~9 giây, điện thoại tự chuyển sang màn **Đồng hồ + Thời tiết + AQI** và tự gọi Open-Meteo trực tiếp mỗi 15 phút.
3. **Deck (Pomodoro + Host Stream Deck mini):**
   - **Pomodoro Timer** (`25p / 5p / 15p`) dùng vòng đo SVG đồng nhất, chuông WebAudio nhẹ khi hết giờ (không tự bị chuyển màn khi đang đếm giờ).
   - **Host Deck (6 nút cảm ứng):** `Tắt tiếng`, `Giảm âm`, `Tăng âm`, mở nhanh `Antigravity`, mở nhanh `Claude`, và `Tắt màn` (allowlist an toàn, không cần quyền Accessibility trên macOS).

### Tính năng bảo vệ pin & tối ưu để bàn
- **Theo dõi pin trực tiếp trên thanh đáy** (cả 3 màn hình): tự cảnh báo đỏ **`CẮM SẠC`** khi `≤ 25%`, cảnh báo vàng **`RÚT SẠC`** khi đang sạc `≥ 80%`.
- **Thông báo đẩy lên máy tính:** Điện thoại Android tự gửi mức pin về `/api/phone-battery` để máy tính bắn thông báo nhắc cắm sạc (`≤ 20%`) hoặc rút sạc (`≥ 80%`), chống lặp trong 30 phút (`osascript` trên macOS, `notify-send` trên Linux, balloon tip trên Windows).
- **Tự tối dịu mắt ban đêm (`23:00 – 07:00`):** Khi không thao tác trên máy tính, tự tắt/giảm màn hình (và có lớp `#nightVeil` cục bộ trên điện thoại hoạt động cả khi tắt máy tính — chạm để xem giờ 15 giây).
- **Chừa sẵn góc an toàn cho WallPanel:** Toàn bộ nút điều khiển nằm bên trái thanh đáy, chừa trống `48px` bên phải để không bị nút menu nổi của WallPanel che mất.

---

## Tương thích hệ điều hành

| Tính năng | macOS | Ubuntu / Linux | Windows |
| :--- | :---: | :---: | :---: |
| Server & Giao diện Android (Wi-Fi) | ✅ | ✅ | ✅ |
| Đồng hồ StandBy + Âm lịch + Thời tiết + AQI + Pomodoro | ✅ | ✅ | ✅ |
| AI Quota (Claude Code + Antigravity) | ✅ | ✅ | ✅ |
| AI Quota (Claude Desktop `plan-usage-history.json`) | ✅ | ✅ (`~/.config/Claude`) | ✅ (`%APPDATA%\Claude`) |
| Tự chuyển AI ↔ Đồng hồ theo thời gian rảnh (`idle`) | ✅ (`ioreg`) | ✅ (`xprintidle` / GNOME / KDE) | ✅ (`GetLastInputInfo`) |
| Host Deck (Âm lượng, mở app, tắt màn) | ✅ (`osascript` / `pmset`) | ✅ (`pactl` / `amixer` / `xset` / `busctl`) | ✅ (Win32 API) |
| Thông báo pin lên máy tính | ✅ (`osascript`) | ✅ (`notify-send`) | ✅ (PowerShell) |
| Tìm lại IP WallPanel theo MAC (ARP) | ✅ (`arp -an`) | ✅ (`ip neigh` / `arp -an`) | ✅ (`arp -a`) |
| Script tự khởi động cùng hệ thống | ✅ (`launchd`) | ✅ (`systemd --user`) | Thủ công (`shell:startup`) |

---

## Cài đặt nhanh

### 1. Clone dự án
```bash
git clone https://github.com/thangwskof/android-desk-hub.git
cd android-desk-hub
```

### 2. Chạy server theo hệ điều hành

#### macOS
```bash
./start.sh                 # chạy trực tiếp
./install-autostart.sh     # hoặc tự chạy ngầm qua launchd
```
- Xem log: `tail -f ~/Library/Logs/android-desk-hub.log`
- Gỡ autostart: `./uninstall-autostart.sh`
- Xem IP LAN: `ipconfig getifaddr en0`

#### Ubuntu / Linux
```bash
python3 server.py                 # chạy trực tiếp
./install-autostart-linux.sh      # hoặc tự chạy ngầm qua systemd --user
```
- Xem log: `journalctl --user -u android-desk-hub -f`
- Gỡ autostart: `./uninstall-autostart-linux.sh`
- Xem IP LAN: `hostname -I`

#### Windows
- Nhấp đúp [start.bat](./start.bat) hoặc chạy `python server.py` (cần Python 3.9+).
- Để tự chạy khi đăng nhập Windows: nhấn `Win + R` → nhập `shell:startup` → tạo shortcut trỏ tới `start.bat`.
- Xem IP LAN: `ipconfig` (dòng `IPv4 Address`).

Mở trên máy tính: `http://127.0.0.1:8787` · Mở trên điện thoại cùng Wi-Fi: `http://<IP-máy-tính>:8787`

### 3. Cấu hình trên điện thoại Android cũ (khuyên dùng WallPanel)
1. Cài **WallPanel** (open-source Kiosk browser cho Android 5+): https://github.com/TheTimeWalker/wallpanel-android/releases
2. Mở **WallPanel Settings**:
   - **Dashboard URL:** `http://<IP-máy-tính>:8787`
   - **Open On Device Boot:** `ON` *(tự mở lại Dashboard khi khởi động máy)*
   - **Prevent Screen Sleep:** `ON` *(giữ sáng khi dùng làm đồng hồ độc lập lúc tắt máy tính)*
   - **HTTP REST API:** `ON` (cổng mặc định `2971`) + **Screen Brightness:** `ON` *(để server tự chỉnh sáng/tối và tự cập nhật URL khi đổi IP DHCP)*
3. Lần đầu mở Dashboard trên Android, server sẽ **tự động ghi nhận IP WallPanel** vào `config.json` (bạn cũng có thể điền thêm `wallpanel_mac` để tự tìm lại IP qua ARP nếu router đổi IP điện thoại).

*(Nếu không dùng WallPanel, bạn vẫn mở được bình thường bằng Lightning Browser / Chrome / Safari.)*

### 4. Mẹo tối ưu Android cũ cho máy để bàn
- Tắt/gỡ các app không cần thiết (CH Play, camera, gallery, ghi âm, máy tính...) để giải phóng RAM cho máy 2–3 GB.
- Đặt **Private DNS** là `dns.adguard-dns.com` (Android 9+) để chặn quảng cáo toàn máy miễn phí.
- Tắt hiệu ứng chuyển động (`Window / Transition / Animator scale = 0` hoặc `0.5`).
- Nếu máy dùng màn **IPS LCD** thì bật đứng yên lâu ngày không lo cháy màn (burn-in); chỉ cần tránh cắm sạc 100% liên tục nhiều tháng (nên kết hợp ổ cắm thông minh hẹn giờ sạc/ngắt).

---

## Cấu hình (`config.json`)

File `config.json` được tự tạo và nằm trong `.gitignore` (xem mẫu tại [config.example.json](./config.example.json)).

| Trường | Mặc định | Ý nghĩa |
| :--- | :--- | :--- |
| `weather_city` | `""` | Để trống = tự xác định vị trí theo IP; nhập tên thành phố (vd: `Ho Chi Minh City`, `Hanoi`) để ghim chính xác *(khuyên dùng nếu nhà mạng định tuyến IP sang tỉnh khác)* |
| `wallpanel_mode` | `"standby"` | `"standby"` (tự chuyển AI ↔ Đồng hồ), `"always_ai"`, `"always_clock"`, `"sleep"` |
| `wallpanel_bright_awake` | `220` | Độ sáng lúc làm việc (`20–255`) |
| `wallpanel_bright_standby` | `170` | Độ sáng dịu mắt lúc hiện Đồng hồ (`20–255`) |
| `wallpanel_idle_sleep_sec` | `90` | Số giây ngừng thao tác trên máy tính trước khi chuyển sang Đồng hồ |
| `wallpanel_night_sleep` | `true` | Tự tắt/tối màn hình ban đêm khi máy tính nghỉ |
| `wallpanel_night_start` / `end` | `"23:00"` / `"07:00"` | Khung giờ ban đêm (`HH:MM`) |

---

## API nội bộ

| Endpoint | Method | Mô tả |
| :--- | :---: | :--- |
| `/api/health` | `GET` | Kiểm tra server đang chạy (`{"ok":true}`) |
| `/api/metrics` | `GET` | Toàn bộ số liệu AI Quota, Thời tiết, AQI, Pin điện thoại, trạng thái WallPanel |
| `/api/weather` | `GET` | Thời tiết & Chất lượng không khí (`?force=1` để làm mới ngay) |
| `/api/config` | `POST` | Cập nhật gói AI, chế độ màn hình, thành phố thời tiết, WallPanel |
| `/api/phone-battery` | `POST` | Nhận mức pin từ trình duyệt Android & bắn thông báo lên máy tính |
| `/api/host-action` *(alias `/api/mac-action`)* | `POST` | Thực thi 6 lệnh an toàn đã whitelist (`mute`, `vol_down`, `vol_up`, `open_antigravity`, `open_claude`, `sleep_display`) |

---

## Bảo mật & Quyền riêng tư
- **Không lưu thông tin cá nhân trong repo:** `config.json` (chứa IP/MAC/thành phố cá nhân) đã được đưa vào `.gitignore`.
- **Không gửi dữ liệu AI hay nội dung hội thoại ra ngoài:** toàn bộ log Claude & Antigravity chỉ được đọc cục bộ trên máy tính của bạn. Chỉ có tọa độ/tên thành phố gọi tới Open-Meteo (`api.open-meteo.com`, `air-quality-api.open-meteo.com`) để lấy thời tiết & AQI.
- **Lệnh Host Deck giới hạn cứng (allowlist):** chỉ chấp nhận đúng 6 hành động an toàn kể trên; không chạy shell tùy ý.
- Giao diện tuân thủ nghiêm ngặt [DESIGN.md](./DESIGN.md) và được kiểm tra tự động qua [visual_check.sh](./.agents/skills/frontend-design-system/scripts/visual_check.sh).

## Giấy phép
Phát hành theo giấy phép [MIT License](./LICENSE).
