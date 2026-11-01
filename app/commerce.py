# -*- coding: utf-8 -*-
"""Commerce & Trend AI (thị trường VN) — mảng video bán hàng + format AI đang thắng.

Bối cảnh: TikTok đã NGỪNG phơi product anchor (type 33) qua API video công khai (kiểm chứng
2026-07: cả app này lẫn KICH BAN đều không lấy được). Nên hướng khả thi & miễn phí là:
  - Theo dõi các KÊNH SELLER (affiliate/shop) — kênh chuyên bán trong ngách sản phẩm.
  - Chấm outlier video bán hàng của họ như bình thường (video bán nào vượt trội).
  - Nhận diện VIDEO AI từ mô tả/hashtag (#ai #fruitstory phim hoạt hình 3D rau củ...).
  - Tổng hợp TREND AI: format/hashtag AI nào đang được dùng để bán, view bao nhiêu, ở ngách nào.

Kênh seller = channels.kind='seller'. Thu thập & chấm điểm dùng CHUNG pipeline (không viết lại).
"""
from __future__ import annotations

import re
import time
import threading

from . import db, config
from .collectors.tiktok_search import TikTokSearchCollector
from .pipeline import get_chrome

DAY = 86400

# ─────────────── Nhận diện VIDEO AI (từ mô tả/hashtag) ───────────────
# ⚠ KHÔNG match từ tiếng Việt "ai" (=who) — chỉ bắt tín hiệu AI THẬT: #ai, #fruitstory,
#   hoạt hình 3D, veo3... (đã test 12/12 case, không false-positive "Ai hay cười").
_AI_PATTERNS = re.compile(
    r"(#ai\w*|"
    r"\bai[ _\-](video|art|drama|story|generated|kechuyen|cover|film)|"
    r"fruit ?story|drama ?3d|raucu\w*|"
    r"phim ?hoạt ?hình|hoạt ?hình ?3 ?d|hoathinh\w*|phimhoathinh\w*|"
    r"veo ?3|\bsora\b|midjourney|\bkling\b|runway ?ml|nhân vật ?ảo|người ?ảo|ai ?generated)",
    re.IGNORECASE)


def is_ai_video(text):
    return bool(_AI_PATTERNS.search(text or ""))


# ─────────────── Nhận diện tín hiệu BÁN HÀNG ───────────────
_SELL_PATTERNS = re.compile(
    r"(mua|đặt|order|shop|giá|link bio|giỏ hàng|freeship|sale\b|deal|chốt đơn|inbox|"
    r"đặt hàng|ưu đãi|giảm giá|sản phẩm|hàng về|combo|xả kho|chính hãng|ib\b)",
    re.IGNORECASE)


def is_selling_video(text):
    return bool(_SELL_PATTERNS.search(text or ""))


# ─────────────── Trạng thái khám phá kênh seller ───────────────
STATE = {"running": False, "phase": "", "current": "", "done": 0, "total": 0,
         "added": 0, "log": [], "started_at": 0, "finished_at": 0}


def _log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    STATE["log"].append(line)
    if len(STATE["log"]) > 200:
        STATE["log"] = STATE["log"][-200:]
    print(line, flush=True)


def load_seeds():
    import json
    try:
        with open(config.DATA_DIR + "/product_seeds.json", "r", encoding="utf-8") as f:
            return json.load(f).get("categories", [])
    except Exception:
        return []


# ─────────────── Khám phá kênh SELLER theo từ khóa sản phẩm ───────────────

def discover_sellers(keywords=None, category="", top_per_keyword=8, max_scroll=5):
    """Search từ khóa sản phẩm → kênh có video bán hàng → thêm vào watchlist (kind='seller').

    Ưu tiên kênh mà video khớp từ khóa CÓ tín hiệu bán hàng (mua/giá/shop...) — lọc bớt
    kênh nội dung thuần. Chạy nền, cập nhật STATE.
    """
    if STATE["running"]:
        return {"ok": False, "error": "đang chạy rồi"}
    jobs = []
    if keywords:
        jobs = [(k.strip(), category) for k in keywords if k.strip()]
    else:
        for cat in load_seeds():
            for kw in cat.get("keywords", []):
                jobs.append((kw, cat.get("name", "")))
    if not jobs:
        return {"ok": False, "error": "không có từ khóa (data/product_seeds.json)"}

    def worker():
        STATE.update(running=True, phase="discovering", done=0, total=len(jobs),
                     added=0, started_at=int(time.time()), finished_at=0, log=[])
        _log(f"▶ Khám phá kênh seller: {len(jobs)} từ khóa…")
        chrome = get_chrome()
        col = TikTokSearchCollector(chrome, log=_log)
        seen = {c["id"] for c in db.list_channels()}
        for kw, cat in jobs:
            STATE["current"] = kw
            _log(f"  🛒 '{kw}'" + (f" [{cat}]" if cat else ""))
            try:
                # discover_channels trả kênh + view; ta tự lọc kênh bán hàng bằng cách quét lại desc
                res = col.discover_channels([kw], market="VN", max_scroll=max_scroll,
                                            top_n=top_per_keyword * 2)
            except Exception as e:
                _log(f"    ✗ {e}")
                STATE["done"] += 1
                continue
            added = 0
            for c in res.get("channels", []):
                if added >= top_per_keyword:
                    break
                handle = "@" + c["handle"].lstrip("@")
                cid = f"tiktok:{handle}"
                if cid in seen:
                    continue
                db.upsert_channel(cid, "tiktok", handle, market="VN", niche=f"shop_{_slug(cat or kw)}",
                                  display_name=c.get("nickname", ""),
                                  url=f"https://www.tiktok.com/{handle}",
                                  note=f"seller · {kw}", kind="seller")
                seen.add(cid)
                added += 1
            STATE["added"] += added
            _log(f"    ✅ thêm {added} kênh seller")
            STATE["done"] += 1
            time.sleep(0.8)
        STATE.update(running=False, phase="done", finished_at=int(time.time()), current="")
        _log(f"■ Xong. Thêm {STATE['added']} kênh seller. Bấm 'Thu thập ngay' để chấm outlier.")

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "total": len(jobs)}


def _slug(s):
    s = re.sub(r"[^\wÀ-ỹ]+", "_", (s or "").lower()).strip("_")
    return s[:24] or "chung"


# ─────────────── TREND AI (từ dữ liệu video đã thu — chạy được ngay) ───────────────

def ai_trend(market="VN"):
    """Format/hashtag AI nào đang thắng — tổng hợp từ video đã thu (không cần scrape thêm)."""
    c = db.get_conn()
    now = int(time.time())
    mk = "AND ch.market=?" if market else ""
    args = [market] if market else []

    # đảm bảo is_ai đã set (nếu DB cũ chưa có, set nhanh 1 lần)
    _ensure_ai_flag()

    total_ai = c.execute(
        f"SELECT COUNT(*), COALESCE(SUM(v.cur_views),0) FROM videos v JOIN channels ch ON v.channel_id=ch.id "
        f"WHERE v.is_ai=1 {mk}", args).fetchone()
    total_all = c.execute(
        f"SELECT COUNT(*), COALESCE(SUM(v.cur_views),0) FROM videos v JOIN channels ch ON v.channel_id=ch.id "
        f"WHERE 1=1 {mk}", args).fetchone()

    # theo hashtag AI (rút từ tiêu đề)
    from collections import Counter
    hv, hc = Counter(), Counter()
    r14 = now - 14 * DAY
    hrecent = Counter()
    rows = c.execute(
        f"SELECT v.title, v.cur_views, v.create_time FROM videos v JOIN channels ch ON v.channel_id=ch.id "
        f"WHERE v.is_ai=1 {mk}", args).fetchall()
    AITAG = re.compile(r"#([\wÀ-ỹ]+)")
    # chỉ giữ hashtag LIÊN QUAN AI/nội dung (tránh nhiễu hashtag spam như #gametok #edm)
    CONTENT = re.compile(
        r"(ai|3d|hoathinh|hoat|phim|drama|story|kechuyen|kechuyn|sadstory|raucu|fruit|"
        r"animation|anime|veo|nhanvat|hoathinhngan|phimhoathinh|dienhoathinh)", re.I)
    for r in rows:
        for m in AITAG.finditer(r["title"] or ""):
            t = m.group(1).lower()
            if len(t) < 2:
                continue
            # giữ nếu tự nó là tín hiệu AI HOẶC là hashtag chủ đề nội dung (không phải tag chung)
            if not (is_ai_video("#" + t) or CONTENT.search(t)):
                continue
            hv[t] += r["cur_views"]
            hc[t] += 1
            if (r["create_time"] or 0) > r14:
                hrecent[t] += 1
    hashtags = [{"tag": t, "views": v, "videos": hc[t], "recent14": hrecent[t]}
                for t, v in hv.most_common(25)]

    # theo format (heuristic) trong video AI
    fmt = c.execute(
        f"SELECT v.format_key fk, COUNT(*) nv, COALESCE(SUM(v.cur_views),0) tv, "
        f"COUNT(DISTINCT ch.niche) nni FROM videos v JOIN channels ch ON v.channel_id=ch.id "
        f"WHERE v.is_ai=1 AND v.format_key<>'' {mk} GROUP BY v.format_key ORDER BY tv DESC", args).fetchall()
    formats = [{"format": r["fk"], "videos": r["nv"], "views": r["tv"], "niches": r["nni"]} for r in fmt]

    # theo ngách
    byniche = c.execute(
        f"SELECT ch.niche, COUNT(*) nv, COALESCE(SUM(v.cur_views),0) tv FROM videos v "
        f"JOIN channels ch ON v.channel_id=ch.id WHERE v.is_ai=1 {mk} GROUP BY ch.niche "
        f"ORDER BY tv DESC LIMIT 15", args).fetchall()
    niches = [{"niche": r["niche"], "videos": r["nv"], "views": r["tv"]} for r in byniche if r["niche"]]

    # top video AI
    top = c.execute(
        f"SELECT v.title, v.url, v.cur_views, v.outlier_score, ch.niche, ch.display_name nm "
        f"FROM videos v JOIN channels ch ON v.channel_id=ch.id WHERE v.is_ai=1 {mk} "
        f"ORDER BY v.cur_views DESC LIMIT 15", args).fetchall()
    top_videos = [{"title": r["title"] or "", "url": r["url"] or "", "views": r["cur_views"],
                   "score": round(r["outlier_score"] or 0, 1), "niche": r["niche"] or "",
                   "channel": r["nm"] or ""} for r in top]

    return {
        "ai_videos": total_ai[0], "ai_views": total_ai[1],
        "all_videos": total_all[0], "all_views": total_all[1],
        "ai_share": round(100 * total_ai[0] / total_all[0], 1) if total_all[0] else 0,
        "hashtags": hashtags, "formats": formats, "niches": niches, "top_videos": top_videos,
    }


_ai_flagged = False


def _ensure_ai_flag():
    """Set is_ai cho toàn bộ video 1 lần (nếu migration mới, cột đang 0 hết)."""
    global _ai_flagged
    if _ai_flagged:
        return
    c = db.get_conn()
    # chỉ chạy nếu chưa có video nào is_ai=1 (tránh quét lại mỗi request)
    has = c.execute("SELECT COUNT(*) FROM videos WHERE is_ai=1").fetchone()[0]
    if has == 0:
        rows = c.execute("SELECT id, title, hook FROM videos").fetchall()
        for r in rows:
            if is_ai_video((r["title"] or "") + " " + (r["hook"] or "")):
                c.execute("UPDATE videos SET is_ai=1 WHERE id=?", (r["id"],))
        c.commit()
    _ai_flagged = True


# ─────────────── Video bán hàng vượt trội (từ kênh seller) ───────────────

def selling_outliers(market="VN", limit=60, min_views=100_000):
    """Video bán hàng đáng học từ kênh seller: vùng HÀNH ĐỘNG 3-20x (tái lặp được) + view thật.

    Bỏ qua điểm ảo ≥20x (thường 1 video viral so median thấp, khó lặp). Sắp theo view giảm dần.
    """
    c = db.get_conn()
    mk = "AND ch.market=?" if market else ""
    args = [min_views]
    if market:
        args.append(market)
    args.append(limit)
    rows = c.execute(f"""
        SELECT v.outlier_score sc, v.band, v.cur_views vw, v.title ti, v.url, v.is_ai,
               v.format_key, ch.display_name nm, ch.niche, ch.handle
        FROM videos v JOIN channels ch ON v.channel_id=ch.id
        WHERE ch.kind='seller' AND v.band IN ('action','strong') AND v.cur_views>=? {mk}
        ORDER BY v.cur_views DESC LIMIT ?
    """, args).fetchall()
    return [{"score": round(r["sc"], 1), "band": r["band"], "views": r["vw"],
             "title": r["ti"] or "", "url": r["url"] or "", "is_ai": bool(r["is_ai"]),
             "format": r["format_key"] or "", "channel": r["nm"] or r["handle"],
             "niche": (r["niche"] or "").replace("shop_", "")} for r in rows]


def seller_categories(market="VN"):
    """Nhóm sản phẩm (theo niche shop_*) — kênh, video, tín hiệu 3-10x, đỉnh view."""
    c = db.get_conn()
    mk = "AND ch.market=?" if market else ""
    args = [market] if market else []
    rows = c.execute(f"""
        SELECT ch.niche nid, COUNT(DISTINCT ch.id) nch, COUNT(v.id) nv,
          SUM(CASE WHEN v.band='action' THEN 1 ELSE 0 END) act,
          SUM(CASE WHEN v.band='strong' THEN 1 ELSE 0 END) strong,
          SUM(CASE WHEN v.is_ai=1 THEN 1 ELSE 0 END) ai,
          MAX(v.cur_views) peak
        FROM channels ch LEFT JOIN videos v ON v.channel_id=ch.id
        WHERE ch.kind='seller' {mk} GROUP BY ch.niche ORDER BY act DESC
    """, args).fetchall()
    return [{"category": (r["nid"] or "").replace("shop_", "").replace("_", " "),
             "channels": r["nch"], "videos": r["nv"] or 0,
             "action": r["act"] or 0, "strong": r["strong"] or 0,
             "ai": r["ai"] or 0, "peak_views": r["peak"] or 0} for r in rows]


def seller_summary():
    c = db.get_conn()
    n_seller = c.execute("SELECT COUNT(*) FROM channels WHERE kind='seller'").fetchone()[0]
    n_selling = c.execute(
        "SELECT COUNT(*) FROM videos v JOIN channels ch ON v.channel_id=ch.id "
        "WHERE ch.kind='seller' AND v.band IN ('action','strong')").fetchone()[0]
    n_ai_sell = c.execute(
        "SELECT COUNT(*) FROM videos v JOIN channels ch ON v.channel_id=ch.id "
        "WHERE ch.kind='seller' AND v.is_ai=1").fetchone()[0]
    return {"seller_channels": n_seller, "selling_outliers": n_selling, "ai_selling": n_ai_sell}
