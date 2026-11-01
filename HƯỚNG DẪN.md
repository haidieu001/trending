# Trend Radar — Hướng dẫn sử dụng

App nghiên cứu & phát hiện **format viral sớm** cho TikTok (và YouTube ở giai đoạn 2),
dựa trên **Outlier Score theo trung vị**. Thu thập miễn phí bằng Chrome thật + CDP,
phân tích format bằng AI, xuất ý tưởng nối thẳng vào **KICH BAN (Veo 3 Auto)**.

> Quy chuẩn nghiên cứu và scoring chi tiết nằm tại
> [NGUYÊN TẮC CHƯNG CẤT FORMAT.md](NGUYÊN%20TẮC%20CHƯNG%20CẤT%20FORMAT.md).
> Đọc tài liệu này trước khi coi một nhãn tự động là format có thể sản xuất.

Có **2 cách chạy**: (A) app **desktop Electron** (giao diện React/Tailwind, đẹp, tiện) —
khuyến nghị; (B) bản **web** thuần (chạy nhanh, không cần Node).

---

## A. App Desktop (Electron + React + Tailwind) — khuyến nghị

### Cài (một lần)
```bat
cd D:\2026\TRENDING
python -m pip install -r requirements.txt      :: backend Python
cd desktop
npm install                                     :: frontend Electron/React
```
Yêu cầu: Python 3.10+, Node.js 18+, Google Chrome.

### Chạy (chế độ phát triển)
```bat
cd D:\2026\TRENDING\desktop
npm run dev
```
Electron tự **spawn backend Python** (chế độ `--api-only`, cổng 8760), tự mở cửa sổ desktop
với UI React. Đóng cửa sổ → backend tự tắt theo.

### Đóng gói thành .exe (tùy chọn, sau này)
```bat
npm run dist        :: tạo installer trong desktop\release\
```
Lưu ý: bản đóng gói vẫn cần Python + Chrome trên máy đích (backend chạy bằng Python hệ thống).
Muốn .exe hoàn toàn độc lập thì cần bọc backend bằng PyInstaller — làm sau nếu cần.

---

## B. Bản Web thuần (không cần Node)

Nhấp đúp **`run.bat`** hoặc:
```bat
python run.py
```
- Trình duyệt tự mở `http://127.0.0.1:8760/` (dashboard HTML gọn nhẹ).
- Dùng khi không muốn cài Node, hoặc để truy cập từ máy khác trong mạng.

> Cả hai bản **dùng chung một backend, một cơ sở dữ liệu** — chạy bản nào cũng ra cùng dữ liệu.
> App luôn tự khởi động **một Chrome riêng** (profile `chrome_profile\`, cổng CDP 9455) để
> thu thập — không đụng Chrome cá nhân, không đụng KICH BAN/VEO3_PRO.

## 3. Quy trình dùng hằng ngày

1. **Watchlist → Thêm kênh / Nhập hàng loạt**
   Nhập handle TikTok cần theo dõi, gắn thị trường (VN/US) và ngách.
   Nhập hàng loạt: mỗi dòng `@handle, VN, news`.

2. **Bấm ▶ Thu thập ngay**
   App mở từng profile, lấy view của mọi video gần đây, tính:
   - **Outlier Score** = views ÷ trung vị kênh (cùng định dạng)
   - **Đà (velocity)** = view/giờ giữa 2 lần thu thập → phát hiện video "đang nổ"

3. **Outlier Feed** — xem video vượt trội, lọc theo ngưỡng & thị trường:
   - 🟢 **3–10x** = vùng nên làm  ·  🟠 **10–20x** = mạnh  ·  🔴 **≥20x** = cẩn trọng
     (thường do yếu tố ngoại lai: được share, sự kiện — khó lặp lại)
   - Bấm **+ ý tưởng** để đẩy video vào hàng đợi.

4. **Phân tích AI** (tách FORMAT khỏi TOPIC):
   - Điền ngách → **Tạo prompt** → copy chạy qua Gemini/GPT/Claude (hoặc AI của KICH BAN).
   - Dán JSON kết quả trở lại → **Lưu Format & Ý tưởng**.
   - AI chỉ xác nhận format khi nêu được hook → diễn biến → visual/pacing → payoff;
     sau đó sinh tối đa 6 ý tưởng thử nghiệm có biến kiểm soát (hook, visual hoặc payoff).

5. **Bằng chứng format** — ≥2 kênh là *tín hiệu sớm*; ưu tiên thử khi đạt ≥3 kênh,
   ≥8 bài và lift vượt baseline. Không sao chép chỉ vì một outlier cực lớn.

6. **Ý tưởng → → KICH BAN**
   Chọn niche của KICH BAN, xem trước prompt, bấm gửi → KICH BAN tự sinh kịch bản
   (cần Veo 3 Auto đang chạy). Không thì chỉ cần **Xuất báo cáo** để tự dùng.

## 4. Truy cập từ xa (miễn phí)

Mặc định app chỉ nghe `127.0.0.1:8760` (chỉ máy này truy cập được).
- **Trong mạng LAN**: chạy `python run.py --lan` (hoặc đặt `TREND_RADAR_HOST=0.0.0.0`),
  máy khác vào `http://<IP-máy-này>:8760`. Nên đặt khóa truy cập trước.
- **Ra Internet**: dùng Cloudflare Tunnel (miễn phí) hoặc ngrok trỏ vào cổng 8760.
  **Bắt buộc** vào **Cài đặt → Khóa truy cập** đặt một chuỗi bí mật; khi đó mọi truy cập
  phải kèm `?token=CHUỖI_ĐÓ`.

```bat
:: ví dụ Cloudflare Tunnel
cloudflared tunnel --url http://localhost:8760
```

## 5. Tự động hóa — thu thập hằng ngày

Đã tạo sẵn **Windows Scheduled Task** "TrendRadar Daily Collect" chạy `collect_daily.bat`
mỗi ngày **7:00 sáng** (thu thập lại toàn bộ watchlist, cập nhật outlier + đà velocity).
Log ghi ở `data\logs\daily_collect.log`.

- Đổi giờ chạy:
  ```bat
  schtasks /Change /TN "TrendRadar Daily Collect" /ST 06:30
  ```
- Chạy thử ngay:
  ```bat
  schtasks /Run /TN "TrendRadar Daily Collect"
  ```
- Xóa task:
  ```bat
  schtasks /Delete /TN "TrendRadar Daily Collect" /F
  ```
- Hoặc thu thập thủ công 1 lần: `python run.py --collect` (hoặc menu run.bat → [3]).
- Chỉ thu thập kênh thị trường US: `python run.py --collect --market US`
  (thêm `--limit 3` để chạy thử vài kênh). Lưu ý: trang profile của kênh cụ thể thì
  quốc gia không quan trọng; còn tìm kiếm/For You do TikTok phục vụ theo IP + cookie
  của Chrome, nên chạy từ IP Việt Nam sẽ ra kết quả thiên về VN.
- Nếu cửa sổ Chrome của app bị đóng giữa chừng, collector tự mở lại Chrome và thử lại
  kênh đó (tối đa 3 lần) rồi đi tiếp. **Đừng đóng cửa sổ Chrome/console khi đang chạy**:
  đóng console (Ctrl+C) sẽ dừng cả phiên.

Lưu ý: máy phải đang bật + đăng nhập lúc 7:00 để Chrome mở được. Mỗi lần thu thập
~150 kênh mất khoảng 60 phút (chạy nền, mở Chrome riêng).

---

## Phương pháp — vì sao đáng tin

App tái hiện phương pháp trong bài viết (1of10/vidIQ/ViewStats cũng dùng) **nhưng sửa 5 lỗi
thống kê** mà bài viết bỏ qua:

| Lỗi gốc | Cách app sửa |
|---|---|
| Video mới bị chấm thấp oan | Chuẩn hóa theo tuổi + dùng velocity (view/giờ) |
| Trộn Shorts & long-form | Baseline **riêng theo định dạng** |
| Baseline all-time bị trôi | Median của **20 video gần nhất** cùng định dạng |
| Outlier ăn may (survivorship) | ≥2 kênh chỉ là candidate; tính cả bài thất bại, hit rate thận trọng và lift theo kênh |
| ">30x copy ngay" | Vùng hành động **3–10x**; ≥20x gắn cờ kiểm tra ngoại lai |

**Lưu ý thực tế**: đây là công cụ **nâng tỷ lệ trúng**, không phải máy dự đoán tuyệt đối
(nghiên cứu học thuật: mô hình tốt nhất chỉ giải thích <50% độ viral). Làm nhiều ý tưởng
theo format đã chứng minh → tăng xác suất, chấp nhận đa số vẫn có thể không nổ.

---

## Cấu trúc mã

```
app/
  config.py        cấu hình, đường dẫn, ngưỡng
  db.py            SQLite: channels, videos, snapshots (time series), ideas, formats
  scoring.py       ★ outlier score theo trung vị (THUẦN, có test — tests/test_scoring.py)
  pipeline.py      orchestrator: thu thập → lưu → chấm → gom cụm
  formats.py       lớp AI: build prompt gom cụm + ingest kết quả
  integrations.py  xuất báo cáo + gửi KICH BAN
  server.py        Flask API + dashboard
  collectors/
    base.py        adapter interface (đổi nguồn không đụng phần còn lại)
    chrome_cdp.py  quản lý Chrome riêng + tiện ích CDP
    tiktok.py      adapter TikTok (chặn /api/post/item_list)
  templates/index.html   dashboard 1 trang
data/              trending.db, watchlist.json, settings.json, logs/
exports/           báo cáo xuất ra
run.py / run.bat   khởi động
```

Đổi nguồn dữ liệu TikTok (vd sang ScrapeCreators khi cần scale) chỉ cần viết 1 adapter mới
kế thừa `CollectorAdapter` — scoring/DB/dashboard giữ nguyên.

```
desktop/           app Electron + React + Tailwind (giao diện đẹp)
  electron/main.js spawn backend Python + tạo cửa sổ
  electron/preload.cjs  cầu nối an toàn
  src/
    api.ts         gọi REST API backend
    store.ts       Zustand (state toàn cục)
    components/    Layout (sidebar tím gradient), ui (Modal, Toast, StatCard)
    pages/         Feed, Formats, AI, Ideas, Watchlist, Settings
  tailwind.config.js  theme tím/dark, font Inter + JetBrains Mono
  vite.config.ts  Vite (cổng dev 5219)
```

**Kiến trúc desktop**: Electron chỉ là *vỏ* — toàn bộ engine (scraping, scoring, DB, AI) vẫn là
backend Python chạy làm tiến trình con. React gọi backend qua HTTP localhost. Nhờ vậy bản web
và bản desktop dùng chung 100% logic; sửa backend một lần, cả hai cùng được.

## YouTube US (thêm 03/10/2026)

Cùng cách chấm như TikTok: so mỗi video với trung vị các video cùng định dạng của chính kênh đó. Shorts (≤3 phút) và video dài được tính riêng.

1. Khai báo ngách: mỗi ngách trong `data/niche_seeds.json` cần có `"platform": "youtube"` và `"market": "US"`, kèm 2–3 từ khóa tiếng Anh.
2. Tìm kênh (dùng yt-dlp, không tốn quota):
   `python run.py --yt-discover [--niches id1,id2] [--top 8]`
3. Thu thập. Lệnh này gọi YouTube Data API qua danh sách video tải lên của kênh, tốn khoảng 5 đơn vị quota mỗi kênh và không cần Chrome:
   `python run.py --collect --platform youtube --market US [--limit 3]`
4. Xem kết quả:
   - API: `/api/formats/distill?market=US&platform=youtube` và `/api/niches/overview?market=US&platform=youtube`.
   - Luôn lọc theo `platform` để không trộn TikTok với YouTube.
   - Bảng "gom cụm format" trong thư viện sau mỗi lần thu thập hiện vẫn gộp cả hai nền tảng, chỉ để tham khảo.

Ghi chú:
- Mẫu tiêu đề tiếng Anh đã có sẵn: Why it sucks to be, Explained like you're 5, Psychology of people who, Would you survive, Every … explained, The entire history of, What if, When …, You've never heard of.
- Khóa API lấy từ `youtube_api_key` trong `data/settings.json`, hoặc từ biến môi trường `YOUTUBE_API_KEY`.
