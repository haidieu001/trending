# -*- coding: utf-8 -*-
"""Flask server — dashboard + API cho Trend Radar.

Chạy local (127.0.0.1) và từ xa (0.0.0.0) qua waitress. Có khóa truy cập tùy chọn:
đặt access_token trong data/settings.json → mọi request phải kèm ?token= hoặc header
X-Trend-Token (áp dụng khi bind ra ngoài).
"""
from __future__ import annotations

import os
import time
import functools

from flask import Flask, request, jsonify, render_template, Response, send_file

from . import db, config, pipeline, integrations

app = Flask(__name__, template_folder="templates", static_folder="static")


def _require_token():
    """Chặn truy cập nếu đã đặt access_token và request không kèm token đúng."""
    token = config.load_settings().get("access_token", "") or config.ACCESS_TOKEN
    if not token:
        return None
    given = request.args.get("token") or request.headers.get("X-Trend-Token") or \
        request.cookies.get("trend_token")
    if given == token:
        return None
    return jsonify({"ok": False, "error": "unauthorized"}), 401


@app.before_request
def _auth():
    # preflight CORS luôn cho qua
    if request.method == "OPTIONS":
        return ("", 204)
    # cho phép trang login & static không cần token; các API cần
    if request.path.startswith("/static/"):
        return None
    r = _require_token()
    return r


@app.after_request
def _cors(resp):
    """CORS cho phép Electron/React (origin khác) gọi API. An toàn vì server chỉ nghe local
    và có thể bật token; ta chỉ mở cho origin localhost/file."""
    origin = request.headers.get("Origin", "")
    if origin.startswith("http://localhost") or origin.startswith("http://127.0.0.1") \
            or origin == "file://" or origin.startswith("app://"):
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Trend-Token"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
    return resp


def api(fn):
    @functools.wraps(fn)
    def wrap(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)}), 500
    return wrap


# ─────────────── Trang chính ───────────────

@app.route("/")
def index():
    return render_template("index.html", version="0.1.0")


# ─────────────── Watchlist ───────────────

@app.route("/api/channels")
@api
def get_channels():
    return jsonify({"ok": True, "channels": db.list_channels(
        platform=request.args.get("platform"), market=request.args.get("market"))})


@app.route("/api/channels", methods=["POST"])
@api
def add_channel():
    d = request.get_json(force=True)
    handle = (d.get("handle") or "").strip()
    platform = d.get("platform", "tiktok")
    if not handle:
        return jsonify({"ok": False, "error": "thiếu handle"}), 400
    if platform == "tiktok" and not handle.startswith("@"):
        handle = "@" + handle.lstrip("@")
    cid = f"{platform}:{handle}"
    url = f"https://www.tiktok.com/{handle}" if platform == "tiktok" else d.get("url", "")
    db.upsert_channel(cid, platform, handle, market=d.get("market", ""),
                      niche=d.get("niche", ""), display_name=d.get("display_name", ""),
                      url=url, note=d.get("note", ""))
    return jsonify({"ok": True, "id": cid})


@app.route("/api/channels/import", methods=["POST"])
@api
def import_channels():
    """Nhập hàng loạt: mỗi dòng 'handle, market, niche'. Trả số kênh thêm."""
    d = request.get_json(force=True)
    text = d.get("text", "")
    platform = d.get("platform", "tiktok")
    default_market = d.get("market", "")
    default_niche = d.get("niche", "")
    n = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",")]
        handle = parts[0]
        market = parts[1] if len(parts) > 1 and parts[1] else default_market
        niche = parts[2] if len(parts) > 2 and parts[2] else default_niche
        if platform == "tiktok" and not handle.startswith("@"):
            handle = "@" + handle.lstrip("@")
        cid = f"{platform}:{handle}"
        url = f"https://www.tiktok.com/{handle}" if platform == "tiktok" else ""
        db.upsert_channel(cid, platform, handle, market=market, niche=niche, url=url)
        n += 1
    return jsonify({"ok": True, "added": n})


@app.route("/api/channels/<path:cid>", methods=["DELETE"])
@api
def del_channel(cid):
    db.delete_channel(cid)
    return jsonify({"ok": True})


@app.route("/api/channels/<path:cid>/toggle", methods=["POST"])
@api
def toggle_channel(cid):
    d = request.get_json(force=True)
    db.set_channel_active(cid, bool(d.get("active", True)))
    return jsonify({"ok": True})


# ─────────────── Thu thập ───────────────

@app.route("/api/collect", methods=["POST"])
@api
def start_collect():
    d = request.get_json(force=True) or {}
    res = pipeline.run_collection(
        channel_ids=d.get("channel_ids"),
        market=d.get("market"),
        platform=d.get("platform", "tiktok"))
    code = 200 if res.get("ok") else 409
    return jsonify(res), code


@app.route("/api/collect/status")
@api
def collect_status():
    s = dict(pipeline.STATE)
    s["log"] = s["log"][-60:]
    return jsonify({"ok": True, "state": s})


# ─────────────── Khám phá kênh theo ngách KICH BAN ───────────────

@app.route("/api/discover/seeds")
@api
def discover_seeds():
    from . import discover
    return jsonify({"ok": True, **discover.seeds_summary()})


@app.route("/api/discover", methods=["POST"])
@api
def discover_run():
    from . import discover
    d = request.get_json(force=True) or {}
    res = discover.run_discovery(
        niche_ids=d.get("niche_ids"),
        top_per_niche=int(d.get("top_per_niche", 6)),
        max_scroll=int(d.get("max_scroll", 3)))
    return jsonify(res), (200 if res.get("ok") else 409)


@app.route("/api/discover/status")
@api
def discover_status():
    from . import discover
    s = dict(discover.STATE)
    s["log"] = s["log"][-60:]
    return jsonify({"ok": True, "state": s})


# ─────────────── Outliers / Feed ───────────────

@app.route("/api/outliers")
@api
def get_outliers():
    market = request.args.get("market") or None
    platform = request.args.get("platform") or None
    min_score = float(request.args.get("min_score", config.OUTLIER_ACTION_MIN))
    bands = request.args.getlist("band") or None
    rows = db.top_outliers(limit=int(request.args.get("limit", 150)),
                           market=market, platform=platform, min_score=min_score, bands=bands)
    # đính velocity từ time series
    for r in rows:
        v = db.velocity_vph(r["id"])
        r["velocity_vph"] = round(v, 1) if v is not None else None
    return jsonify({"ok": True, "outliers": rows})


@app.route("/api/formats")
@api
def get_formats():
    return jsonify({"ok": True, "formats": db.list_formats()})


@app.route("/api/niches/overview")
@api
def niches_overview():
    from . import analytics
    return jsonify({"ok": True, "niches": analytics.niche_overview(
        market=request.args.get("market") or None,
        platform=request.args.get("platform") or None)})


@app.route("/api/formats/distill")
@api
def formats_distill():
    from . import analytics
    return jsonify({"ok": True, **analytics.distill_summary(
        market=request.args.get("market") or None,
        ai_only=request.args.get("ai_only") == "1",
        min_ai_share=int(request.args.get("min_ai_share", 0)),
        platform=request.args.get("platform") or None)})


@app.route("/api/formats/rebuild-patterns", methods=["POST"])
@api
def formats_rebuild_patterns():
    """Làm mới nhãn text/hook theo taxonomy hiện hành, không ghi đè AI/human review."""
    res = pipeline.rebuild_text_pattern_labels(
        market=(request.get_json(silent=True) or {}).get("market") or None)
    return jsonify(res)


# ──────────────── Review video thật (chỉ video do người dùng chọn) ────────────────

@app.route("/api/media/candidates")
@api
def media_candidates():
    from . import media
    return jsonify({"ok": True, "videos": media.candidates(
        market=request.args.get("market") or None,
        limit=int(request.args.get("limit", 80)),
        include_extreme=request.args.get("include_extreme") == "1",
    )})


@app.route("/api/media/<path:video_id>")
@api
def media_detail(video_id):
    from . import media
    result = media.detail(video_id)
    if not result:
        return jsonify({"ok": False, "error": "Không tìm thấy video."}), 404
    return jsonify({"ok": True, **result})


@app.route("/api/media/<path:video_id>/analyze", methods=["POST"])
@api
def media_analyze(video_id):
    from . import media
    data = request.get_json(silent=True) or {}
    result = media.start_review(video_id, transcribe=bool(data.get("transcribe")),
                                gemini_video=bool(data.get("gemini_video")))
    return jsonify(result), (200 if result.get("ok") else 404)


@app.route("/api/media/<path:video_id>/prompt")
@api
def media_prompt(video_id):
    from . import media
    result = media.detail(video_id)
    if not result:
        return jsonify({"ok": False, "error": "Không tìm thấy video."}), 404
    prompt = (result.get("review") or {}).get("review_prompt")
    if not prompt:
        return jsonify({"ok": False, "error": "Video chưa review xong."}), 409
    return jsonify({"ok": True, "prompt": prompt})


@app.route("/api/media/<path:video_id>/blueprint", methods=["POST"])
@api
def media_blueprint(video_id):
    from . import media
    data = request.get_json(force=True) or {}
    result = media.ingest_blueprint(video_id, data.get("data"))
    return jsonify(result), (200 if result.get("ok") else 400)


@app.route("/api/media/<path:video_id>/blueprint/generate", methods=["POST"])
@api
def media_blueprint_generate(video_id):
    from . import media
    result = media.generate_blueprint_with_gemini(video_id)
    return jsonify(result), (200 if result.get("ok") else 400)


@app.route("/api/media/<path:video_id>/asset/<asset>")
@api
def media_asset(video_id, asset):
    from . import media
    path = media.asset_path(video_id, asset)
    if not path:
        return jsonify({"ok": False, "error": "Không tìm thấy asset review."}), 404
    return send_file(path, conditional=True, max_age=3600)


@app.route("/api/niche/<niche_id>")
@api
def niche_detail(niche_id):
    """Chi tiết 1 ngách: format AI, top outlier, ý tưởng."""
    c = db.get_conn()
    market = request.args.get("market") or None
    formats = [dict(r) for r in c.execute(
        "SELECT key,label,description,recipe_json,reusability,markets FROM formats WHERE key LIKE ? "
        "ORDER BY reusability DESC", (niche_id + ":%",))]
    outliers = [dict(r) for r in c.execute(
        "SELECT v.outlier_score, v.band, v.cur_views, v.title, v.url, v.format_key, ch.display_name channel_name "
        "FROM videos v JOIN channels ch ON v.channel_id=ch.id "
        "WHERE ch.niche=? AND v.band IN ('action','strong') ORDER BY v.outlier_score DESC LIMIT 20",
        (niche_id,))]
    ideas = db.list_ideas()
    ideas = [i for i in ideas if i.get("niche") == niche_id]
    return jsonify({"ok": True, "formats": formats, "outliers": outliers, "ideas": ideas})


@app.route("/api/summary")
@api
def get_summary():
    return jsonify({"ok": True, "summary": db.stats_summary(),
                    "collecting": pipeline.STATE["running"]})


# ─────────────── Ý tưởng ───────────────

@app.route("/api/ideas")
@api
def get_ideas():
    return jsonify({"ok": True, "ideas": db.list_ideas(status=request.args.get("status"))})


@app.route("/api/ideas", methods=["POST"])
@api
def add_idea():
    d = request.get_json(force=True)
    iid = db.add_idea(
        market=d.get("market", ""), niche=d.get("niche", ""),
        format_label=d.get("format_label", ""), hook=d.get("hook", ""),
        first_2s=d.get("first_2s", ""), idea=d.get("idea", ""),
        source_video=d.get("source_video", ""), ai_rank=int(d.get("ai_rank", 0)),
        format_key=d.get("format_key", ""))
    return jsonify({"ok": True, "id": iid})


@app.route("/api/ideas/<int:iid>/status", methods=["POST"])
@api
def set_idea_status(iid):
    d = request.get_json(force=True)
    db.update_idea_status(iid, d.get("status", "new"))
    return jsonify({"ok": True})


# ─────────────── KICH BAN + Export ───────────────

@app.route("/api/kichban/niches")
@api
def kichban_niches():
    return jsonify({"ok": True, "niches": integrations.list_kichban_niches()})


@app.route("/api/kichban/preview", methods=["POST"])
@api
def kichban_preview():
    d = request.get_json(force=True)
    return jsonify({"ok": True, "prompt": integrations.build_prompt_preview(
        int(d.get("idea_id")), d.get("extra", ""))})


@app.route("/api/kichban/send", methods=["POST"])
@api
def kichban_send():
    d = request.get_json(force=True)
    res = integrations.send_to_kichban(int(d.get("idea_id")), d.get("niche_id"),
                                       extra_context=d.get("extra", ""))
    return jsonify(res), (200 if res.get("ok") else 400)


@app.route("/api/export", methods=["POST"])
@api
def export():
    d = request.get_json(force=True) or {}
    res = integrations.export_report(market=d.get("market") or None, fmt=d.get("format", "md"))
    return jsonify(res)


@app.route("/api/export/download")
@api
def export_download():
    path = request.args.get("path", "")
    # chỉ cho tải trong EXPORT_DIR
    full = os.path.abspath(path)
    if not full.startswith(os.path.abspath(config.EXPORT_DIR)) or not os.path.exists(full):
        return jsonify({"ok": False, "error": "file không hợp lệ"}), 400
    return send_file(full, as_attachment=True)


# ─────────────── AI phân tích format ───────────────

@app.route("/api/ai/format-prompt", methods=["POST"])
@api
def ai_format_prompt():
    """Sinh prompt gom cụm format (để dán vào Claude/Gemini/GPT hoặc gọi qua KICH BAN)."""
    from . import formats as ai_formats
    d = request.get_json(force=True) or {}
    prompt = ai_formats.build_clustering_prompt(
        market=d.get("market") or None, niche=d.get("niche", ""), limit=int(d.get("limit", 25)))
    return jsonify({"ok": True, "prompt": prompt})


@app.route("/api/ai/ingest", methods=["POST"])
@api
def ai_ingest():
    """Nhận JSON kết quả AI (format + ý tưởng) → lưu formats & ideas."""
    from . import formats as ai_formats
    d = request.get_json(force=True)
    res = ai_formats.ingest_ai_result(d.get("data"), market=d.get("market", ""),
                                      niche=d.get("niche", ""))
    return jsonify(res)


@app.route("/api/ai/distill", methods=["POST"])
@api
def ai_distill():
    from . import formats as ai_formats
    d = request.get_json(force=True) or {}
    result = ai_formats.distill_with_gemini(market=d.get("market") or None,
                                            niche=d.get("niche", ""), limit=int(d.get("limit", 25)))
    return jsonify(result), (200 if result.get("ok") else 400)


# ─────────────── Commerce & Trend AI (VN: video bán hàng) ───────────────

@app.route("/api/ai-trend")
@api
def ai_trend():
    from . import commerce
    return jsonify({"ok": True, **commerce.ai_trend(market=request.args.get("market", "VN"))})


@app.route("/api/sellers/discover", methods=["POST"])
@api
def sellers_discover():
    from . import commerce
    d = request.get_json(force=True) or {}
    kws = d.get("keywords")
    if isinstance(kws, str):
        kws = [k.strip() for k in kws.splitlines() if k.strip()]
    res = commerce.discover_sellers(keywords=kws, category=d.get("category", ""),
                                    max_scroll=int(d.get("max_scroll", 5)))
    return jsonify(res), (200 if res.get("ok") else 409)


@app.route("/api/sellers/status")
@api
def sellers_status():
    from . import commerce
    s = dict(commerce.STATE)
    s["log"] = s["log"][-60:]
    return jsonify({"ok": True, "state": s})


@app.route("/api/sellers/summary")
@api
def sellers_summary():
    from . import commerce
    return jsonify({"ok": True, **commerce.seller_summary()})


@app.route("/api/selling-outliers")
@api
def selling_outliers():
    from . import commerce
    return jsonify({"ok": True, "outliers": commerce.selling_outliers(
        market=request.args.get("market", "VN"), limit=int(request.args.get("limit", 60)))})


@app.route("/api/seller-categories")
@api
def seller_categories():
    from . import commerce
    return jsonify({"ok": True, "categories": commerce.seller_categories(
        market=request.args.get("market", "VN"))})


@app.route("/api/products/seeds")
@api
def products_seeds():
    from . import commerce
    return jsonify({"ok": True, "categories": commerce.load_seeds()})


# ─────────────── Kiếm tiền (monetization) ───────────────

@app.route("/api/monetization")
@api
def monet_list():
    from . import monetization
    return jsonify({"ok": True,
                    "methods": monetization.list_methods(
                        content_type=request.args.get("content_type") or None,
                        status=request.args.get("status") or None,
                        vn_only=request.args.get("vn_only") == "1"),
                    "summary": monetization.summary()})


@app.route("/api/monetization/<mid>")
@api
def monet_detail(mid):
    from . import monetization
    m = monetization.get_method(mid)
    if not m:
        return jsonify({"ok": False, "error": "không tìm thấy"}), 404
    return jsonify({"ok": True, "method": m})


@app.route("/api/monetization/<mid>/status", methods=["POST"])
@api
def monet_status(mid):
    from . import monetization
    d = request.get_json(force=True)
    monetization.set_status(mid, d.get("status", "new"))
    return jsonify({"ok": True})


# ─────────────── Settings ───────────────

@app.route("/api/settings", methods=["GET", "POST"])
@api
def settings():
    if request.method == "POST":
        s = config.load_settings()
        incoming = request.get_json(force=True) or {}
        # Giá trị rỗng/masked không được vô tình xóa khóa đang lưu.
        if incoming.get("gemini_api_key") in ("", "••••••••"):
            incoming.pop("gemini_api_key", None)
        if incoming.get("youtube_api_key") in ("", "••••••••"):
            incoming.pop("youtube_api_key", None)
        s.update(incoming)
        config.save_settings(s)
        public = dict(s)
        public["gemini_api_key"] = "••••••••" if s.get("gemini_api_key") else ""
        public["youtube_api_key"] = "••••••••" if s.get("youtube_api_key") else ""
        return jsonify({"ok": True, "settings": public})
    s = config.load_settings()
    s["gemini_api_key"] = "••••••••" if s.get("gemini_api_key") else ""
    s["youtube_api_key"] = "••••••••" if s.get("youtube_api_key") else ""
    return jsonify({"ok": True, "settings": s})


def create_app():
    db.init_db()
    # ── Plugin: YouTube Research (tìm kênh YT + cross-check TikTok) ──
    # Gỡ module: xóa thư mục app/yt_research/ → app vẫn chạy bình thường.
    try:
        from .yt_research.routes import yt_research_bp
        from .yt_research import db_yt
        db_yt.init_tables()
        app.register_blueprint(yt_research_bp)
    except ImportError:
        pass
    return app
