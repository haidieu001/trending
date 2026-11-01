# -*- coding: utf-8 -*-
"""SQLite storage — kênh, video, và SNAPSHOT view theo thời gian (time series).

Vì sao lưu time series: outlier score dựa trên view HIỆN TẠI so với baseline, nhưng
để phát hiện "đang nổ" ta cần tốc độ tăng view → cần ít nhất 2 mốc thời gian. Mỗi lần
thu thập ghi 1 snapshot; velocity = Δview / Δgiờ giữa 2 snapshot gần nhất.

Thiết kế tôn trọng ToS: có hàm prune_old_snapshots() để không giữ dữ liệu công khai quá
lâu (mặc định 45 ngày) — mọi tính toán baseline chỉ cần dữ liệu gần đây.
"""
from __future__ import annotations

import os
import sqlite3
import time
import threading
from contextlib import contextmanager

from . import config

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    id            TEXT PRIMARY KEY,       -- platform:handle (vd 'tiktok:@60giay.com')
    platform      TEXT NOT NULL,          -- 'tiktok' | 'youtube'
    handle        TEXT NOT NULL,          -- @unique_id hoặc channelId
    display_name  TEXT DEFAULT '',
    market        TEXT DEFAULT '',        -- 'VN' | 'US'
    niche         TEXT DEFAULT '',        -- nhãn ngách của người dùng
    url           TEXT DEFAULT '',
    active        INTEGER DEFAULT 1,
    added_at      INTEGER DEFAULT 0,
    last_collect  INTEGER DEFAULT 0,
    note          TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS videos (
    id            TEXT PRIMARY KEY,       -- platform:video_id
    channel_id    TEXT NOT NULL,
    platform      TEXT NOT NULL,
    fmt           TEXT DEFAULT 'tiktok',  -- 'tiktok' | 'yt_short' | 'yt_long'
    title         TEXT DEFAULT '',        -- desc/tiêu đề
    hook          TEXT DEFAULT '',        -- dòng chữ 2 giây đầu (nếu trích được)
    cover_url     TEXT DEFAULT '',
    url           TEXT DEFAULT '',
    duration_s    INTEGER DEFAULT 0,
    create_time   INTEGER DEFAULT 0,      -- Unix giây, thời điểm ĐĂNG video
    first_seen    INTEGER DEFAULT 0,
    last_seen     INTEGER DEFAULT 0,
    -- snapshot mới nhất (denormalize để query nhanh):
    cur_views     INTEGER DEFAULT 0,
    cur_likes     INTEGER DEFAULT 0,
    cur_comments  INTEGER DEFAULT 0,
    cur_shares    INTEGER DEFAULT 0,
    -- kết quả chấm gần nhất (cache để dashboard nhanh):
    outlier_score REAL DEFAULT 0,
    baseline      REAL DEFAULT 0,
    band          TEXT DEFAULT '',
    format_key    TEXT DEFAULT '',        -- khóa gom cụm (heuristic hoặc AI gán)
    format_label  TEXT DEFAULT '',        -- tên format người-đọc (AI đặt)
    format_source TEXT DEFAULT '',        -- text_pattern | ai_recipe | human
    format_confidence REAL DEFAULT 0,     -- độ tin cậy của nhãn tự động (0-1)
    FOREIGN KEY (channel_id) REFERENCES channels(id)
);
CREATE INDEX IF NOT EXISTS idx_videos_channel ON videos(channel_id);
CREATE INDEX IF NOT EXISTS idx_videos_score   ON videos(outlier_score DESC);
CREATE INDEX IF NOT EXISTS idx_videos_ctime   ON videos(create_time DESC);

CREATE TABLE IF NOT EXISTS snapshots (
    video_id   TEXT NOT NULL,
    ts         INTEGER NOT NULL,          -- Unix giây lúc thu thập
    views      INTEGER DEFAULT 0,
    likes      INTEGER DEFAULT 0,
    comments   INTEGER DEFAULT 0,
    shares     INTEGER DEFAULT 0,
    PRIMARY KEY (video_id, ts)
);
CREATE INDEX IF NOT EXISTS idx_snap_video ON snapshots(video_id, ts DESC);

CREATE TABLE IF NOT EXISTS ideas (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   INTEGER DEFAULT 0,
    market       TEXT DEFAULT '',
    niche        TEXT DEFAULT '',
    format_label TEXT DEFAULT '',
    format_key   TEXT DEFAULT '',
    hook         TEXT DEFAULT '',         -- hook ≤ 8 từ
    first_2s     TEXT DEFAULT '',         -- hình ảnh 2 giây đầu
    idea         TEXT DEFAULT '',         -- mô tả ý tưởng
    source_video TEXT DEFAULT '',         -- video outlier gốc
    ai_rank      INTEGER DEFAULT 0,       -- xếp hạng giữ chân do AI gán
    status       TEXT DEFAULT 'new',      -- new | queued | sent_kichban | done | rejected
    kichban_niche TEXT DEFAULT '',        -- niche_id đã map sang KICH BAN
    extra        TEXT DEFAULT ''          -- JSON tự do
);

CREATE TABLE IF NOT EXISTS formats (
    key          TEXT PRIMARY KEY,
    label        TEXT DEFAULT '',
    description  TEXT DEFAULT '',         -- quy luật của format (AI mô tả)
    recipe_json  TEXT DEFAULT '',         -- hook/arc/visual/payoff/originality do AI hoặc người xác nhận
    reusability  INTEGER DEFAULT 0,       -- 0-100 khả năng tái sử dụng (AI chấm)
    first_seen   INTEGER DEFAULT 0,
    last_seen    INTEGER DEFAULT 0,
    channel_count INTEGER DEFAULT 0,
    markets      TEXT DEFAULT ''
);

-- Derived media evidence only. Raw downloaded videos are temporary and deleted after extraction.
CREATE TABLE IF NOT EXISTS media_reviews (
    video_id          TEXT PRIMARY KEY,
    status            TEXT DEFAULT '',    -- queued | downloading | extracting | transcribing | ready | failed
    requested_at      INTEGER DEFAULT 0,
    updated_at        INTEGER DEFAULT 0,
    source_url        TEXT DEFAULT '',
    duration_s        REAL DEFAULT 0,
    frames_json       TEXT DEFAULT '',    -- [{asset, at_s}]
    contact_sheet     TEXT DEFAULT '',    -- asset filename, served from controlled review dir
    ocr_text          TEXT DEFAULT '',
    transcript        TEXT DEFAULT '',
    transcript_json   TEXT DEFAULT '',    -- [{start,end,text}] đồng bộ theo timeline
    transcript_note   TEXT DEFAULT '',
    review_prompt     TEXT DEFAULT '',
    blueprint_json    TEXT DEFAULT '',    -- kết quả multimodal đã kiểm tra schema
    blueprint_status  TEXT DEFAULT '',    -- draft | reviewed
    error             TEXT DEFAULT '',
    FOREIGN KEY (video_id) REFERENCES videos(id)
);
CREATE INDEX IF NOT EXISTS idx_media_reviews_status ON media_reviews(status, updated_at DESC);
"""


def _connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def get_conn() -> sqlite3.Connection:
    """Kết nối theo-thread (SQLite không chia sẻ connection giữa thread an toàn)."""
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = _connect()
        _local.conn = conn
    return conn


@contextmanager
def tx():
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.commit()


def _migrate(conn):
    """Thêm cột mới không phá dữ liệu cũ (SQLite thiếu ADD COLUMN IF NOT EXISTS)."""
    alters = [
        "ALTER TABLE videos ADD COLUMN is_ai INTEGER DEFAULT 0",
        "ALTER TABLE channels ADD COLUMN kind TEXT DEFAULT 'content'",   # content | seller
        "ALTER TABLE videos ADD COLUMN format_source TEXT DEFAULT ''",
        "ALTER TABLE videos ADD COLUMN format_confidence REAL DEFAULT 0",
        "ALTER TABLE formats ADD COLUMN recipe_json TEXT DEFAULT ''",
        "ALTER TABLE media_reviews ADD COLUMN transcript_json TEXT DEFAULT ''",
        "ALTER TABLE media_reviews ADD COLUMN blueprint_json TEXT DEFAULT ''",
        "ALTER TABLE media_reviews ADD COLUMN blueprint_status TEXT DEFAULT ''",
    ]
    for sql in alters:
        try:
            conn.execute(sql)
        except Exception:
            pass   # cột đã tồn tại


# ─────────────── Channels ───────────────

def upsert_channel(cid, platform, handle, market="", niche="", display_name="",
                   url="", note="", kind="content"):
    now = int(time.time())
    with tx() as c:
        c.execute("""
            INSERT INTO channels (id, platform, handle, display_name, market, niche, url, added_at, note, kind)
            VALUES (?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                market=excluded.market, niche=excluded.niche,
                display_name=CASE WHEN excluded.display_name<>'' THEN excluded.display_name ELSE channels.display_name END,
                url=CASE WHEN excluded.url<>'' THEN excluded.url ELSE channels.url END,
                note=excluded.note, kind=excluded.kind
        """, (cid, platform, handle, display_name, market, niche, url, now, note, kind))


def set_channel_active(cid, active):
    with tx() as c:
        c.execute("UPDATE channels SET active=? WHERE id=?", (1 if active else 0, cid))


def delete_channel(cid):
    with tx() as c:
        c.execute("DELETE FROM media_reviews WHERE video_id IN (SELECT id FROM videos WHERE channel_id=?)", (cid,))
        c.execute("DELETE FROM snapshots WHERE video_id IN (SELECT id FROM videos WHERE channel_id=?)", (cid,))
        c.execute("DELETE FROM videos WHERE channel_id=?", (cid,))
        c.execute("DELETE FROM channels WHERE id=?", (cid,))


def mark_collected(cid):
    with tx() as c:
        c.execute("UPDATE channels SET last_collect=? WHERE id=?", (int(time.time()), cid))


def list_channels(active_only=False, platform=None, market=None):
    q = "SELECT * FROM channels WHERE 1=1"
    args = []
    if active_only:
        q += " AND active=1"
    if platform:
        q += " AND platform=?"; args.append(platform)
    if market:
        q += " AND market=?"; args.append(market)
    q += " ORDER BY market, niche, handle"
    return [dict(r) for r in get_conn().execute(q, args)]


# ─────────────── Videos + snapshots ───────────────

def upsert_video(vid, channel_id, platform, fmt, title, url, create_time,
                 views, likes=0, comments=0, shares=0, duration_s=0,
                 hook="", cover_url=""):
    """Ghi/ cập nhật video + append 1 snapshot. Trả True nếu là video MỚI thấy lần đầu."""
    now = int(time.time())
    conn = get_conn()
    row = conn.execute("SELECT id FROM videos WHERE id=?", (vid,)).fetchone()
    is_new = row is None
    with tx() as c:
        if is_new:
            c.execute("""
                INSERT INTO videos (id, channel_id, platform, fmt, title, hook, cover_url, url,
                    duration_s, create_time, first_seen, last_seen,
                    cur_views, cur_likes, cur_comments, cur_shares)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (vid, channel_id, platform, fmt, title, hook, cover_url, url,
                  duration_s, create_time, now, now, views, likes, comments, shares))
        else:
            c.execute("""
                UPDATE videos SET last_seen=?, cur_views=?, cur_likes=?, cur_comments=?,
                    cur_shares=?, title=CASE WHEN ?<>'' THEN ? ELSE title END
                WHERE id=?
            """, (now, views, likes, comments, shares, title, title, vid))
        c.execute("""
            INSERT OR REPLACE INTO snapshots (video_id, ts, views, likes, comments, shares)
            VALUES (?,?,?,?,?,?)
        """, (vid, now, views, likes, comments, shares))
    return is_new


def get_channel_videos(channel_id, limit=200):
    rows = get_conn().execute(
        "SELECT * FROM videos WHERE channel_id=? ORDER BY create_time DESC LIMIT ?",
        (channel_id, limit)).fetchall()
    return [dict(r) for r in rows]


def update_video_score(vid, outlier_score, baseline, band, format_key=None, format_label="",
                       format_source="", format_confidence=0):
    """Cập nhật điểm và, nếu được truyền, thay thế nhãn format của video.

    ``format_key=None`` giữ nguyên nhãn đã có. ``format_key=''`` chủ động xóa nhãn
    text-pattern cũ khi video không còn khớp rule mới. Cách này tránh để các nhãn
    heuristic lỗi thời tồn tại mãi trong báo cáo chưng cất.
    """
    with tx() as c:
        sets = ["outlier_score=?", "baseline=?", "band=?"]
        args = [outlier_score, baseline, band]
        if format_key is not None:
            sets += ["format_key=?", "format_source=?", "format_confidence=?"]
            args += [format_key, format_source, float(format_confidence or 0)]
            if format_label:
                sets.append("format_label=?")
                args.append(format_label)
            elif format_source == "text_pattern":
                # heuristic không được phép mạo nhận là format AI/human đã mô tả.
                sets.append("format_label=''")
        args.append(vid)
        c.execute(f"UPDATE videos SET {', '.join(sets)} WHERE id=?", args)


def velocity_vph(video_id):
    """Tốc độ view (view/giờ) giữa 2 snapshot gần nhất; None nếu chưa đủ 2 mốc."""
    rows = get_conn().execute(
        "SELECT ts, views FROM snapshots WHERE video_id=? ORDER BY ts DESC LIMIT 2",
        (video_id,)).fetchall()
    if len(rows) < 2:
        return None
    (t1, v1), (t0, v0) = (rows[0]["ts"], rows[0]["views"]), (rows[1]["ts"], rows[1]["views"])
    dt = (t1 - t0) / 3600.0
    if dt <= 0:
        return None
    return max(0.0, (v1 - v0) / dt)


# ─────────────── Media review (derived evidence, not raw video storage) ───────────────

_MEDIA_REVIEW_COLUMNS = {
    "status", "requested_at", "updated_at", "source_url", "duration_s", "frames_json",
    "contact_sheet", "ocr_text", "transcript", "transcript_note", "review_prompt", "error",
    "transcript_json", "blueprint_json", "blueprint_status",
}


def update_media_review(video_id, **fields):
    """Tạo/cập nhật trạng thái phân tích media. Chỉ cho phép các cột đã định nghĩa."""
    fields = {k: v for k, v in fields.items() if k in _MEDIA_REVIEW_COLUMNS}
    now = int(time.time())
    fields.setdefault("updated_at", now)
    with tx() as c:
        c.execute("INSERT OR IGNORE INTO media_reviews (video_id, requested_at, updated_at) VALUES (?,?,?)",
                  (video_id, now, now))
        if fields:
            cols = list(fields)
            c.execute(f"UPDATE media_reviews SET {', '.join(k + '=?' for k in cols)} WHERE video_id=?",
                      [fields[k] for k in cols] + [video_id])


def get_media_review(video_id):
    row = get_conn().execute("SELECT * FROM media_reviews WHERE video_id=?", (video_id,)).fetchone()
    return dict(row) if row else None


def reviewed_blueprints(market=None, limit=80):
    """Blueprint đã được nhập lại sau multimodal review, kèm provenance video/kênh."""
    q = """SELECT mr.video_id, mr.blueprint_json, mr.duration_s, v.url, v.title,
                  v.outlier_score, v.channel_id, ch.display_name AS channel_name,
                  ch.market AS channel_market, ch.niche AS channel_niche
             FROM media_reviews mr
             JOIN videos v ON v.id=mr.video_id
             JOIN channels ch ON ch.id=v.channel_id
            WHERE mr.blueprint_status='reviewed' AND mr.blueprint_json<>''
              AND v.outlier_score>=3 AND v.outlier_score<20"""
    args = []
    if market:
        q += " AND ch.market=?"; args.append(market)
    q += " ORDER BY v.outlier_score DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in get_conn().execute(q, args)]


def get_video_for_media(video_id):
    """Video + ngữ cảnh kênh, chỉ dùng cho lần review do người dùng chọn."""
    row = get_conn().execute(
        """SELECT v.*, ch.display_name AS channel_name, ch.market AS channel_market,
                  ch.niche AS channel_niche, ch.handle AS channel_handle
           FROM videos v JOIN channels ch ON ch.id=v.channel_id WHERE v.id=?""",
        (video_id,)).fetchone()
    return dict(row) if row else None


def media_candidates(market=None, limit=80, min_score=3.0, include_extreme=False):
    """Shortlist video cho media review. Mặc định loại extreme khỏi hàng đợi tái sử dụng."""
    q = """SELECT v.*, ch.display_name AS channel_name, ch.handle AS channel_handle,
                  ch.market AS channel_market, ch.niche AS channel_niche, mr.status AS media_status,
                  mr.updated_at AS media_updated_at, mr.error AS media_error,
                  mr.contact_sheet AS media_contact_sheet
           FROM videos v JOIN channels ch ON v.channel_id=ch.id
           LEFT JOIN media_reviews mr ON mr.video_id=v.id
           WHERE v.outlier_score>=? AND v.url<>'' AND v.platform IN ('tiktok','youtube')"""
    args = [min_score]
    if not include_extreme:
        q += " AND v.outlier_score<?"; args.append(20.0)
    if market:
        q += " AND ch.market=?"; args.append(market)
    q += " ORDER BY CASE WHEN mr.status='ready' THEN 0 ELSE 1 END, v.outlier_score DESC LIMIT ?"
    args.append(limit)
    return [dict(r) for r in get_conn().execute(q, args)]


def top_outliers(limit=100, market=None, platform=None, min_score=3.0, bands=None):
    q = """SELECT v.*, c.display_name AS channel_name, c.market AS channel_market,
                  c.niche AS channel_niche
           FROM videos v JOIN channels c ON v.channel_id=c.id
           WHERE v.outlier_score >= ?"""
    args = [min_score]
    if market:
        q += " AND c.market=?"; args.append(market)
    if platform:
        q += " AND v.platform=?"; args.append(platform)
    if bands:
        q += " AND v.band IN (%s)" % ",".join("?" * len(bands)); args += list(bands)
    q += " ORDER BY v.outlier_score DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in get_conn().execute(q, args)]


def prune_old_snapshots(max_age_days=45):
    """Xóa snapshot cũ hơn ngưỡng (ToS-friendly: không giữ dữ liệu công khai quá lâu)."""
    cutoff = int(time.time()) - max_age_days * 86400
    with tx() as c:
        c.execute("DELETE FROM snapshots WHERE ts < ?", (cutoff,))


# ─────────────── Ideas ───────────────

def add_idea(market, niche, format_label, hook, first_2s, idea, source_video="",
             ai_rank=0, format_key="", extra=""):
    now = int(time.time())
    with tx() as c:
        cur = c.execute("""
            INSERT INTO ideas (created_at, market, niche, format_label, format_key,
                hook, first_2s, idea, source_video, ai_rank, extra)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (now, market, niche, format_label, format_key, hook, first_2s, idea,
              source_video, ai_rank, extra))
        return cur.lastrowid


def list_ideas(status=None, limit=200):
    q = "SELECT * FROM ideas WHERE 1=1"
    args = []
    if status:
        q += " AND status=?"; args.append(status)
    q += " ORDER BY created_at DESC, ai_rank DESC LIMIT ?"; args.append(limit)
    return [dict(r) for r in get_conn().execute(q, args)]


def update_idea_status(idea_id, status, kichban_niche=None):
    with tx() as c:
        if kichban_niche is not None:
            c.execute("UPDATE ideas SET status=?, kichban_niche=? WHERE id=?",
                      (status, kichban_niche, idea_id))
        else:
            c.execute("UPDATE ideas SET status=? WHERE id=?", (status, idea_id))


def get_idea(idea_id):
    r = get_conn().execute("SELECT * FROM ideas WHERE id=?", (idea_id,)).fetchone()
    return dict(r) if r else None


# ─────────────── Formats ───────────────

def upsert_format(key, label, description="", reusability=0, channel_count=0, markets="",
                  recipe_json=""):
    now = int(time.time())
    with tx() as c:
        c.execute("""
            INSERT INTO formats (key, label, description, recipe_json, reusability, first_seen, last_seen,
                channel_count, markets)
            VALUES (?,?,?,?,?,?,?,?,?)
            ON CONFLICT(key) DO UPDATE SET
                label=excluded.label, description=excluded.description,
                recipe_json=CASE WHEN excluded.recipe_json<>'' THEN excluded.recipe_json ELSE formats.recipe_json END,
                reusability=excluded.reusability, last_seen=excluded.last_seen,
                channel_count=excluded.channel_count, markets=excluded.markets
        """, (key, label, description, recipe_json, reusability, now, now, channel_count, markets))


def list_formats(limit=200):
    return [dict(r) for r in get_conn().execute(
        "SELECT * FROM formats ORDER BY channel_count DESC, reusability DESC LIMIT ?", (limit,))]


def stats_summary():
    c = get_conn()
    def one(q, *a):
        r = c.execute(q, a).fetchone()
        return r[0] if r else 0
    return {
        "channels": one("SELECT COUNT(*) FROM channels WHERE active=1"),
        "videos": one("SELECT COUNT(*) FROM videos"),
        "outliers": one("SELECT COUNT(*) FROM videos WHERE outlier_score>=3"),
        "strong": one("SELECT COUNT(*) FROM videos WHERE outlier_score>=10"),
        "ideas": one("SELECT COUNT(*) FROM ideas WHERE status='new'"),
        "formats": one("SELECT COUNT(*) FROM formats"),
    }
