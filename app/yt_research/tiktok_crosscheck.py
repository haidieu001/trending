# -*- coding: utf-8 -*-
"""TikTok cross-check — tìm dấu hiệu video YouTube bị tái sử dụng trên TikTok.

Logic heuristic: search TikTok theo tên kênh YouTube, handle, hashtag, tiêu đề
video nổi bật → gom kết quả theo TikTok author → đếm unique accounts.

Xem LOGIC.md §5 để hiểu chi tiết chiến lược search và confidence levels.
"""
from __future__ import annotations

import re
import time
import math
import threading
import unicodedata

from . import db_yt
from ..collectors.tiktok_search import TikTokSearchCollector, parse_search_bodies, node_author

# Trạng thái cross-check (chạy background)
STATE = {
    "running": False,
    "phase": "",
    "current": "",
    "done": 0,
    "total": 0,
    "log": [],
}


def _log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    STATE["log"].append(line)
    if len(STATE["log"]) > 200:
        STATE["log"] = STATE["log"][-200:]
    print(line, flush=True)


def _normalize(text):
    """Chuẩn hóa text: lowercase, bỏ dấu, bỏ ký tự đặc biệt."""
    text = (text or "").lower().strip()
    # NFD decompose → bỏ combining marks → NFC
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(c for c in nfkd if not unicodedata.combining(c))
    return ascii_text


def _make_hashtag(name):
    """Chuyển tên kênh thành dạng hashtag: bỏ space, ký tự đặc biệt."""
    clean = re.sub(r"[^a-zA-Z0-9\u00C0-\u024F\u1E00-\u1EFF]", "", name.replace(" ", ""))
    return f"#{clean.lower()}" if clean else ""


def _num(v):
    try:
        return int(v)
    except Exception:
        return 0


# ─────────────── Build search queries ───────────────

def build_search_queries(channel):
    """Tạo danh sách query để search trên TikTok, từ thông tin kênh YouTube.

    Trả list tuple (query, query_type, confidence_base).
    """
    queries = []
    title = (channel.get("title") or "").strip()
    handle = (channel.get("handle") or "").strip().lstrip("@")

    # 1. Tên kênh YouTube (confidence cao nhất)
    if title and len(title) >= 3:
        queries.append((title, "channel_name", 0.85))

    # 2. YouTube handle
    if handle and len(handle) >= 3:
        queries.append((f"@{handle}", "handle", 0.80))

    # 3. Hashtag từ tên kênh
    hashtag = _make_hashtag(title)
    if hashtag and len(hashtag) > 3:
        queries.append((hashtag, "hashtag", 0.70))

    # 4. Tiêu đề video hot nhất (lấy 5-8 từ đầu)
    top_videos = channel.get("top_videos") or []
    for vid in top_videos[:2]:  # chỉ lấy top 2 video
        vid_title = (vid.get("title") or "").strip()
        if not vid_title:
            continue
        words = vid_title.split()[:7]
        if len(words) >= 4:
            queries.append((" ".join(words), "video_title", 0.50))

    return queries


# ─────────────── Match logic ───────────────

def check_match(tiktok_node, yt_channel, query_type):
    """Kiểm tra 1 video TikTok có match với kênh YouTube không.

    Trả (is_match, confidence, evidence_text).
    """
    desc = (tiktok_node.get("desc") or "").lower()
    yt_name_lower = _normalize(yt_channel.get("title", ""))
    yt_handle_lower = (yt_channel.get("handle", "") or "").lower().lstrip("@")

    evidence = []
    confidence = 0.0

    # Check 1: Tên kênh YouTube xuất hiện trong desc TikTok
    if yt_name_lower and len(yt_name_lower) >= 3 and yt_name_lower in _normalize(desc):
        evidence.append(f"tên kênh '{yt_channel['title']}' trong desc")
        confidence = max(confidence, 0.85)

    # Check 2: Handle YouTube trong desc
    if yt_handle_lower and len(yt_handle_lower) >= 3:
        if yt_handle_lower in desc or f"@{yt_handle_lower}" in desc:
            evidence.append(f"handle @{yt_handle_lower} trong desc")
            confidence = max(confidence, 0.80)

    # Check 3: Hashtag trùng
    hashtag = _make_hashtag(yt_channel.get("title", ""))
    if hashtag and hashtag in desc:
        evidence.append(f"hashtag {hashtag} trong desc")
        confidence = max(confidence, 0.70)

    # Check 4: Keyword "youtube", "nguồn", "credit" → boost nếu cùng match khác
    yt_keywords = ["youtube", "nguồn youtube", "credit", "source:", "yt:", "nguồn yt"]
    has_yt_ref = any(k in desc for k in yt_keywords)
    if has_yt_ref and confidence > 0:
        confidence = min(confidence + 0.10, 0.95)
        evidence.append("có keyword youtube/credit")

    # Nếu query_type là channel_name/handle và TikTok trả về kết quả → cũng là dấu hiệu
    if not evidence and query_type in ("channel_name", "handle"):
        # Search TikTok bằng tên kênh mà có kết quả → weak signal
        confidence = 0.35
        evidence.append(f"kết quả search '{query_type}'")

    return bool(evidence), confidence, "; ".join(evidence)


# ─────────────── Cross-check runner ───────────────

def crosscheck_channel(yt_channel_id, chrome_manager=None, log_fn=None):
    """Chạy cross-check 1 kênh YouTube → TikTok.

    Trả {ok, accounts, matches, reuse_score}.
    """
    log = log_fn or _log
    channel = db_yt.get_channel(yt_channel_id)
    if not channel:
        return {"ok": False, "error": "Không tìm thấy kênh YouTube"}

    # Lấy top videos để build queries
    videos = db_yt.get_channel_videos(yt_channel_id, limit=10)
    channel["top_videos"] = videos

    queries = build_search_queries(channel)
    if not queries:
        return {"ok": False, "error": "Không đủ thông tin để tạo query search TikTok"}

    # Clear kết quả cũ
    db_yt.clear_crosscheck(yt_channel_id)

    # Dùng Chrome CDP search TikTok
    if chrome_manager is None:
        from ..collectors.chrome_cdp import ChromeManager
        chrome_manager = ChromeManager()

    collector = TikTokSearchCollector(chrome_manager, log=log)
    try:
        chrome_manager.ensure_started(log)
    except Exception as e:
        return {"ok": False, "error": f"Chrome: {e}"}

    total_matches = 0
    all_accounts = set()

    for query, query_type, base_conf in queries:
        log(f"  🔎 TikTok search: '{query}' ({query_type})")
        try:
            nodes = collector._search_one(query, max_scroll=3, scroll_delay=2.0)
        except Exception as e:
            log(f"    ✗ lỗi search: {e}")
            continue

        log(f"    → {len(nodes)} video TikTok")
        for node in nodes:
            handle, nick = node_author(node)
            if not handle:
                continue
            is_match, confidence, evidence = check_match(node, channel, query_type)

            # Lưu tất cả kết quả (kể cả weak signal), nhưng chỉ count match
            if confidence >= 0.30:  # threshold tối thiểu
                vid_id = str(node.get("id", ""))
                st = node.get("stats") or {}
                views = _num(st.get("playCount") or st.get("play_count"))
                db_yt.add_crosscheck(
                    yt_channel_id=yt_channel_id,
                    search_query=query,
                    query_type=query_type,
                    tiktok_handle=handle,
                    tiktok_nickname=nick,
                    tiktok_video_id=vid_id,
                    tiktok_desc=(node.get("desc") or "")[:500],
                    tiktok_views=views,
                    confidence=confidence,
                )
                if confidence >= 0.50:
                    total_matches += 1
                    all_accounts.add(handle)

        time.sleep(2.5)  # rate limit giữa các query

    # Tính reuse_score
    unique_accounts = len(all_accounts)
    results = db_yt.get_crosscheck_results(yt_channel_id)
    sum_confidence = sum(r["confidence"] for r in results if r["confidence"] >= 0.50)
    reuse_score = round(sum_confidence * math.log2(unique_accounts + 1), 2) if unique_accounts > 0 else 0

    # Cập nhật summary vào bảng channels
    db_yt.update_crosscheck_summary(yt_channel_id, unique_accounts, reuse_score)

    log(f"  ✅ {total_matches} matches, {unique_accounts} TK TikTok, score={reuse_score}")
    return {
        "ok": True,
        "accounts": unique_accounts,
        "matches": total_matches,
        "reuse_score": reuse_score,
    }


def crosscheck_batch(channel_ids, chrome_manager=None):
    """Chạy cross-check cho nhiều kênh YouTube (background thread).

    Cập nhật STATE để UI theo dõi progress.
    """
    if STATE["running"]:
        return {"ok": False, "error": "Đang cross-check rồi"}

    def worker():
        STATE.update(running=True, phase="crosscheck", done=0, total=len(channel_ids), log=[])
        _log(f"▶ Cross-check {len(channel_ids)} kênh YouTube → TikTok…")

        chrome = chrome_manager
        if chrome is None:
            from ..collectors.chrome_cdp import ChromeManager
            chrome = ChromeManager()

        for cid in channel_ids:
            ch = db_yt.get_channel(cid)
            STATE["current"] = ch.get("title", cid) if ch else cid
            try:
                crosscheck_channel(cid, chrome_manager=chrome, log_fn=_log)
            except Exception as e:
                _log(f"  ✗ {cid}: {e}")
            STATE["done"] += 1
            time.sleep(1.0)

        STATE.update(running=False, phase="done", current="")
        _log(f"■ Cross-check xong {len(channel_ids)} kênh.")

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "total": len(channel_ids)}
