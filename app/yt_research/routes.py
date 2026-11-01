# -*- coding: utf-8 -*-
"""Flask Blueprint — API endpoints cho YouTube Research module.

Tất cả route dưới prefix /api/ytresearch/. Đăng ký vào app bằng 1 dòng
register_blueprint(). Gỡ module = comment dòng đó, app không bị ảnh hưởng.
"""
from __future__ import annotations

import functools

from flask import Blueprint, request, jsonify, render_template

from . import db_yt, youtube_api, tiktok_crosscheck

yt_research_bp = Blueprint("yt_research", __name__, template_folder="../templates")


def _api(fn):
    @functools.wraps(fn)
    def wrap(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)}), 500
    return wrap


# ─────────────── Page ───────────────

@yt_research_bp.route("/ytresearch")
def page():
    return render_template("yt_research.html")


# ─────────────── Search ───────────────

@yt_research_bp.route("/api/ytresearch/search")
@_api
def search():
    """Tìm kênh YouTube theo keyword.

    ?q=cooking&niche=food&max=20&save=1
    save=1 → tự động lưu vào DB sau khi search.
    """
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"ok": False, "error": "Thiếu từ khóa search (q)"}), 400
    niche = request.args.get("niche", "")
    max_ch = int(request.args.get("max", 20))
    auto_save = request.args.get("save", "1") == "1"
    videos_per = int(request.args.get("videos_per", 15))
    max_subs = int(request.args.get("max_subs", 0))
    min_subs = int(request.args.get("min_subs", 0))
    min_videos = int(request.args.get("min_videos", 0))

    result = youtube_api.search_and_analyze(q, niche=niche, max_channels=max_ch,
                                            videos_per_channel=videos_per,
                                            max_subs=max_subs, min_subs=min_subs,
                                            min_videos=min_videos)
    if not result.get("ok"):
        return jsonify(result), 400

    # Lưu vào DB nếu auto_save
    if auto_save:
        for ch in result.get("channels", []):
            db_yt.upsert_channel(
                ch["id"], title=ch.get("title", ""), handle=ch.get("handle", ""),
                description=ch.get("description", ""), thumbnail_url=ch.get("thumbnail_url", ""),
                subscriber_count=ch.get("subscriber_count", 0),
                view_count=ch.get("view_count", 0),
                video_count=ch.get("video_count", 0),
                avg_views=ch.get("avg_views", 0),
                search_query=q, niche=niche,
            )
            # Lưu top videos
            for vid in ch.get("top_videos", []):
                if vid.get("id"):
                    db_yt.upsert_video(
                        vid["id"], ch["id"], title=vid.get("title", ""),
                        description=vid.get("description", "")[:500],
                        thumbnail_url=vid.get("thumbnail_url", ""),
                        view_count=vid.get("view_count", 0),
                        like_count=vid.get("like_count", 0),
                        comment_count=vid.get("comment_count", 0),
                        duration_s=vid.get("duration_s", 0),
                        published_at=vid.get("published_at", ""),
                    )
        db_yt.log_search(q, niche=niche, results=len(result.get("channels", [])))

    return jsonify(result)


# ─────────────── Channels CRUD ───────────────

@yt_research_bp.route("/api/ytresearch/channels")
@_api
def list_channels():
    niche = request.args.get("niche") or None
    order = request.args.get("order", "tiktok_reuse_score DESC")
    channels = db_yt.list_channels(niche=niche, order_by=order)
    return jsonify({"ok": True, "channels": channels, "stats": db_yt.stats()})


@yt_research_bp.route("/api/ytresearch/channels", methods=["POST"])
@_api
def add_channel():
    """Thêm kênh YouTube thủ công bằng channel ID hoặc URL."""
    d = request.get_json(force=True) or {}
    channel_id = (d.get("channel_id") or "").strip()
    url = (d.get("url") or "").strip()

    # Parse channel ID from URL nếu cần
    if not channel_id and url:
        import re
        # youtube.com/channel/UCxxx
        m = re.search(r"youtube\.com/channel/(UC[\w-]+)", url)
        if m:
            channel_id = m.group(1)
        # youtube.com/@handle → cần search
        m2 = re.search(r"youtube\.com/@([\w.-]+)", url)
        if m2 and not channel_id:
            # Search để tìm channel ID
            results = youtube_api.search_channels(f"@{m2.group(1)}", max_results=5)
            if results:
                channel_id = results[0]["id"]

    if not channel_id:
        return jsonify({"ok": False, "error": "Thiếu channel ID hoặc URL YouTube"}), 400

    # Lấy stats
    stats = youtube_api.get_channel_stats(channel_id)
    if channel_id not in stats:
        return jsonify({"ok": False, "error": f"Không tìm thấy kênh {channel_id}"}), 404

    ch = stats[channel_id]
    db_yt.upsert_channel(
        ch["id"], title=ch["title"], handle=ch.get("handle", ""),
        description=ch.get("description", ""), thumbnail_url=ch.get("thumbnail_url", ""),
        subscriber_count=ch.get("subscriber_count", 0),
        view_count=ch.get("view_count", 0),
        video_count=ch.get("video_count", 0),
        niche=d.get("niche", ""),
    )

    # Lấy top videos
    try:
        videos = youtube_api.get_channel_videos(channel_id, max_results=20)
        for vid in videos:
            db_yt.upsert_video(
                vid["id"], channel_id, title=vid.get("title", ""),
                description=vid.get("description", "")[:500],
                thumbnail_url=vid.get("thumbnail_url", ""),
                view_count=vid.get("view_count", 0),
                like_count=vid.get("like_count", 0),
                comment_count=vid.get("comment_count", 0),
                duration_s=vid.get("duration_s", 0),
                published_at=vid.get("published_at", ""),
            )
        metrics = youtube_api.compute_channel_metrics(videos)
        db_yt.upsert_channel(channel_id, avg_views=metrics.get("avg_views", 0))
    except Exception:
        pass

    return jsonify({"ok": True, "channel": ch})


@yt_research_bp.route("/api/ytresearch/channel/<channel_id>")
@_api
def channel_detail(channel_id):
    ch = db_yt.get_channel(channel_id)
    if not ch:
        return jsonify({"ok": False, "error": "Không tìm thấy kênh"}), 404
    videos = db_yt.get_channel_videos(channel_id, limit=30)
    crosscheck = db_yt.get_crosscheck_results(channel_id)
    accounts = db_yt.get_unique_tiktok_accounts(channel_id)
    return jsonify({"ok": True, "channel": ch, "videos": videos,
                    "crosscheck": crosscheck, "tiktok_accounts": accounts})


@yt_research_bp.route("/api/ytresearch/channel/<channel_id>", methods=["DELETE"])
@_api
def delete_channel(channel_id):
    db_yt.delete_channel(channel_id)
    return jsonify({"ok": True})


@yt_research_bp.route("/api/ytresearch/channels/batch-delete", methods=["POST"])
@_api
def batch_delete_channels():
    """Xóa nhiều kênh cùng lúc."""
    d = request.get_json(force=True) or {}
    ids = d.get("channel_ids", [])
    if not ids:
        return jsonify({"ok": False, "error": "Không có kênh nào để xóa"}), 400
    count = 0
    for cid in ids:
        db_yt.delete_channel(cid)
        count += 1
    return jsonify({"ok": True, "deleted": count})


# ─────────────── Cross-check ───────────────

@yt_research_bp.route("/api/ytresearch/crosscheck/<channel_id>", methods=["POST"])
@_api
def crosscheck(channel_id):
    """Chạy cross-check 1 kênh YouTube → TikTok (foreground, blocking)."""
    chrome = None
    try:
        from ..pipeline import get_chrome
        chrome = get_chrome()
    except Exception:
        pass
    result = tiktok_crosscheck.crosscheck_channel(channel_id, chrome_manager=chrome)
    return jsonify(result), (200 if result.get("ok") else 400)


@yt_research_bp.route("/api/ytresearch/crosscheck/batch", methods=["POST"])
@_api
def crosscheck_batch():
    """Chạy cross-check nhiều kênh (background thread)."""
    d = request.get_json(force=True) or {}
    channel_ids = d.get("channel_ids", [])
    if not channel_ids:
        # Cross-check tất cả kênh chưa check
        all_ch = db_yt.list_channels()
        channel_ids = [ch["id"] for ch in all_ch if not ch.get("tiktok_checked")]
    if not channel_ids:
        return jsonify({"ok": False, "error": "Không có kênh nào cần cross-check"}), 400

    chrome = None
    try:
        from ..pipeline import get_chrome
        chrome = get_chrome()
    except Exception:
        pass
    result = tiktok_crosscheck.crosscheck_batch(channel_ids, chrome_manager=chrome)
    return jsonify(result), (200 if result.get("ok") else 409)


@yt_research_bp.route("/api/ytresearch/crosscheck/status")
@_api
def crosscheck_status():
    s = dict(tiktok_crosscheck.STATE)
    s["log"] = s["log"][-60:]
    return jsonify({"ok": True, "state": s})


@yt_research_bp.route("/api/ytresearch/crosscheck/<channel_id>/results")
@_api
def crosscheck_results(channel_id):
    results = db_yt.get_crosscheck_results(channel_id)
    accounts = db_yt.get_unique_tiktok_accounts(channel_id)
    return jsonify({"ok": True, "results": results, "accounts": accounts,
                    "total": len(results), "unique_accounts": len(accounts)})


# ─────────────── Results summary ───────────────

@yt_research_bp.route("/api/ytresearch/results")
@_api
def results_summary():
    """Bảng tổng hợp tất cả kênh + reuse status, đã sắp xếp."""
    channels = db_yt.list_channels(order_by="tiktok_reuse_score DESC")
    return jsonify({"ok": True, "channels": channels, "stats": db_yt.stats()})


# ─────────────── Search history ───────────────

@yt_research_bp.route("/api/ytresearch/searches")
@_api
def search_history():
    return jsonify({"ok": True, "searches": db_yt.recent_searches(limit=30)})


# ─────────────── Gemini AI Chat ───────────────

@yt_research_bp.route("/api/ytresearch/chat", methods=["POST"])
@_api
def gemini_chat():
    """Chat trực tiếp với Gemini — gửi lịch sử hội thoại, nhận reply + keywords."""
    from . import gemini_chat as gc
    d = request.get_json(force=True) or {}
    messages = d.get("messages", [])
    if not messages:
        return jsonify({"ok": False, "error": "Thiếu nội dung chat"}), 400

    # Build context từ dữ liệu đã lưu
    channels = db_yt.list_channels()
    niches = list({ch["niche"] for ch in channels if ch.get("niche")})
    searches = db_yt.recent_searches(limit=10)
    context = {
        "total": len(channels),
        "niches": niches[:10],
        "recent_searches": [s["query"] for s in searches],
    }

    result = gc.chat(messages, channel_context=context)
    return jsonify(result), (200 if result.get("ok") else 400)


@yt_research_bp.route("/api/ytresearch/suggest-keywords", methods=["POST"])
@_api
def suggest_keywords():
    """Gợi ý keywords từ mô tả lĩnh vực."""
    from . import gemini_chat as gc
    d = request.get_json(force=True) or {}
    desc = (d.get("description") or "").strip()
    if not desc:
        return jsonify({"ok": False, "error": "Thiếu mô tả lĩnh vực"}), 400
    result = gc.suggest_keywords(desc, num=int(d.get("num", 10)))
    return jsonify(result), (200 if result.get("ok") else 400)


@yt_research_bp.route("/api/ytresearch/analyze-channels", methods=["POST"])
@_api
def analyze_channels():
    """Phân tích link kênh YouTube → gợi ý niche + keywords."""
    from . import gemini_chat as gc
    d = request.get_json(force=True) or {}
    urls = d.get("urls", [])
    if not urls:
        return jsonify({"ok": False, "error": "Thiếu link kênh YouTube"}), 400
    result = gc.analyze_channels(urls)
    return jsonify(result), (200 if result.get("ok") else 400)

