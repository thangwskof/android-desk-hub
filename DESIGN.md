# DESIGN.md — Android Desk Hub Design System

> **Single Source of Truth** cho toàn bộ giao diện frontend của dự án `android-desk-hub`.
> Mọi chỉnh sửa hoặc trang mới **BẮT BUỘC** đọc tài liệu này trước khi viết code và chỉ được sử dụng các **Design Tokens** đã định nghĩa.

---

## 1. Lựa chọn hệ thống thiết kế (Đánh giá 6 quy chuẩn chính thức)

### Bối cảnh dự án & thiết bị mục tiêu
- **Sản phẩm:** Màn hình giám sát hạn mức & mức tiêu thụ AI thời gian thực (**Claude** + **Antigravity**) theo chu kỳ **5 giờ (5H)** và **7 ngày (Weekly)**.
- **Thiết bị chính:** Điện thoại Android cũ chạy ngang làm **Desk Info Hub** để bàn (hỗ trợ cả **Android 9+ / WebView Chromium 71+** với WallPanel Kiosk lẫn Android mới hơn, khung nhìn ngang thực tế `760×360`–`800×360` dp), đồng thời thích ứng tốt trên điện thoại dọc (`< 600px`) và desktop (`≥ 840px`).
- **Tương thích Chromium 71:** Không dùng `inset:` (dùng `top/right/bottom/left`), bọc `clamp()` trong `@supports (width: clamp(1px, 2px, 3px))`, kèm `grid-gap` trước `gap` và margin theo token cho flexbox.
- **Tech Stack:** HTML5 + CSS3 thuần + Vanilla JS + Inline SVG (0 thư viện ngoài, không dùng `backdrop-filter: blur` gây nặng GPU di động).

### So sánh 6 hệ thống thiết kế
| Hệ thống | Điểm mạnh cốt lõi | Phù hợp với dự án này |
| :--- | :--- | :--- |
| ① **Apple HIG** | Thứ bậc thị giác rõ ràng, khoảng thở (breathing room), bo góc đồng tâm, safe-area & khả năng liếc nhanh từ xa | **Áp dụng (Thẩm mỹ & Thứ bậc thị giác)** |
| ② **Material Design 3** | 5 Window Size Classes chuẩn (`Compact <600`, `Medium 600–839`, `Expanded ≥840`) & bố cục đa khung | **Áp dụng (Hệ thống điểm ngắt đáp ứng)** |
| ③ **Microsoft Fluent 2** | Thang 4px + đường viền hairline `1px` phân lớp nền tối không cần đổ bóng nặng | **Áp dụng (Viền hairline `1px` trên nền tối)** |
| ④ **IBM Carbon** | Tối ưu hiển thị dữ liệu mật độ cao (telemetry), thang khoảng cách `2px–64px` (`$spacing-01..10`), lưới 2x (mini-unit `8px`), phân tầng bề mặt tối & số `tabular-nums` | **HỆ THỐNG NỀN TẢNG CHÍNH (Primary)** |
| ⑤ **Atlassian** | Quản trị khoảng cách cho hệ thống hàng chục trang kiểu Jira/Confluence | Không chọn (dư thừa cho màn hình 1-view) |
| ⑥ **Ant Design** | Lưới 24 cột cho trang quản trị SaaS nhiều bảng/form | Không chọn (quá nặng cấu trúc cho cockpit 1 màn hình) |

### Quyết định kiến trúc
Sử dụng **IBM Carbon 2x Telemetry** làm nền tảng cấu trúc & thang khoảng cách, kết hợp **Apple HIG** cho độ thoáng/thứ bậc liếc nhanh & bo góc đồng tâm, và **Material Design 3** cho điểm ngắt màn hình — **hợp nhất hoàn toàn thành 1 bộ CSS Custom Properties duy nhất** để tuyệt đối không xảy ra xung đột thị giác.

---

## 2. Hệ thống lưới & Điểm ngắt đáp ứng (M3 Window Size Classes + Carbon 2x Grid)

- **Đơn vị cơ sở (Mini-Unit):** `8px` (bước vi chỉnh `2px` / `4px` cho chi tiết nhỏ).
- **Quy tắc khung hình chính (Single-Screen Landscape Cockpit):** Toàn bộ thông tin cốt lõi hiển thị trọn vẹn trong `100%` chiều cao khung nhìn, không cuộn nội dung.

| Class (M3) | Điều kiện Viewport | Số cột chính | Bố cục chuẩn | Margin ngoài | Gutter giữa khối |
| :--- | :--- | :---: | :--- | :---: | :---: |
| **Compact** (Mobile dọc) | `width < 600px` | 1 cột (4 sub-cols) | Xếp dọc 2 thẻ Provider, mỗi thẻ 2 đồng hồ ngang | `--sp-3` (`8px`) | `--sp-3` (`8px`) |
| **Medium Landscape** (Android ngang) | `width: 600px–839px` & `height ≤ 450px` | 2 cột bằng nhau (8 sub-cols) | 2 thẻ **Claude** \| **Antigravity** song song, mỗi thẻ chứa 2 vòng đo `5H` + `Weekly` ngang, thanh dock đáy `28px` | `--sp-4` (`12px`) | `--sp-4` (`12px`) |
| **Expanded / Desktop** | `width ≥ 840px` | 2 cột căn giữa (`max-width: 1120px`) | 2 thẻ rộng thoáng + khoảng thở lớn hơn | `--sp-6` (`24px`) | `--sp-5` (`16px`) |

### Chế độ StandBy (Đồng hồ để bàn + Âm lịch + Đếm ngược Tết + Thời tiết + AQI)
- Khi ở màn **Đồng hồ**, bố cục 2 cột **`1.15fr 1fr`**: thẻ trái **Đồng hồ số lớn + Âm lịch Việt Nam (UTC+7) + Pill Đếm ngược Tết** (+ tóm tắt `Claude 5H` / `AGY 5H`), thẻ phải **Thời tiết + Chất lượng không khí (US AQI / PM2.5)** (icon SVG màu token, gợi ý 12h, 4 mốc giờ, độ ẩm/gió/UV). Chạm vào vùng đồng hồ để vào chế độ **Đồng hồ tối giản kiểu iPhone StandBy (`mode-minimal`)**.
- **Chế độ Đồng hồ tối giản (`mode-minimal`):** tự kích hoạt khi máy tính nghỉ `≥ 90s` hoặc mất kết nối/tắt máy tính; chỉ hiển thị **giờ phút khổng lồ `HH:MM`** (màu `--fg-primary`, dấu `:` màu `--accent-claude`) + 1 dòng phụ mờ (`Thứ, ngày · ÂL · nhiệt độ · pin`), tự hạ độ sáng (`wallpanel_bright_standby: 70`), chỉ cập nhật DOM khi đổi phút và dịch chuyển nhẹ `±6px` mỗi 5 phút chống burn-in. Chạm bất kỳ đâu để mở lại bảng điều khiển đầy đủ.
- Tự giữ sáng liên tục trong ngày (`07:00–23:00`: độ sáng `220` lúc làm việc / `70` lúc StandBy) và tự tối ban đêm (`23:00–07:00`, kèm `#nightVeil` cục bộ khi tắt máy tính).

### Màn hình 3 — Deck (Pomodoro + Streak + Media Controls + Host Stream Deck)
- Lưới 2 cột bằng nhau: thẻ trái **Pomodoro Timer** (dùng chung vòng đo SVG radial, các mốc `25p / 5p / 15p`, pill đếm phiên hoàn thành `🍅 ×N` lưu trong `localStorage`, chuông WebAudio nhẹ, không tự chuyển màn khi đang đếm giờ), thẻ phải **Host Deck** (thanh **Now Playing + nút `⏮ ⏯ ⏭`** ở trên + lưới `3×2` gồm 6 nút đa nền tảng macOS/Ubuntu/Windows: `Tắt tiếng`, `Giảm âm`, `Tăng âm`, `Antigravity`, `Claude`, `Tắt màn`).

### Màn hình 4 — System Monitor (`Máy`)
- Lưới 2 cột bằng nhau tái sử dụng hoàn toàn component `.well` + vòng đo SVG radial: thẻ trái **HIỆU NĂNG** (**CPU %** + **RAM %**), thẻ phải **THIẾT BỊ** (**Ổ đĩa %** + **Pin máy / AC** kèm Uptime). Thang màu ngữ nghĩa ngược lại với Quota (`≥ 65%` cảnh báo vàng, `≥ 85%` đỏ nguy hiểm).
- Thanh dock đáy giữ 4 nút chuyển màn (`AI`, `Đồng hồ`, `Deck`, `Máy`) + `⚙` bên trái và chừa vùng an toàn `48px` bên phải để không bị nút menu nổi của WallPanel che mất.

### Quy tắc Safe Area & Thanh trình duyệt di động
- Luôn tôn trọng `env(safe-area-inset-*)` để tránh camera nốt ruồi, góc bo phần cứng và thanh điều hướng Android.
- Khi chạy chế độ toàn màn hình trên Lightning Browser (Android WebView), giữ token `--safe-top-offset` để vùng nội dung không bị cắt mép trên.

---

## 3. Thang khoảng cách thống nhất (Carbon `2px–64px` Spacing Tokens)

**CẤM dùng giá trị pixel lẻ ngoài danh sách này** (ví dụ cấm `5px`, `7px`, `9px`, `11px`, `13px`, `15px`, `18px`).

| Token | Giá trị | Vai trò sử dụng bắt buộc |
| :--- | :---: | :--- |
| `--sp-1` | `2px` | Vi chỉnh quang học, khe siêu nhỏ giữa nhãn và giá trị phụ |
| `--sp-2` | `4px` | Khoảng cách icon–chữ, khoảng cách giữa các phần tử gắn chặt |
| `--sp-3` | `8px` | Base mini-unit: khoảng cách giữa các thành phần anh em, padding nút/pill |
| `--sp-4` | `12px` | Padding nội bộ thẻ phụ, gutter trên màn hình Medium Landscape |
| `--sp-5` | `16px` | Padding thẻ chính (Card), gutter chuẩn trên Expanded/Desktop |
| `--sp-6` | `24px` | Phân tách khu vực lớn, margin ngoài Desktop |
| `--sp-7` | `32px` | Khoảng trống phân cụm vĩ mô |
| `--sp-8` | `40px` | Chiều cao thanh điều hướng/header lớn |
| `--sp-9` | `48px` | Vùng chạm chuẩn tối thiểu cho hành động chính |
| `--sp-10` | `64px` | Khoảng thở lớn cho màn hình rộng |

---

## 4. Bo góc đồng tâm & Kích thước thành phần (Apple HIG Concentric Radii)

**Nguyên tắc bo góc đồng tâm:** `radius_ngoài = radius_trong + padding_ngăn_cách` (hoặc bậc liền kề trong thang token).

| Token | Giá trị | Thành phần áp dụng |
| :--- | :---: | :--- |
| `--r-xs` | `4px` | Tag siêu nhỏ, thanh bar mini |
| `--r-sm` | `8px` | Nút bấm (`button`), ô chọn gói, badge phụ |
| `--r-md` | `12px` | Ô chỉ số con (Metric Well) bên trong thẻ chính |
| `--r-lg` | `16px` | Thẻ chính (Provider Card), hộp thoại Modal |
| `--r-pill` | `999px` | Trạng thái `LIVE` / `IDLE`, thanh tiến độ, chấm chỉ báo |

### Kích thước thành phần chuẩn
- `--stroke-hairline`: `1px` (Fluent 2 neutral stroke)
- `--gauge-size`: `clamp(92px, 28vh, 132px)` (Vòng đo SVG sắc nét, căn đều tâm)
- `--gauge-stroke`: `8px` (Độ dày nét vòng đo đồng nhất cho cả 4 đồng hồ)
- `--dock-height`: `28px` (Thanh thông số tổng hợp dưới đáy)

---

## 5. Hệ thống màu sắc & Phân tầng bề mặt tối (Carbon Dark Layering)

Không dùng nền trắng chói hoặc `backdrop-filter: blur()`. Phân tầng độ sâu bằng độ sáng bề mặt + viền hairline `1px` + highlight mép trên `inset 0 1px 0`.

| Token | Giá trị | Vai trò |
| :--- | :---: | :--- |
| `--bg-canvas` | `#05070B` | Nền gốc toàn màn hình (AMOLED-friendly, tiết kiệm pin) |
| `--bg-surface-1` | `#0C111B` | Bề mặt cấp 1: Thẻ Provider chính, Modal |
| `--bg-surface-2` | `#121A28` | Bề mặt cấp 2: Ô đồng hồ (Metric Well), nút phụ |
| `--bg-surface-3` | `#1A2436` | Bề mặt cấp 3: Track vòng đo, trạng thái hover/active |
| `--border-subtle` | `rgba(148, 163, 184, 0.14)` | Viền mảnh mặc định cho thẻ cấp 1 |
| `--border-inner` | `rgba(148, 163, 184, 0.08)` | Viền mờ cho ô cấp 2 |
| `--highlight-top` | `inset 0 1px 0 rgba(255, 255, 255, 0.05)` | Ánh sáng cạnh trên tạo chiều sâu tinh tế |
| `--fg-primary` | `#F8FAFC` | Số liệu chính (độ tương phản > 15:1) |
| `--fg-secondary` | `#CBD5E1` | Tiêu đề phụ, tên model, giá trị phụ |
| `--fg-muted` | `#7C8EA8` | Nhãn phụ, thời gian reset, chú thích (tương phản ≥ 4.8:1) |
| `--accent-claude` | `#F59E0B` | Màu định danh **Claude** (Amber) |
| `--accent-claude-soft` | `rgba(245, 158, 11, 0.12)` | Nền nhấn nhẹ cho Claude |
| `--accent-agy` | `#38BDF8` | Màu định danh **Antigravity** (Sky Cyan) |
| `--accent-agy-soft` | `rgba(56, 189, 248, 0.12)` | Nền nhấn nhẹ cho Antigravity |
| `--state-ok` | `#10B981` | Trạng thái tốt / `LIVE` / Còn trống `> 35%` |
| `--state-warn` | `#F59E0B` | Cảnh báo trung bình / Còn trống `16%–35%` |
| `--state-danger` | `#F43F5E` | Cảnh báo cao / Còn trống `≤ 15%` hoặc mất kết nối |

---

## 6. Thứ bậc chữ & Số liệu (Typography & Visual Hierarchy)

- **Font stack:** `-apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif` (0 request font ngoài).
- **Bắt buộc `font-variant-numeric: tabular-nums`** cho mọi chữ số (`%`, đồng hồ, token, bộ đếm ngược) để số không bị nhảy ngang khi cập nhật mỗi 3 giây.

| Bậc thứ bậc | Token | Cỡ chữ | Trọng lượng | Mục đích |
| :--- | :--- | :---: | :---: | :--- |
| **Level 1 — Hero Metric** | `--fs-hero` | `clamp(22px, 4.2vw, 30px)` | `800` | `% Còn trống` ở tâm vòng đo — điểm nhìn đầu tiên từ xa |
| **Level 2 — Section Title** | `--fs-title` | `14px` | `700` | Tên nền tảng (`CLAUDE`, `ANTIGRAVITY`) |
| **Level 3 — Sub-metric** | `--fs-body` | `12px` | `600` | `Đã dùng X%`, tổng hôm nay, tốc độ |
| **Level 4 — Label** | `--fs-sm` | `11px` | `600` | Nhãn `5 GIỜ (5H)`, `TUẦN (7 NGÀY)`, thời gian reset |
| **Level 5 — Micro** | `--fs-xs` | `10px` | `700` | Chữ `CÒN TRỐNG`, badge `LIVE`, thông số phụ chân ô |
| **StandBy Clock** | `--fs-clock` | `64px` (`clamp(52px, 10.5vw, 92px)`) | `800` | Giờ số lớn (`HH:MM`) trong chế độ Đồng hồ để bàn |
| **StandBy Seconds** | `--fs-clock-sec` | `20px` | `700` | Giây (`:SS`) bên cạnh giờ chính |
| **StandBy Date** | `--fs-date` | `14px` | `700` | Thứ và ngày tháng tiếng Việt |
| **Weather Hero Temp** | `--fs-wtemp` | `40px` (`clamp(36px, 6.2vw, 56px)`) | `800` | Nhiệt độ hiện tại trong thẻ Thời tiết |

---

## 7. Nguyên tắc khoảng trắng & Căn chỉnh

1. **Nguyên tắc gần gũi (Proximity):** Các thông tin thuộc cùng 1 chỉ số cách nhau `--sp-1` hoặc `--sp-2`; các ô chỉ số cách nhau `--sp-3` (`8px`); hai thẻ nền tảng cách nhau `--sp-4` (`12px`).
2. **Tối thiểu 35% không gian thoáng thị giác:** Không nhồi nhét đường kẻ chia cắt dư thừa — dùng sự khác biệt màu nền (`--bg-surface-1` vs `--bg-surface-2`) và khoảng trống để phân nhóm.
3. **Căn chỉnh trục tuyệt đối:** Hai thẻ **Claude** và **Antigravity** phải có cùng chiều cao, cùng vị trí hàng tiêu đề, cùng tâm trục ngang của 4 vòng đo SVG.
4. **Quy tắc cộng tổng nhất quán:** `used_int + remaining_int` luôn bằng chính xác `100%`.

---

## 8. Quy tắc cấm (Strict Anti-Patterns)

- **CẤM** viết giá trị khoảng cách, bo góc, cỡ chữ hoặc màu sắc cứng (magic numbers) ngoài CSS custom properties đã khai báo trong `:root`.
- **CẤM** trộn lẫn quy ước của nhiều hệ thống (ví dụ: không dùng nút vuông góc cứng 0px của Carbon trộn với pill bóng đổ dày của Material 2).
- **CẤM** dùng `backdrop-filter: blur()`, animation nặng liên tục, hoặc thư viện JS/CSS từ CDN ngoài.
- **CẤM** kết thúc chỉnh sửa frontend mà chưa chụp ảnh màn hình bản render thực tế và kiểm tra 5 tiêu chí thị giác.

---

## 9. Quy trình kiểm tra thị giác bắt buộc (Visual QA Checklist)

Sau mỗi lần tạo mới hoặc sửa giao diện frontend, phải chụp ảnh màn hình thực tế và kiểm tra đủ 5 điểm:
1. **Không cắt mép / không tràn khung:** Toàn bộ 4 vòng đo, tiêu đề thẻ và thanh đáy hiển thị trọn vẹn trong 1 khung hình, không mất chữ ở mép trên/dưới/trái/phải.
2. **Căn chỉnh & đối xứng:** Hàng tiêu đề, tâm vòng đo và mép dưới của 2 cột thẳng hàng tuyệt đối.
3. **Thứ bậc thị giác:** Nhìn lướt trong 1 giây phải nhận ra ngay `% còn trống` > `nền tảng` > `5H / Weekly` > `thời gian reset`.
4. **Khoảng trắng & độ tương phản:** Không chồng chữ, không dính sát viền, chữ số đọc rõ ở độ sáng trung bình.
5. **Khả năng thích ứng di động:** Kiểm tra thực tế trên màn hình Android ngang (`760×360`–`800×360` dp toàn màn hình) và đảm bảo responsive không vỡ trên viewport dọc `< 600px`.
