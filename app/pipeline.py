# -*- coding: utf-8 -*-
"""Orchestrator: thu thập → lưu DB → chấm outlier → gom cụm format.

Đây là chỗ nối các mảnh: collector (RawVideo) → db (video + snapshot) →
scoring (OutlierResult, ghi ngược điểm vào db) → cluster (FormatSignal).
"""
from __future__ import annotations

import re
import time
import threading

from . import db, config
from .scoring import VideoStat, score_channel, cluster_format_signals
from .collectors.tiktok import TikTokCollector
from .collectors.chrome_cdp import ChromeManager


# Chrome dùng chung cho cả phiên (mở 1 lần, tái dùng)
_chrome = None
_chrome_lock = threading.Lock()

# Trạng thái tiến trình thu thập (để dashboard hiển thị)
STATE = {
    "running": False,
    "phase": "",
    "current": "",
    "done": 0,
    "total": 0,
    "log": [],           # tối đa ~200 dòng gần nhất
    "started_at": 0,
    "finished_at": 0,
    "last_error": "",
}


def _log(msg):
    ts = time.strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    STATE["log"].append(line)
    if len(STATE["log"]) > 200:
        STATE["log"] = STATE["log"][-200:]
    print(line, flush=True)


def get_chrome():
    global _chrome
    with _chrome_lock:
        if _chrome is None:
            _chrome = ChromeManager()
        return _chrome


def stop_chrome():
    global _chrome
    with _chrome_lock:
        if _chrome is not None:
            _chrome.stop()
            _chrome = None


# ─────────────── age & format helpers ───────────────

def _age_hours(create_time):
    if not create_time:
        return 24 * 30.0     # không rõ ngày → coi như đã chín (1 tháng)
    return max((time.time() - create_time) / 3600.0, 0.1)


# Heuristic nhận diện *mẫu text/hook* — KHÔNG phải format video hoàn chỉnh.
#
# Đây chỉ là lớp dẫn đường để chọn video cho AI/human review. Format thật còn cần
# cấu trúc diễn biến, hình ảnh/nhịp dựng và payoff; không được suy diễn tất cả chỉ
# từ caption. Thứ tự quan trọng: mẫu cấu trúc đặc trưng đứng trước các kiểu câu rộng.
_FORMAT_PATTERNS = [
    # ── khung có cấu trúc/video cue rõ ──
    (r"\bpov\s*[:\-]", "POV: ...", 0.72),
    (r"(?:^|\s)(?:#?\s*\d+\s*[:|]|tập\s*\d+|phần\s*\d+|episode\s*\d+|\bpart\s*\d+|\bep\s*\d+)",
     "Series nhiều tập", 0.68),
    (r"(giải cứu|cứu (cháu|con|người|em|bé|sống|nguy)|lao (xuống|vào)|saved|rescue)",
     "Giải cứu / Hành động kịch tính", 0.65),
    (r"(người cuối cùng|the last one|last of|cuối cùng còn)", "Người/vật cuối cùng ...", 0.62),
    (r"(trước.{0,60}sau|before.{0,60}after|glow.?up|lột xác|biến hình|transformation)",
     "Trước vs Sau / Lột xác", 0.65),
    (r"(level\s*\d+.{0,40}level\s*\d+|\bvs\.?\b|versus|đối đầu|so kè)", "So kè / Versus", 0.62),
    (r"(tưởng .* nhưng|plot twist|twist|không ngờ|bất ngờ|cú lừa|cái kết|ai ngờ)",
     "Tưởng ... nhưng (twist cuối)", 0.62),
    (r"(?:thử thách|challenge).{0,32}(?:\d+\s*(?:ngày|days|giờ|hours)|24h)|\b(?:7|14|30)\s*day challenge\b",
     "Thử thách N ngày/giờ", 0.60),
    (r"^\s*(?:một ngày|a day in|day in the life)\b", "Một ngày của ...", 0.62),
    # ── khung tiêu đề YouTube tiếng Anh (đo 03/10/2026 trên kênh hoạt hình US) ──
    (r"^\s*why it suck(?:s|ed) to be\b", "Why it sucks to be ...", 0.70),
    (r"explained like (?:you.?re|i.?m) (?:5|five)\b", "Explained like you're 5", 0.70),
    (r"\bpsychology of (?:people|men|women|those|someone|a person)\b", "Psychology of people who ...", 0.66),
    (r"\b(?:would|could)(?:n.?t)? you (?:even )?survive\b|\bhow long (?:would|could) you survive\b"
     r"|\byou (?:would|could)(?:n.?t)? survive\b",
     "Would you survive ...", 0.64),
    (r"^\s*every .{2,50}\bexplained\b", "Every ... explained", 0.64),
    (r"\bthe (?:entire|whole|complete) history of\b", "The entire history of ...", 0.64),
    (r"^\s*(?:what if|what would happen if)\b", "What if ...", 0.60),
    (r"^\s*when (?:your|you|you.re|my|she|he|they|the)\b", "When ... (tình huống)", 0.55),
    (r"\byou(?:.ve| have)? never heard of\b", "... you've never heard of", 0.55),
    (r"(reaction|phản ứng|react\b)", "Reaction / Phản ứng", 0.55),
    (r"(xếp hạng|tier list|ranking|\btop\s*\d+)", "Xếp hạng / Top N", 0.56),
    # ── mẫu lời mở rộng (cần AI/human xác nhận trước khi gọi là format) ──
    (r"(\b\d+\s*(quy tắc|dấu hiệu|điều|bí quyết|lý do|sai lầm|thói quen|mẹo|bước|kiểu|loại|"
     r"things|rules|ways|signs|reasons|habits|tips|steps|types))", "Liệt kê / N điều", 0.45),
    (r"(công thức|cách làm|cách pha|cách nấu|cách chọn|\bcách\s+|mẹo |bí quyết|hướng dẫn|bỏ túi|"
     r"recipe|how to|tutorial|\bdiy\b)", "Công thức / Hướng dẫn", 0.45),
    (r"(cảnh báo|tác hại|sự thật|phân biệt|nguy hiểm|đừng |bí mật|lưu ý|warning|secret|"
     r"the truth|exposed|don.t )", "Cảnh báo / Sự thật", 0.42),
    (r"(\blà gì\b|nghĩa là|\bwhat is\b|explained\b|vì sao|tại sao|\bwhy (?:does|do|is|are)\b)",
     "Giải thích (X là gì)", 0.42),
    (r"(kể chuyện|câu chuyện|bài học|cổ nhân dạy|conhanday|true story|a story|story of|"
     r"\bchuyện\s+)", "Kể chuyện / Bài học", 0.42),
    (r"(sau này (tôi|con|mình) mới|mới nhận ra|tôi nhận ra|i realized|nhìn lại mới)",
     "Tâm sự / Nhận ra", 0.40),
    # ── câu hỏi gây tò mò (catch-all cuối) ──
    (r"(\?\s*$|có nên|bạn có|có biết|đúng không|có phải|would you|have you|do you|"
     r"what.s the best|guess )", "Câu hỏi gây tò mò", 0.35),
]


def classify_text_pattern(title="", hook=""):
    """Trả nhãn mẫu text, confidence và nguồn bằng chứng.

    Title và hook được xét *độc lập* rồi gộp bằng chứng. Không nối hai chuỗi làm
    một vì sẽ tạo match giả tại ranh giới; nếu cả hai cùng khớp, confidence tăng.
    """
    title = (title or "").strip()
    hook = (hook or "").strip()
    fields = [("title", title.lower()), ("hook", hook.lower())]
    for pat, label, base_confidence in _FORMAT_PATTERNS:
        matched = [name for name, text in fields if text and re.search(pat, text)]
        if matched:
            confidence = min(0.9, base_confidence + (0.12 if len(matched) == 2 else 0))
            return {"key": label, "confidence": confidence, "evidence": "+".join(matched)}
    return {"key": "", "confidence": 0.0, "evidence": ""}


def heuristic_format_key(text, hook=""):
    """Tương thích ngược: trả nhãn mẫu text, không khẳng định đây là format hoàn chỉnh."""
    return classify_text_pattern(text, hook)["key"]


# ─────────────── collect + score một kênh ───────────────

def collect_and_score_channel(channel: dict, settings: dict = None) -> dict:
    """Thu thập 1 kênh, lưu, chấm điểm. Trả tóm tắt {ok, videos, outliers, error}."""
    settings = settings or config.load_settings()
    platform = channel.get("platform", "tiktok")

    if platform == "tiktok":
        collector = TikTokCollector(get_chrome(), log=_log)
    elif platform == "youtube":
        from .collectors.youtube import YouTubeCollector
        collector = YouTubeCollector(log=_log)
    else:
        return {"ok": False, "error": f"nền tảng '{platform}' chưa hỗ trợ ở giai đoạn này"}

    res = collector.collect_channel(
        channel,
        max_scroll=int(settings.get("collect_scroll_batches", 4)),
        scroll_delay=float(settings.get("collect_delay_ms", 1600)) / 1000.0,
        max_videos=int(settings.get("yt_max_videos", 100)),
    )
    if not res.ok:
        return {"ok": False, "error": res.error, "videos": 0, "outliers": 0}

    # tên kênh
    if res.channel_name and not channel.get("display_name"):
        db.upsert_channel(channel["id"], platform, channel["handle"],
                          market=channel.get("market", ""), niche=channel.get("niche", ""),
                          display_name=res.channel_name, url=channel.get("url", ""))

    # lưu video + snapshot
    for rv in res.videos:
        db.upsert_video(
            rv.db_id, rv.channel_id, rv.platform, rv.fmt, rv.title, rv.url,
            rv.create_time, rv.views, rv.likes, rv.comments, rv.shares,
            rv.duration_s, rv.hook, rv.cover_url)
    db.mark_collected(channel["id"])

    # chấm điểm (từ chính DB — gồm cả video các lần trước)
    outliers = score_channel_from_db(channel["id"], channel.get("market", ""))
    return {"ok": True, "videos": len(res.videos), "outliers": outliers,
            "channel_name": res.channel_name or channel.get("display_name", "")}


def score_channel_from_db(channel_id, market="") -> int:
    """Đọc video của kênh từ DB, chấm outlier, ghi điểm ngược lại. Trả số outlier (score≥3)."""
    rows = db.get_channel_videos(channel_id, limit=300)
    if not rows:
        return 0
    stats = []
    for r in rows:
        stats.append(VideoStat(
            video_id=r["id"], channel_id=channel_id, fmt=r["fmt"] or "tiktok",
            views=r["cur_views"], age_hours=_age_hours(r["create_time"]),
            title=r["title"] or "", hook=r["hook"] or "", market=market, url=r["url"] or ""))
    results = score_channel(
        stats,
        window=config.BASELINE_WINDOW, min_samples=config.BASELINE_MIN_SAMPLES,
        young_hours=config.YOUNG_VIDEO_HOURS)
    n_out = 0
    conn = db.get_conn()
    for res in results:
        pattern = classify_text_pattern(res.title, res.hook)
        db.update_video_score(res.video_id, res.outlier_score, res.baseline, res.band,
                              format_key=pattern["key"], format_source="text_pattern",
                              format_confidence=pattern["confidence"])
        # cờ video AI (mô tả/hashtag) — phục vụ trend AI
        try:
            from .commerce import is_ai_video
            conn.execute("UPDATE videos SET is_ai=? WHERE id=?",
                         (1 if is_ai_video(res.title or res.hook) else 0, res.video_id))
        except Exception:
            pass
        if res.outlier_score >= config.OUTLIER_ACTION_MIN:
            n_out += 1
    conn.commit()
    return n_out


def rebuild_text_pattern_labels(market=None):
    """Áp dụng taxonomy text-pattern hiện hành cho dữ liệu cũ.

    Không ghi đè các gán nhãn format do AI hoặc người dùng xác nhận. Hàm được dùng
    sau khi thay đổi rule và có endpoint riêng để bảo trì về sau.
    """
    c = db.get_conn()
    q = """SELECT v.id, v.title, v.hook, v.format_source
           FROM videos v JOIN channels ch ON ch.id=v.channel_id
           WHERE COALESCE(v.format_source,'') NOT IN ('ai_recipe','human')"""
    args = []
    if market:
        q += " AND ch.market=?"
        args.append(market)
    rows = c.execute(q, args).fetchall()
    with db.tx() as tx:
        for r in rows:
            pattern = classify_text_pattern(r["title"], r["hook"])
            tx.execute("""UPDATE videos
                          SET format_key=?, format_label='', format_source='text_pattern',
                              format_confidence=?
                          WHERE id=?""",
                       (pattern["key"], pattern["confidence"], r["id"]))
    _log(f"  🏷 Đã làm mới {len(rows)} nhãn mẫu text")
    return {"ok": True, "updated": len(rows)}


# ─────────────── chạy cả watchlist ───────────────

def run_collection(channel_ids=None, market=None, platform="tiktok"):
    """Chạy thu thập toàn bộ (hoặc tập con) watchlist trong 1 thread. Cập nhật STATE."""
    if STATE["running"]:
        return {"ok": False, "error": "đang chạy rồi"}

    channels = db.list_channels(active_only=True, platform=platform, market=market)
    if channel_ids:
        channels = [c for c in channels if c["id"] in set(channel_ids)]
    if not channels:
        return {"ok": False, "error": "watchlist rỗng (thêm kênh trước)"}

    def worker():
        STATE.update(running=True, phase="collecting", done=0, total=len(channels),
                     started_at=int(time.time()), finished_at=0, last_error="")
        settings = config.load_settings()
        _log(f"▶ Bắt đầu thu thập {len(channels)} kênh"
             + (f" (thị trường {market})" if market else "") + "…")
        n_ok, failed = 0, []
        for ch in channels:
            STATE["current"] = ch.get("handle", ch["id"])
            try:
                # mỗi kênh tự commit vào DB ngay (db.tx) → phiên bị ngắt giữa chừng
                # vẫn giữ dữ liệu các kênh đã xong
                out = collect_and_score_channel(ch, settings)
                if out.get("ok"):
                    n_ok += 1
                    _log(f"  · {ch['handle']}: {out['videos']} video, {out['outliers']} outlier")
                else:
                    failed.append(ch["handle"])
                    _log(f"  ✗ {ch['handle']}: {out.get('error')}")
                    STATE["last_error"] = out.get("error", "")
            except Exception as e:
                failed.append(ch["handle"])
                _log(f"  ✗ {ch['handle']}: lỗi {e}")
                STATE["last_error"] = str(e)
            STATE["done"] += 1
            time.sleep(1.0)   # nghỉ nhẹ giữa các kênh, giảm rủi ro bị throttle
        _log(f"  Σ {n_ok}/{len(channels)} kênh OK, {len(failed)} lỗi"
             + (f": {', '.join(failed[:20])}" if failed else ""))
        # gom cụm format toàn cục sau khi thu thập xong
        STATE["phase"] = "clustering"
        try:
            refresh_format_signals()
        except Exception as e:
            _log(f"  ✗ gom cụm format lỗi: {e}")
        db.prune_old_snapshots(45)

    def run_worker():
        try:
            worker()
        except Exception as e:
            _log(f"  ✗ phiên thu thập dừng vì lỗi: {e}")
            STATE["last_error"] = str(e)
        finally:
            # luôn nhả cờ running, kể cả khi lỗi → `run.py --collect` không treo vô hạn
            STATE.update(running=False, phase="done", finished_at=int(time.time()), current="")
            _log("■ Xong.")

    STATE["running"] = True    # bật ngay để người gọi (run.py --collect) không lỡ nhịp
    threading.Thread(target=run_worker, daemon=True).start()
    return {"ok": True, "total": len(channels)}


def refresh_format_signals():
    """Gom *mẫu text* lặp (≥2 kênh), lưu như tín hiệu sơ bộ trong thư viện.

    Các nhãn ở đây không thay thế format recipe do AI/human xác nhận trong bảng
    ``formats``; chúng chỉ giúp chọn cụm video cần xem sâu hơn.
    """
    all_rows = db.top_outliers(limit=1000, min_score=config.OUTLIER_ACTION_MIN)
    key_by_video = {r["id"]: r.get("format_key", "") for r in all_rows}
    # dựng OutlierResult tối giản đủ cho cluster
    from .scoring import OutlierResult
    results = []
    for r in all_rows:
        results.append(OutlierResult(
            video_id=r["id"], channel_id=r["channel_id"], fmt=r["fmt"] or "tiktok",
            market=r.get("channel_market", ""), views=r["cur_views"],
            age_hours=_age_hours(r["create_time"]), baseline=r["baseline"] or 0,
            outlier_score=r["outlier_score"], velocity_vph=0, is_young=False,
            band=r["band"] or "action", title=r["title"] or "", hook=r["hook"] or "",
            url=r["url"] or ""))

    def keyfn(res):
        return key_by_video.get(res.video_id) or heuristic_format_key(res.title, res.hook)

    signals = cluster_format_signals(results, keyfn,
                                     min_channels=config.FORMAT_MIN_CHANNELS,
                                     min_score=config.OUTLIER_ACTION_MIN)
    for s in signals:
        db.upsert_format(s.key, s.key, description="",
                         channel_count=s.channel_count, markets=",".join(sorted(s.markets)))
    _log(f"  🔗 {len(signals)} format lặp trên ≥{config.FORMAT_MIN_CHANNELS} kênh")
    return signals
