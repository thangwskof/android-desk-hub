# Android Desk Hub

Biến chiếc **điện thoại Android cũ** bỏ không thành **màn hình thông tin để bàn** siêu nhẹ — chạy mượt ngay cả trên máy RAM 2 GB (Android 9+).

- **Miễn phí hoàn toàn · Không quảng cáo · Không cần API key**
- **Không dùng AI vẫn dùng ngon** (làm đồng hồ để bàn, xem âm lịch, thời tiết, chất lượng không khí, bấm giờ Pomodoro, điều khiển máy tính từ xa)
- **Hỗ trợ cả Windows · macOS · Ubuntu / Linux**

---

## Bạn sẽ có gì trên màn hình?

Ứng dụng gồm **4 màn hình** (chạm nút ở thanh dưới cùng hoặc vuốt ngang để chuyển):

1. **Đồng hồ StandBy + Âm lịch + Đếm ngược Tết + Thời tiết + Không khí (AQI)**
   - Đồng hồ số lớn chạy từng giây, kèm **Âm lịch Việt Nam** offline (tự báo `Mùng 1`, `Rằm`, `Mùng 1 Tết`, Can Chi và **đếm ngược tới Tết Nguyên Đán**).
   - **Thời tiết & Chất lượng không khí (US AQI, PM2.5, PM10)** miễn phí từ Open-Meteo, có gợi ý mưa/UV 12 giờ tới và 4 mốc dự báo giờ tiếp theo.
   - **Tắt máy tính vẫn chạy:** khi mất kết nối máy tính khoảng 9 giây, điện thoại tự chuyển về màn Đồng hồ và tự cập nhật thời tiết mỗi 15 phút.
2. **Deck (Pomodoro + Điều khiển nhạc + Host Deck)**
   - **Pomodoro Timer** (`25p / 5p / 15p`) có chuông nhẹ khi hết giờ, tự **đếm số phiên tập trung trong ngày (`🍅 ×N`)**, không bị tự tắt/chuyển màn khi đang đếm.
   - **Thanh điều khiển nhạc (`⏮ ⏯ ⏭`)** hiển thị tên bài đang phát (Spotify / Apple Music trên macOS, `playerctl` trên Linux, phím media toàn hệ thống trên Windows).
   - **Host Deck (6 nút cảm ứng):** `Tắt tiếng`, `Giảm âm`, `Tăng âm`, mở nhanh `Antigravity`, mở nhanh `Claude`, và `Tắt màn` máy tính.
3. **Theo dõi máy tính (`Máy` — System Monitor)**
   - Hiển thị **CPU %, RAM %, Ổ đĩa %, Pin máy (hoặc AC)** và **Uptime** theo thời gian thực ngay trên bàn (0 thư viện ngoài).
4. **AI Quota Monitor** *(dành cho ai dùng Claude hoặc Antigravity)*
   - Theo dõi **`% Còn trống` / `% Đã dùng`** theo chu kỳ **5 giờ (5H)** và **7 ngày (Weekly)**.

**Tính năng chăm sóc pin & mắt tự động:**
- Hiển thị **pin điện thoại** ngay góc phải thanh đáy: cảnh báo đỏ **`CẮM SẠC`** khi `≤ 25%` và vàng **`RÚT SẠC`** khi đang sạc `≥ 80%`.
- Tự **gửi thông báo nhắc cắm/rút sạc lên máy tính** (chống lặp 30 phút).
- **Chế độ Đồng hồ lớn tối giản kiểu iPhone StandBy (tiết kiệm pin):** khi không thao tác trên máy tính (`≥ 90s`) hoặc khi tắt máy tính, màn hình tự chuyển sang nền đen tuyền chỉ còn **giờ phút khổng lồ `HH:MM`** kèm dòng nhỏ ngày/âm lịch/nhiệt độ/pin, tự hạ độ sáng dịu mắt (`70`), chỉ cập nhật theo phút và dịch chuyển nhẹ mỗi 5 phút (chạm vào màn hình bất kỳ để mở lại đầy đủ, hoặc chạm mặt đồng hồ ở màn 2 để bật thủ công).
- Tự **làm tối dịu mắt ban đêm (`23:00 – 07:00`)** — chạm màn hình để xem giờ tạm trong 15 giây.
- Chừa sẵn góc phải thanh đáy (`48px`) để không bị nút menu nổi của WallPanel che mất.

---

## Chuẩn bị

Bạn chỉ cần 3 thứ:
1. **1 điện thoại Android cũ** (khuyên dùng Android 9+, RAM 2 GB trở lên).
2. **1 máy tính** (Windows, macOS, hoặc Ubuntu/Linux) kết nối **chung mạng Wi-Fi** với điện thoại.
3. **Python 3** trên máy tính:
   - **macOS / Ubuntu:** thường đã có sẵn.
   - **Windows:** tải tại https://www.python.org/downloads/ — **nhớ tích ô `Add Python to PATH`** trước khi bấm Install.

---

## Hướng dẫn cài đặt (từng bước)

### Bước 1: Tải dự án về máy tính
- **Cách dễ nhất (không cần gõ lệnh):** bấm nút xanh **Code** ở đầu trang GitHub này → chọn **Download ZIP** → giải nén ra một thư mục dễ nhớ (ví dụ `Desktop/android-desk-hub`).
- **Hoặc nếu quen dùng Git:**
  ```bash
  git clone https://github.com/thangwskof/android-desk-hub.git
  cd android-desk-hub
  ```

### Bước 2: Bật chương trình trên máy tính

Chọn đúng hệ điều hành của bạn:

#### Windows
1. Mở thư mục vừa giải nén và **nhấp đúp file [start.bat](./start.bat)**.
   - Nếu cửa sổ *Windows Defender Firewall* hiện lên hỏi quyền mạng nội bộ → bấm **Allow access** (giữ nguyên cửa sổ dòng lệnh màu đen đang chạy).
2. Xem **địa chỉ IP Wi-Fi** của máy tính: mở **Command Prompt**, gõ `ipconfig`, tìm dòng **`IPv4 Address`** (ví dụ `192.168.0.10`).
3. *(Tùy chọn) Tự chạy mỗi khi mở máy:* nhấn `Win + R` → gõ `shell:startup` → Enter → kéo một **shortcut** của `start.bat` vào thư mục đó.

#### macOS
1. Mở ứng dụng **Terminal** trong thư mục dự án, rồi chạy:
   ```bash
   ./start.sh
   ```
   *(Màn hình sẽ tự in sẵn dòng `Wi-Fi LAN URL : http://<IP-của-bạn>:8787`.)*
2. *(Tùy chọn) Tự chạy ngầm mỗi khi mở máy:*
   ```bash
   ./install-autostart.sh     # bật tự chạy
   ./uninstall-autostart.sh   # gỡ khi không cần nữa
   ```
   Xem log nếu cần: `tail -f ~/Library/Logs/android-desk-hub.log`.

#### Ubuntu / Linux
1. Mở **Terminal** trong thư mục dự án, rồi chạy:
   ```bash
   python3 server.py
   ```
2. Xem **địa chỉ IP Wi-Fi**: gõ `hostname -I` (lấy dãy số đầu tiên, ví dụ `192.168.0.10`).
3. *(Tùy chọn) Tự chạy ngầm mỗi khi mở máy (`systemd --user`):*
   ```bash
   ./install-autostart-linux.sh     # bật tự chạy
   ./uninstall-autostart-linux.sh   # gỡ khi không cần nữa
   ```
   Xem log nếu cần: `journalctl --user -u android-desk-hub -f`.

> **Kiểm tra nhanh trên máy tính:** mở trình duyệt và vào `http://127.0.0.1:8787`. Thấy giao diện hiện lên là server đã chạy tốt!

---

### Bước 3: Hiển thị lên điện thoại Android cũ

#### Cách 1 — Dùng thử ngay trong 30 giây (không cần cài thêm app)
1. Mở **Chrome** (hoặc trình duyệt bất kỳ) trên điện thoại.
2. Nhập địa chỉ **`http://<IP-máy-tính>:8787`** *(ví dụ `http://192.168.0.10:8787` — **lưu ý là `http://`, không phải `https://`**)*.
3. Xoay ngang điện thoại là xong!

#### Cách 2 — Toàn màn hình như đồng hồ để bàn thật (khuyên dùng **WallPanel**)
1. Trên điện thoại, tải và cài file `.apk` miễn phí của **WallPanel** tại:
   https://github.com/TheTimeWalker/wallpanel-android/releases
2. Mở **WallPanel Settings** và chỉnh đúng 4 mục sau:
   - **Dashboard URL:** `http://<IP-máy-tính>:8787`
   - **Open On Device Boot:** **ON** *(tự mở lại dashboard khi điện thoại khởi động)*
   - **Prevent Screen Sleep:** **ON** *(giữ màn hình sáng khi làm đồng hồ độc lập lúc tắt máy tính)*
   - **HTTP REST API:** **ON** *(cổng mặc định `2971`)* + bật **Screen Brightness:** **ON** *(để máy tính tự chỉnh sáng/tối dịu mắt và tự cập nhật lại URL nếu router đổi IP)*
3. Quay lại màn hình chính của WallPanel — dashboard sẽ tự hiện toàn màn hình và server tự ghi nhận IP điện thoại cho bạn.

---

### Bước 4: Cá nhân hóa ngay trên màn hình (không cần sửa file)

Chạm biểu tượng **bánh răng `⚙`** ở thanh dưới cùng trên điện thoại để chỉnh:
- **Thành phố thời tiết:** nhập tên thành phố (ví dụ `Ho Chi Minh City`, `Hanoi`, `Da Nang`) — hoặc để trống để tự lấy theo vị trí IP.
- **Chế độ hiển thị:** tự chuyển `AI ↔ Đồng hồ` khi nghỉ tay, hoặc luôn hiện `Đồng hồ`.
- **Giờ tối ban đêm:** mặc định `23:00 – 07:00`, chỉnh lại theo giờ ngủ của bạn.
- **Gói AI:** chọn nhanh gói `Claude` / `Antigravity` nếu bạn có dùng.

---

## Câu hỏi thường gặp (FAQ)

- **Tắt máy tính thì đồng hồ và thời tiết có chạy tiếp không?**
  Có! Điện thoại tự chạy đồng hồ, âm lịch, Pomodoro và tự lấy thời tiết/AQI trực tiếp mỗi 15 phút ngay cả khi máy tính đã tắt.
- **Tôi không dùng Claude hay Antigravity thì có dùng được không?**
  Hoàn toàn được. Bạn chỉ cần vào `⚙` chọn chế độ **Luôn hiện Đồng hồ** (hoặc vuốt sang màn Đồng hồ / Pomodoro).
- **Điện thoại báo không mở được trang web?**
  Hãy kiểm tra 3 điều: (1) điện thoại và máy tính có bắt **cùng 1 mạng Wi-Fi** không (tránh Wi-Fi khách/Guest), (2) bạn đã gõ **`http://`** (không phải `https://`) kèm `:8787` chưa, (3) trên Windows có chặn **cổng `8787`** trong Windows Firewall không.
- **Làm sao để điện thoại cũ chạy mượt và bền pin khi để bàn?**
  - Tắt/gỡ bớt các app không dùng (CH Play, game, mạng xã hội...) để máy 2–3 GB RAM nhẹ hẳn.
  - Trên Android 9+, vào *Cài đặt → Mạng → Private DNS* nhập `dns.adguard-dns.com` để chặn quảng cáo toàn máy.
  - Nếu dùng màn **IPS LCD**, bật đồng hồ đứng yên lâu ngày không lo cháy màn (burn-in); tránh cắm sạc 100% liên tục nhiều tháng (có thể kết hợp ổ cắm thông minh hẹn giờ bật/tắt sạc).

---

<details>
<summary><b>Phần dành cho người dùng nâng cao / Lập trình viên</b></summary>

### Bảng tương thích hệ điều hành

| Tính năng | macOS | Ubuntu / Linux | Windows |
| :--- | :---: | :---: | :---: |
| Server & Giao diện Android (Wi-Fi) | ✅ | ✅ | ✅ |
| Đồng hồ StandBy + Âm lịch + Thời tiết + AQI + Pomodoro | ✅ | ✅ | ✅ |
| AI Quota (Claude Code + Antigravity) | ✅ | ✅ | ✅ |
| AI Quota (Claude Desktop `plan-usage-history.json`) | ✅ | ✅ (`~/.config/Claude`) | ✅ (`%APPDATA%\Claude`) |
| Tự chuyển AI ↔ Đồng hồ theo thời gian rảnh (`idle`) | ✅ (`ioreg`) | ✅ (`xprintidle` / GNOME / KDE) | ✅ (`GetLastInputInfo`) |
| Theo dõi máy tính (CPU / RAM / Ổ đĩa / Pin / Uptime) | ✅ (`ps` / `vm_stat` / `pmset`) | ✅ (`/proc` / `/sys`) | ✅ (Win32 API) |
| Điều khiển nhạc (`⏮ ⏯ ⏭`) & Now Playing | ✅ (Spotify / Music) | ✅ (`playerctl`) | ✅ (Phím media toàn máy) |
| Host Deck (Âm lượng, mở app, tắt màn) | ✅ (`osascript` / `pmset`) | ✅ (`pactl` / `amixer` / `xset` / `busctl`) | ✅ (Win32 API) |
| Thông báo pin lên máy tính | ✅ (`osascript`) | ✅ (`notify-send`) | ✅ (PowerShell) |
| Tìm lại IP WallPanel theo MAC (ARP) | ✅ (`arp -an`) | ✅ (`ip neigh` / `arp -an`) | ✅ (`arp -a`) |
| Script tự khởi động cùng hệ thống | ✅ (`launchd`) | ✅ (`systemd --user`) | Thủ công (`shell:startup`) |

### Cấu hình nâng cao (`config.json`)

File `config.json` được tự tạo và nằm trong `.gitignore` (xem mẫu tại [config.example.json](./config.example.json)).

| Trường | Mặc định | Ý nghĩa |
| :--- | :--- | :--- |
| `weather_city` | `""` | Để trống = tự xác định theo IP; nhập tên thành phố để ghim cố định |
| `wallpanel_ip` | `""` | IP điện thoại chạy WallPanel (server tự điền lần đầu mở từ Android) |
| `wallpanel_mac` | `""` | MAC điện thoại để tự tìm lại IP qua ARP nếu router đổi IP |
| `wallpanel_mode` | `"standby"` | `"standby"` (AI ↔ Đồng hồ lớn), `"always_minimal"`, `"always_clock"`, `"always_ai"`, `"sleep"` |
| `wallpanel_bright_awake` | `220` | Độ sáng lúc làm việc (`20–255`) |
| `wallpanel_bright_standby` | `70` | Độ sáng dịu mắt lúc hiện Đồng hồ lớn (`20–255`) |
| `wallpanel_idle_sleep_sec` | `90` | Số giây ngừng thao tác trước khi chuyển sang Đồng hồ |
| `wallpanel_night_sleep` | `true` | Tự tắt/tối màn hình ban đêm khi máy tính nghỉ |
| `wallpanel_night_start` / `end` | `"23:00"` / `"07:00"` | Khung giờ ban đêm (`HH:MM`) |

### API nội bộ

| Endpoint | Method | Mô tả |
| :--- | :---: | :--- |
| `/api/health` | `GET` | Kiểm tra server đang chạy (`{"ok":true}`) |
| `/api/metrics` | `GET` | Toàn bộ số liệu AI Quota, Hệ thống (CPU/RAM/Ổ đĩa/Pin), Nhạc đang phát, Thời tiết, AQI, Pin điện thoại, trạng thái WallPanel |
| `/api/system` | `GET` | Thông số CPU / RAM / Ổ đĩa / Pin máy / Uptime theo thời gian thực |
| `/api/weather` | `GET` | Thời tiết & Chất lượng không khí (`?force=1` để làm mới ngay) |
| `/api/config` | `POST` | Cập nhật cấu hình |
| `/api/phone-battery` | `POST` | Nhận mức pin từ Android & bắn thông báo lên máy tính |
| `/api/host-action` *(alias `/api/mac-action`)* | `POST` | Thực thi 9 lệnh an toàn đã whitelist (`media_prev`, `media_play`, `media_next`, `mute`, `vol_down`, `vol_up`, `open_antigravity`, `open_claude`, `sleep_display`) |

### Bảo mật & Quyền riêng tư
- **Không lưu thông tin cá nhân trong repo:** `config.json` (chứa IP/MAC/thành phố cá nhân) nằm trong `.gitignore`.
- **Không gửi nội dung hội thoại AI ra ngoài:** toàn bộ log Claude & Antigravity chỉ được đọc cục bộ trên máy tính của bạn. Chỉ có tọa độ/tên thành phố gọi tới Open-Meteo (`api.open-meteo.com`, `air-quality-api.open-meteo.com`) để lấy thời tiết & AQI.
- **Host Deck giới hạn cứng (allowlist):** chỉ chấp nhận đúng 9 hành động an toàn; không chạy shell tùy ý.
- Giao diện tuân thủ [DESIGN.md](./DESIGN.md) và được kiểm tra tự động qua [visual_check.sh](./.agents/skills/frontend-design-system/scripts/visual_check.sh).

</details>

---

## Giấy phép
Phát hành theo giấy phép [MIT License](./LICENSE).
