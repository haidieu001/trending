# YouTube Research Module — Logic & Nguyên tắc xử lý

> Tài liệu này mô tả chi tiết cách module `yt_research` hoạt động, để Claude hoặc
> AI assistant khác có thể hiểu và hỗ trợ phát triển/sửa lỗi hiệu quả.

## 1. Mục tiêu

Tìm kiếm kênh YouTube theo lĩnh vực (niche), đánh giá chất lượng kênh dựa trên
view/engagement, và kiểm tra xem nội dung từ các kênh YouTube đó có đang bị/được
tái sử dụng trên TikTok hay không.

**Kết quả mong đợi:** bảng kênh YouTube có cột:
- Thông tin kênh (tên, subscriber, total views)
- Thống kê video (avg views, top video views)
- TikTok reuse status (đã check chưa, bao nhiêu TK TikTok đang dùng)

---

## 2. Kiến trúc Plugin

```
app/yt_research/
├── __init__.py           → export version, đăng ký sẵn sàng
├── youtube_api.py        → gọi YouTube Data API v3
├── tiktok_crosscheck.py  → heuristic search TikTok
├── db_yt.py              → CRUD bảng ytres_*
├── routes.py             → Flask Blueprint (/api/ytresearch/*)
└── LOGIC.md              → tài liệu này
```

**Nguyên tắc plugin:**
- Module KHÔNG import ngược vào `app.server`, `app.pipeline`, `app.db` (chính).
- Module CHỈ import `app.config` (đường dẫn DB, Chrome, settings) và
  `app.collectors.chrome_cdp` + `app.collectors.tiktok_search` (tái sử dụng Chrome).
- Đăng ký vào app qua `try/except ImportError` → gỡ module không gây crash.
- Bảng DB prefix `ytres_` → gỡ bỏ bằng `DROP TABLE IF EXISTS ytres_*`.

---

## 3. Luồng dữ liệu (Data Flow)

```
┌─────────────────┐     ┌──────────────────┐     ┌───────────────────────┐
│  User nhập      │────▶│ YouTube Data API  │────▶│ ytres_channels        │
│  keyword niche  │     │ v3 search         │     │ ytres_videos          │
│  (VD: cooking)  │     │ channel stats     │     │ (lưu kết quả search)  │
└─────────────────┘     └──────────────────┘     └───────────┬───────────┘
                                                              │
                                                              ▼
                        ┌──────────────────┐     ┌───────────────────────┐
                        │ TikTok Search    │────▶│ ytres_crosscheck      │
                        │ (Chrome CDP)     │     │ (kết quả match)       │
                        │ Heuristic match  │     │ unique TK accounts    │
                        └──────────────────┘     └───────────────────────┘
```

---

## 4. YouTube API — Cách tìm kênh

### 4.1 Search Channels
- Endpoint: `GET https://www.googleapis.com/youtube/v3/search`
- Params: `q=keyword`, `type=channel`, `part=snippet`, `maxResults=25`
- Quota cost: 100 units/call (quota mặc định 10.000/ngày = ~100 lần search)

### 4.2 Channel Statistics
- Endpoint: `GET https://www.googleapis.com/youtube/v3/channels`
- Params: `id=CHANNEL_ID`, `part=snippet,statistics,contentDetails`
- Trả về: subscriberCount, viewCount, videoCount
- Quota cost: 1 unit/call (rất rẻ)

### 4.3 Channel Videos
- Endpoint: `GET https://www.googleapis.com/youtube/v3/search`
- Params: `channelId=UCxxx`, `type=video`, `order=viewCount|date`, `maxResults=50`
- Sau đó lấy stats từng video qua `videos?id=ID1,ID2,...&part=statistics,snippet`
- Quota cost: 100 + 1 = 101 units cho batch

### 4.4 Tính toán chất lượng kênh
```python
avg_views = total_recent_views / num_recent_videos
engagement_rate = (likes + comments) / views * 100
growth_signal = avg_views_30d / avg_views_90d   # > 1.0 = đang tăng
```

**Lưu ý quota:** module phải đếm quota đã dùng và cảnh báo user khi gần hết.

---

## 5. TikTok Cross-check — Logic Heuristic

### 5.1 Vấn đề cốt lõi

Video YouTube thường dài (5-60 phút). Khi được tái sử dụng trên TikTok:
- **Chia nhỏ** thành nhiều clip 30-60 giây
- **Đổi tiêu đề** (nhưng thường giữ keyword chính)
- **Thêm/bỏ watermark**
- **Dùng tên kênh YouTube** làm hashtag hoặc credit

→ **Không thể match chính xác 1:1**. Ta dùng heuristic search kết hợp nhiều dấu hiệu.

### 5.2 Chiến lược search (theo thứ tự ưu tiên)

| # | Dấu hiệu            | Query TikTok search         | Confidence | Giải thích |
|---|----------------------|-----------------------------|------------|------------|
| 1 | Tên kênh YouTube     | `"Channel Name"`            | 0.85       | TK TikTok thường credit nguồn |
| 2 | YouTube handle       | `@youtube_handle`           | 0.80       | Handle duy nhất, ít nhầm |
| 3 | Hashtag từ tên kênh  | `#channelname` (viết liền)  | 0.70       | Hashtag phổ biến khi repost |
| 4 | Tiêu đề video hot    | `"5-8 từ đầu tiêu đề"`     | 0.50       | Nhiều noise, cần filter |

### 5.3 Luồng xử lý cross-check

```
Bước 1: Lấy thông tin kênh YouTube (tên, handle, top videos)
       ↓
Bước 2: Tạo danh sách search queries (tối đa 5 queries/kênh)
       ↓
Bước 3: Với mỗi query → search trên TikTok (dùng TikTokSearchCollector)
       ↓
Bước 4: Parse kết quả → lọc video TikTok có dấu hiệu match
       ↓
Bước 5: Gom theo TikTok author → đếm unique accounts
       ↓
Bước 6: Tính reuse_score → lưu vào ytres_crosscheck
```

### 5.4 Cách xác định match (matching logic)

Một video TikTok được coi là "match" nếu thỏa ≥1 điều kiện:

```python
def is_match(tiktok_video, youtube_channel):
    desc = tiktok_video.description.lower()
    title = tiktok_video.title.lower()
    yt_name = youtube_channel.name.lower()
    yt_handle = youtube_channel.handle.lower()

    # Điều kiện 1: Nhắc đến tên kênh YouTube (confidence 0.85)
    if yt_name in desc or yt_name in title:
        return True, 0.85

    # Điều kiện 2: Nhắc đến YouTube handle (confidence 0.80)
    if yt_handle in desc or f"#{yt_handle}" in desc:
        return True, 0.80

    # Điều kiện 3: Hashtag trùng tên kênh (confidence 0.70)
    hashtag = "#" + yt_name.replace(" ", "")
    if hashtag in desc:
        return True, 0.70

    # Điều kiện 4: Từ khóa "youtube", "yt", "nguồn" trong desc (boost)
    has_yt_keyword = any(k in desc for k in ["youtube", "nguồn youtube",
                                              "credit", "source", "yt:"])
    # Nếu có keyword YouTube + cùng niche → candidate (cần human review)

    return False, 0.0
```

### 5.5 Tính reuse_score

```python
reuse_score = sum(match.confidence for match in matches) * log2(unique_accounts + 1)
```

- `reuse_score >= 5.0` → **Cao** (nhiều TK TikTok đang dùng)
- `reuse_score >= 2.0` → **Trung bình** (có dấu hiệu reuse)
- `reuse_score >= 0.5` → **Thấp** (ít dấu hiệu, cần xác minh)
- `reuse_score < 0.5`  → **Không phát hiện**

---

## 6. Database Schema

### ytres_channels
```sql
CREATE TABLE ytres_channels (
    id            TEXT PRIMARY KEY,   -- YouTube channel ID (UCxxx)
    title         TEXT DEFAULT '',    -- tên kênh
    handle        TEXT DEFAULT '',    -- @handle
    description   TEXT DEFAULT '',
    thumbnail_url TEXT DEFAULT '',
    subscriber_count INTEGER DEFAULT 0,
    view_count    INTEGER DEFAULT 0,  -- tổng view kênh
    video_count   INTEGER DEFAULT 0,
    avg_views     INTEGER DEFAULT 0,  -- trung bình views/video gần đây
    search_query  TEXT DEFAULT '',    -- keyword đã dùng để tìm
    niche         TEXT DEFAULT '',
    added_at      INTEGER DEFAULT 0,
    updated_at    INTEGER DEFAULT 0,
    -- Cross-check results (denormalize cho query nhanh):
    tiktok_checked     INTEGER DEFAULT 0,  -- 0/1
    tiktok_check_at    INTEGER DEFAULT 0,
    tiktok_accounts    INTEGER DEFAULT 0,  -- số unique TK TikTok match
    tiktok_reuse_score REAL DEFAULT 0,
    note          TEXT DEFAULT ''
);
```

### ytres_videos
```sql
CREATE TABLE ytres_videos (
    id            TEXT PRIMARY KEY,   -- YouTube video ID
    channel_id    TEXT NOT NULL,
    title         TEXT DEFAULT '',
    description   TEXT DEFAULT '',
    thumbnail_url TEXT DEFAULT '',
    view_count    INTEGER DEFAULT 0,
    like_count    INTEGER DEFAULT 0,
    comment_count INTEGER DEFAULT 0,
    duration_s    INTEGER DEFAULT 0,
    published_at  TEXT DEFAULT '',    -- ISO 8601
    added_at      INTEGER DEFAULT 0,
    FOREIGN KEY (channel_id) REFERENCES ytres_channels(id)
);
```

### ytres_crosscheck
```sql
CREATE TABLE ytres_crosscheck (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    yt_channel_id TEXT NOT NULL,
    search_query  TEXT DEFAULT '',     -- query đã search trên TikTok
    query_type    TEXT DEFAULT '',     -- 'channel_name' | 'handle' | 'hashtag' | 'video_title'
    tiktok_handle TEXT DEFAULT '',     -- @author trên TikTok
    tiktok_nickname TEXT DEFAULT '',
    tiktok_video_id TEXT DEFAULT '',
    tiktok_desc   TEXT DEFAULT '',
    tiktok_views  INTEGER DEFAULT 0,
    confidence    REAL DEFAULT 0,
    matched_at    INTEGER DEFAULT 0,
    FOREIGN KEY (yt_channel_id) REFERENCES ytres_channels(id)
);
CREATE INDEX idx_ytres_cc_channel ON ytres_crosscheck(yt_channel_id);
CREATE INDEX idx_ytres_cc_tiktok  ON ytres_crosscheck(tiktok_handle);
```

### ytres_searches
```sql
CREATE TABLE ytres_searches (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    query      TEXT NOT NULL,
    niche      TEXT DEFAULT '',
    results    INTEGER DEFAULT 0,
    searched_at INTEGER DEFAULT 0
);
```

---

## 7. API Endpoints

| Method | Path | Mô tả |
|--------|------|--------|
| GET | `/api/ytresearch/search?q=...&niche=...&max=25` | Tìm kênh YouTube |
| GET | `/api/ytresearch/channels` | Danh sách kênh đã lưu |
| POST | `/api/ytresearch/channels` | Thêm kênh thủ công (bằng URL/ID) |
| GET | `/api/ytresearch/channel/<id>` | Chi tiết 1 kênh + videos |
| DELETE | `/api/ytresearch/channel/<id>` | Xóa kênh |
| POST | `/api/ytresearch/crosscheck/<id>` | Chạy cross-check TikTok |
| GET | `/api/ytresearch/crosscheck/status` | Trạng thái cross-check |
| GET | `/api/ytresearch/crosscheck/<id>/results` | Kết quả chi tiết |
| GET | `/api/ytresearch/results` | Bảng tổng hợp tất cả kênh |

---

## 8. Giới hạn & Caveats

1. **YouTube API Quota**: 10.000 units/ngày. Search tốn 100 units. Module đếm
   và hiển thị quota đã dùng trong UI.

2. **TikTok cross-check không chính xác 100%**:
   - False positive: TikTok video nhắc đến YouTube channel nhưng không dùng nội dung
   - False negative: TikTok video dùng nội dung nhưng không credit nguồn
   - Mitigation: hiển thị confidence level, cho phép user đánh dấu manual

3. **Rate limiting**: TikTok search throttle nếu quá nhanh → delay 2-3 giây/query.

4. **Ngôn ngữ**: Tên kênh Unicode (tiếng Việt, Nhật, Hàn...) cần normalize trước
   khi tạo hashtag search.

---

## 9. Hướng mở rộng

- **Giai đoạn 2**: So sánh audio fingerprint (cần ffmpeg + chromaprint)
- **Giai đoạn 3**: Dùng Google Vision API hoặc perceptual hash để match thumbnail
- **Giai đoạn 4**: Tự động theo dõi (cron) kênh YouTube mới và alert khi có TikTok reuse mới
