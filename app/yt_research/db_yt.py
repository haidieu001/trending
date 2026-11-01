# -*- coding: utf-8 -*-
"""SQLite tables riêng cho YouTube Research — prefix ytres_*.

Dùng cùng DB file (trending.db) nhưng bảng tách biệt. Khi gỡ module chỉ cần:
  DROP TABLE IF EXISTS ytres_crosscheck;
  DROP TABLE IF EXISTS ytres_videos;
  DROP TABLE IF EXISTS ytres_channels;
  DROP TABLE IF EXISTS ytres_searches;
"""
from __future__ import annotations

import sqlite3
import time
import threading

from .. import config

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS ytres_channels (
    id                 TEXT PRIMARY KEY,     -- YouTube channel ID (UCxxx)
    title              TEXT DEFAULT '',
    handle             TEXT DEFAULT '',      -- @handle
    description        TEXT DEFAULT '',
    thumbnail_url      TEXT DEFAULT '',
    subscriber_count   INTEGER DEFAULT 0,
    view_count         INTEGER DEFAULT 0,
    video_count        INTEGER DEFAULT 0,
    avg_views          INTEGER DEFAULT 0,
    search_query       TEXT DEFAULT '',      -- keyword dùng để tìm
    niche              TEXT DEFAULT '',
    added_at           INTEGER DEFAULT 0,
    updated_at         INTEGER DEFAULT 0,
    -- Cross-check (denormalize):
    tiktok_checked     INTEGER DEFAULT 0,
    tiktok_check_at    INTEGER DEFAULT 0,
    tiktok_accounts    INTEGER DEFAULT 0,
    tiktok_reuse_score REAL DEFAULT 0,
    note               TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS ytres_videos (
    id            TEXT PRIMARY KEY,
    channel_id    TEXT NOT NULL,
    title         TEXT DEFAULT '',
    description   TEXT DEFAULT '',
    thumbnail_url TEXT DEFAULT '',
    view_count    INTEGER DEFAULT 0,
    like_count    INTEGER DEFAULT 0,
    comment_count INTEGER DEFAULT 0,
    duration_s    INTEGER DEFAULT 0,
    published_at  TEXT DEFAULT '',
    added_at      INTEGER DEFAULT 0,
    FOREIGN KEY (channel_id) REFERENCES ytres_channels(id)
);
CREATE INDEX IF NOT EXISTS idx_ytres_vid_ch ON ytres_videos(channel_id);

CREATE TABLE IF NOT EXISTS ytres_crosscheck (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    yt_channel_id   TEXT NOT NULL,
    search_query    TEXT DEFAULT '',
    query_type      TEXT DEFAULT '',     -- channel_name | handle | hashtag | video_title
    tiktok_handle   TEXT DEFAULT '',
    tiktok_nickname TEXT DEFAULT '',
    tiktok_video_id TEXT DEFAULT '',
    tiktok_desc     TEXT DEFAULT '',
    tiktok_views    INTEGER DEFAULT 0,
    confidence      REAL DEFAULT 0,
    matched_at      INTEGER DEFAULT 0,
    FOREIGN KEY (yt_channel_id) REFERENCES ytres_channels(id)
);
CREATE INDEX IF NOT EXISTS idx_ytres_cc_channel ON ytres_crosscheck(yt_channel_id);
CREATE INDEX IF NOT EXISTS idx_ytres_cc_tiktok  ON ytres_crosscheck(tiktok_handle);

CREATE TABLE IF NOT EXISTS ytres_searches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    query       TEXT NOT NULL,
    niche       TEXT DEFAULT '',
    results     INTEGER DEFAULT 0,
    searched_at INTEGER DEFAULT 0
);
"""


def _connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def get_conn() -> sqlite3.Connection:
    conn = getattr(_local, "ytres_conn", None)
    if conn is None:
        conn = _connect()
        _local.ytres_conn = conn
    return conn


def init_tables():
    """Tạo bảng ytres_* nếu chưa có. Gọi khi register blueprint."""
    conn = get_conn()
    conn.executescript(SCHEMA)
    conn.commit()


# ─────────────── Channels ───────────────

def upsert_channel(channel_id, title="", handle="", description="", thumbnail_url="",
                   subscriber_count=0, view_count=0, video_count=0, avg_views=0,
                   search_query="", niche="", note=""):
    now = int(time.time())
    conn = get_conn()
    conn.execute("""
        INSERT INTO ytres_channels (id, title, handle, description, thumbnail_url,
            subscriber_count, view_count, video_count, avg_views,
            search_query, niche, added_at, updated_at, note)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
            title=CASE WHEN excluded.title<>'' THEN excluded.title ELSE ytres_channels.title END,
            handle=CASE WHEN excluded.handle<>'' THEN excluded.handle ELSE ytres_channels.handle END,
            description=CASE WHEN excluded.description<>'' THEN excluded.description ELSE ytres_channels.description END,
            thumbnail_url=CASE WHEN excluded.thumbnail_url<>'' THEN excluded.thumbnail_url ELSE ytres_channels.thumbnail_url END,
            subscriber_count=excluded.subscriber_count,
            view_count=excluded.view_count,
            video_count=excluded.video_count,
            avg_views=CASE WHEN excluded.avg_views>0 THEN excluded.avg_views ELSE ytres_channels.avg_views END,
            niche=CASE WHEN excluded.niche<>'' THEN excluded.niche ELSE ytres_channels.niche END,
            updated_at=excluded.updated_at
    """, (channel_id, title, handle, description, thumbnail_url,
          subscriber_count, view_count, video_count, avg_views,
          search_query, niche, now, now, note))
    conn.commit()


def list_channels(niche=None, order_by="tiktok_reuse_score DESC"):
    q = "SELECT * FROM ytres_channels WHERE 1=1"
    args = []
    if niche:
        q += " AND niche=?"; args.append(niche)
    # whitelist safe order columns
    safe_orders = {
        "tiktok_reuse_score DESC": "tiktok_reuse_score DESC",
        "subscriber_count DESC": "subscriber_count DESC",
        "view_count DESC": "view_count DESC",
        "avg_views DESC": "avg_views DESC",
        "added_at DESC": "added_at DESC",
    }
    q += " ORDER BY " + safe_orders.get(order_by, "tiktok_reuse_score DESC")
    return [dict(r) for r in get_conn().execute(q, args)]


def get_channel(channel_id):
    row = get_conn().execute("SELECT * FROM ytres_channels WHERE id=?", (channel_id,)).fetchone()
    return dict(row) if row else None


def delete_channel(channel_id):
    conn = get_conn()
    conn.execute("DELETE FROM ytres_crosscheck WHERE yt_channel_id=?", (channel_id,))
    conn.execute("DELETE FROM ytres_videos WHERE channel_id=?", (channel_id,))
    conn.execute("DELETE FROM ytres_channels WHERE id=?", (channel_id,))
    conn.commit()


def update_crosscheck_summary(channel_id, accounts, reuse_score):
    """Cập nhật kết quả cross-check tổng hợp vào bảng channels (denormalize)."""
    now = int(time.time())
    conn = get_conn()
    conn.execute("""
        UPDATE ytres_channels SET
            tiktok_checked=1, tiktok_check_at=?, tiktok_accounts=?, tiktok_reuse_score=?
        WHERE id=?
    """, (now, accounts, reuse_score, channel_id))
    conn.commit()


# ─────────────── Videos ───────────────

def upsert_video(video_id, channel_id, title="", description="", thumbnail_url="",
                 view_count=0, like_count=0, comment_count=0, duration_s=0,
                 published_at=""):
    now = int(time.time())
    conn = get_conn()
    conn.execute("""
        INSERT INTO ytres_videos (id, channel_id, title, description, thumbnail_url,
            view_count, like_count, comment_count, duration_s, published_at, added_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title, view_count=excluded.view_count,
            like_count=excluded.like_count, comment_count=excluded.comment_count
    """, (video_id, channel_id, title, description, thumbnail_url,
          view_count, like_count, comment_count, duration_s, published_at, now))
    conn.commit()


def get_channel_videos(channel_id, limit=50):
    return [dict(r) for r in get_conn().execute(
        "SELECT * FROM ytres_videos WHERE channel_id=? ORDER BY view_count DESC LIMIT ?",
        (channel_id, limit))]


# ─────────────── Crosscheck ───────────────

def add_crosscheck(yt_channel_id, search_query, query_type, tiktok_handle,
                   tiktok_nickname="", tiktok_video_id="", tiktok_desc="",
                   tiktok_views=0, confidence=0.0):
    now = int(time.time())
    conn = get_conn()
    # khử trùng: không lưu cùng (yt_channel, tiktok_video) 2 lần
    exists = conn.execute(
        "SELECT id FROM ytres_crosscheck WHERE yt_channel_id=? AND tiktok_video_id=?",
        (yt_channel_id, tiktok_video_id)).fetchone()
    if exists:
        return exists[0]
    cur = conn.execute("""
        INSERT INTO ytres_crosscheck (yt_channel_id, search_query, query_type,
            tiktok_handle, tiktok_nickname, tiktok_video_id, tiktok_desc,
            tiktok_views, confidence, matched_at)
        VALUES (?,?,?,?,?,?,?,?,?,?)
    """, (yt_channel_id, search_query, query_type, tiktok_handle, tiktok_nickname,
          tiktok_video_id, tiktok_desc, tiktok_views, confidence, now))
    conn.commit()
    return cur.lastrowid


def get_crosscheck_results(yt_channel_id):
    return [dict(r) for r in get_conn().execute(
        "SELECT * FROM ytres_crosscheck WHERE yt_channel_id=? ORDER BY confidence DESC, tiktok_views DESC",
        (yt_channel_id,))]


def get_unique_tiktok_accounts(yt_channel_id):
    """Đếm unique TikTok accounts đã tái sử dụng nội dung từ kênh YouTube."""
    rows = get_conn().execute(
        "SELECT DISTINCT tiktok_handle FROM ytres_crosscheck WHERE yt_channel_id=? AND tiktok_handle<>''",
        (yt_channel_id,)).fetchall()
    return [r[0] for r in rows]


def clear_crosscheck(yt_channel_id):
    """Xóa kết quả cross-check cũ trước khi chạy lại."""
    conn = get_conn()
    conn.execute("DELETE FROM ytres_crosscheck WHERE yt_channel_id=?", (yt_channel_id,))
    conn.commit()


# ─────────────── Search history ───────────────

def log_search(query, niche="", results=0):
    now = int(time.time())
    conn = get_conn()
    conn.execute("INSERT INTO ytres_searches (query, niche, results, searched_at) VALUES (?,?,?,?)",
                 (query, niche, results, now))
    conn.commit()


def recent_searches(limit=20):
    return [dict(r) for r in get_conn().execute(
        "SELECT * FROM ytres_searches ORDER BY searched_at DESC LIMIT ?", (limit,))]


# ─────────────── Stats ───────────────

def stats():
    c = get_conn()
    def one(q):
        r = c.execute(q).fetchone()
        return r[0] if r else 0
    return {
        "channels": one("SELECT COUNT(*) FROM ytres_channels"),
        "videos": one("SELECT COUNT(*) FROM ytres_videos"),
        "checked": one("SELECT COUNT(*) FROM ytres_channels WHERE tiktok_checked=1"),
        "with_reuse": one("SELECT COUNT(*) FROM ytres_channels WHERE tiktok_accounts>0"),
        "total_tiktok_accounts": one("SELECT COUNT(DISTINCT tiktok_handle) FROM ytres_crosscheck WHERE tiktok_handle<>''"),
    }
