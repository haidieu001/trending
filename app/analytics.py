# -*- coding: utf-8 -*-
"""Analytics — tổng hợp số liệu cho 2 view chính:

  niche_overview()   — mỗi ngách KICH BAN một scorecard: kênh, video, phân bố dải outlier,
                       reach, format mạnh nhất, video nóng nhất, ý tưởng, hoạt động gần đây.
  format_distill()   — báo cáo "chưng cất format": mỗi format (khung tái sử dụng) với độ phủ
                       (kênh/ngách), sức mạnh (điểm), reach, độ mới → trạng thái (mới nổi / nóng /
                       phổ quát / nguội). Đây là cốt lõi mục tiêu app: TÌM FORMAT MỚI.

Tất cả THUẦN đọc DB, không I/O ngoài.
"""
from __future__ import annotations

import os
import json
import time
import statistics
import math
from collections import defaultdict

from . import db, config

DAY = 86400


def _seeds():
    try:
        data = json.load(open(config.DATA_DIR + os.sep + "niche_seeds.json", encoding="utf-8"))
        return {s["id"]: s for s in data.get("niches", [])}
    except Exception:
        return {}


def _reach_tier(v):
    if v >= 1_000_000:
        return "rất lớn"
    if v >= 200_000:
        return "lớn"
    if v >= 50_000:
        return "vừa"
    if v >= 10_000:
        return "nhỏ"
    return "rất nhỏ"


# ─────────────── NICHE OVERVIEW ───────────────

def niche_overview(market=None, platform=None):
    """Mỗi ngách một scorecard. Trả list sắp theo 'độ hoạt động' (outlier action) giảm dần."""
    c = db.get_conn()
    seeds = _seeds()
    now = int(time.time())
    recent_cut = now - 14 * DAY

    q = """
      SELECT ch.niche nid, ch.market market,
        COUNT(DISTINCT ch.id) channels,
        COUNT(v.id) videos,
        SUM(CASE WHEN v.band='action'  THEN 1 ELSE 0 END) act,
        SUM(CASE WHEN v.band='strong'  THEN 1 ELSE 0 END) strong,
        SUM(CASE WHEN v.band='extreme' THEN 1 ELSE 0 END) extreme,
        SUM(CASE WHEN v.band='watch'   THEN 1 ELSE 0 END) watch,
        SUM(CASE WHEN v.outlier_score>=3 AND v.create_time>? THEN 1 ELSE 0 END) recent,
        MAX(v.cur_views) peak
      FROM channels ch LEFT JOIN videos v ON v.channel_id=ch.id
      WHERE ch.niche<>'' {mk} {pf}
      GROUP BY ch.niche
    """.format(mk=("AND ch.market=?" if market else ""), pf=("AND ch.platform=?" if platform else ""))
    args = [recent_cut] + ([market] if market else []) + ([platform] if platform else [])
    rows = c.execute(q, args).fetchall()

    out = []
    for r in rows:
        nid = r["nid"]
        # reach điển hình = trung vị baseline các kênh trong ngách
        bases = [x[0] for x in c.execute(
            "SELECT MAX(v.baseline) FROM channels ch JOIN videos v ON v.channel_id=ch.id "
            "WHERE ch.niche=? GROUP BY ch.id", (nid,)).fetchall() if x[0]]
        typ_reach = statistics.median(bases) if bases else 0

        # format AI mạnh nhất của ngách
        topfmt = c.execute(
            "SELECT label, reusability FROM formats WHERE key LIKE ? ORDER BY reusability DESC LIMIT 1",
            (nid + ":%",)).fetchone()
        # format cross-cutting phổ biến nhất trong ngách (heuristic)
        topheur = c.execute(
            "SELECT v.format_key fk, COUNT(*) n FROM videos v JOIN channels ch ON v.channel_id=ch.id "
            "WHERE ch.niche=? AND v.format_key<>'' AND v.outlier_score>=3 "
            "GROUP BY v.format_key ORDER BY n DESC LIMIT 1", (nid,)).fetchone()
        # video nóng nhất (outlier cao nhất band action/strong — tái lặp được, tránh extreme noise)
        hot = c.execute(
            "SELECT v.outlier_score sc, v.cur_views vw, v.title ti, v.url, v.band "
            "FROM videos v JOIN channels ch ON v.channel_id=ch.id "
            "WHERE ch.niche=? AND v.band IN ('action','strong') "
            "ORDER BY v.outlier_score DESC LIMIT 1", (nid,)).fetchone()
        ideas = c.execute("SELECT COUNT(*) FROM ideas WHERE niche=? AND status='new'", (nid,)).fetchone()[0]

        out.append({
            "niche_id": nid,
            "name": seeds.get(nid, {}).get("name", nid),
            "market": r["market"] or "",
            "channels": r["channels"] or 0,
            "videos": r["videos"] or 0,
            "bands": {"action": r["act"] or 0, "strong": r["strong"] or 0,
                      "extreme": r["extreme"] or 0, "watch": r["watch"] or 0},
            "outliers": (r["act"] or 0) + (r["strong"] or 0) + (r["extreme"] or 0),
            "recent": r["recent"] or 0,
            "peak_views": r["peak"] or 0,
            "typical_reach": int(typ_reach),
            "reach_tier": _reach_tier(typ_reach),
            "top_format": (topfmt["label"].split("] ", 1)[-1] if topfmt else "") if topfmt else "",
            "top_format_score": topfmt["reusability"] if topfmt else 0,
            "top_heuristic": topheur["fk"] if topheur else "",
            "ideas": ideas,
            "hot_video": ({"score": round(hot["sc"], 1), "views": hot["vw"],
                           "title": hot["ti"] or "", "url": hot["url"] or "",
                           "band": hot["band"]} if hot else None),
        })
    out.sort(key=lambda x: x["bands"]["action"], reverse=True)
    return out


# ─────────────── FORMAT DISTILLATION ───────────────

def _wilson_lower_bound(successes, total, z=1.96):
    """Cận dưới 95% cho tỷ lệ thành công, tránh tin mẫu quá ít."""
    if total <= 0:
        return 0.0
    p = successes / total
    denom = 1 + z * z / total
    centre = p + z * z / (2 * total)
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)
    return max(0.0, (centre - margin) / denom)


def _age_cohort(create_time, now):
    age_days = max(0, now - (create_time or now)) / DAY
    if age_days < 2:
        return "0-2d"
    if age_days < 7:
        return "2-7d"
    if age_days < 30:
        return "8-30d"
    return "30d+"


def _snapshot_velocity_map(c):
    """Tốc độ view thực từ hai snapshot mới nhất của từng video.

    Không dùng views/tuổi-đời ở đây vì đó chỉ là ước lượng. Nếu snapshot quá sát
    nhau hoặc chỉ có một mốc, video không góp vào momentum format.
    """
    rows = c.execute("""
        WITH ranked AS (
          SELECT video_id, ts, views,
                 ROW_NUMBER() OVER (PARTITION BY video_id ORDER BY ts DESC) AS rn
          FROM snapshots
        )
        SELECT newer.video_id,
               (newer.views - older.views) * 3600.0 / (newer.ts - older.ts) AS vph
        FROM ranked newer JOIN ranked older ON newer.video_id=older.video_id
        WHERE newer.rn=1 AND older.rn=2 AND newer.ts>older.ts
    """).fetchall()
    return {r["video_id"]: max(0.0, float(r["vph"] or 0)) for r in rows}


def _format_status(posts, niches, recent14, last_age_days, momentum_ratio, velocity_samples):
    """Trạng thái dựa vào adoption *và* đà view thực, không chỉ ngày đăng."""
    adoption_ratio = (recent14 / posts) if posts else 0
    if last_age_days is not None and last_age_days > 21:
        return "cooling"
    if (recent14 >= 3 and adoption_ratio >= 0.25 and velocity_samples >= 2
            and momentum_ratio is not None and momentum_ratio >= 1.2):
        return "hot"
    if recent14 >= 2 and adoption_ratio >= 0.30:
        return "emerging"
    if niches >= 12:
        return "universal"
    return "steady"


def _evidence_level(channels, posts, channel_adjusted_lift, hit_rate_lower):
    """Mức độ tin cậy: 2 kênh chỉ là tín hiệu để theo dõi, chưa phải green-light."""
    if channels < 3 or posts < 8:
        return "candidate"
    if channel_adjusted_lift >= 1.25 and hit_rate_lower >= 0.15:
        return "proven"
    return "test"


FORMAT_AI_SCHEMA = """
CREATE TABLE IF NOT EXISTS format_ai (
    key            TEXT PRIMARY KEY,
    ai_feasibility TEXT DEFAULT 'vua',   -- cao | vua | thap
    ai_score       INTEGER DEFAULT 50,
    ai_approach    TEXT DEFAULT '',      -- cách làm bằng AI phù hợp nhất
    ai_note        TEXT DEFAULT '',
    ai_howto       TEXT DEFAULT '',
    ai_caveat      TEXT DEFAULT ''
);
"""


def _ensure_format_ai():
    db.get_conn().executescript(FORMAT_AI_SCHEMA)


def upsert_format_ai(key, ai_feasibility="vua", ai_score=50, ai_approach="",
                     ai_note="", ai_howto="", ai_caveat=""):
    _ensure_format_ai()
    with db.tx() as c:
        c.execute("""
            INSERT INTO format_ai (key, ai_feasibility, ai_score, ai_approach, ai_note, ai_howto, ai_caveat)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(key) DO UPDATE SET ai_feasibility=excluded.ai_feasibility,
                ai_score=excluded.ai_score, ai_approach=excluded.ai_approach,
                ai_note=excluded.ai_note, ai_howto=excluded.ai_howto, ai_caveat=excluded.ai_caveat
        """, (key, ai_feasibility, int(ai_score or 0), ai_approach, ai_note, ai_howto, ai_caveat))


def format_distill(market=None, min_score=3.0, ai_only=False, min_ai_share=0, platform=None):
    """Báo cáo chưng cất format/pattern theo bằng chứng.

    Một nhãn text-pattern chỉ là ứng viên format. Báo cáo tính cả bài thất bại,
    giới hạn ảnh hưởng của outlier extreme và yêu cầu số kênh độc lập *sau khi lọc*
    thị trường. Vì vậy đây là công cụ ưu tiên thử nghiệm, không phải máy dự đoán.
    """
    _ensure_format_ai()
    # bảo đảm cờ is_ai đã tính (regex trên tiêu đề) — lười, chỉ chạy 1 lần/tiến trình
    try:
        from . import commerce
        commerce._ensure_ai_flag()
    except Exception:
        pass
    c = db.get_conn()
    now = int(time.time())
    r14, r30 = now - 14 * DAY, now - 30 * DAY
    predicates, args = [], []
    if market:
        predicates.append("ch.market=?")
        args.append(market)
    if platform:
        # không trộn TikTok với YouTube: baseline, hit rate và số kênh độc lập phải cùng nền tảng
        predicates.append("ch.platform=?")
        args.append(platform)
    if ai_only:
        predicates.append("v.is_ai=1")
    where = (" WHERE " + " AND ".join(predicates)) if predicates else ""

    # Cùng population cho baseline kênh, tỷ lệ trúng và snapshot velocity.
    all_rows = [dict(r) for r in c.execute(f"""
        SELECT v.id, v.channel_id, v.format_key, v.format_source, v.format_confidence,
               v.title, v.url, v.outlier_score, v.band, v.cur_views, v.create_time, v.is_ai,
               ch.niche
        FROM videos v JOIN channels ch ON v.channel_id=ch.id {where}
    """, args).fetchall()]
    labeled_rows = [r for r in all_rows if r["format_key"]]
    if not labeled_rows:
        return []

    extreme_threshold = config.OUTLIER_EXTREME

    def is_safe_hit(row):
        score = float(row["outlier_score"] or 0)
        return min_score <= score < extreme_threshold

    def is_any_outlier(row):
        return float(row["outlier_score"] or 0) >= min_score

    # Tỷ lệ nền của từng kênh, được dùng để đo lift thay vì thưởng kênh vốn đã lớn.
    channel_stats = defaultdict(lambda: {"posts": 0, "safe_hits": 0})
    for row in all_rows:
        stat = channel_stats[row["channel_id"]]
        stat["posts"] += 1
        stat["safe_hits"] += int(is_safe_hit(row))

    # Velocity được chuẩn hóa theo median của chính kênh tại cùng cohort tuổi video.
    raw_velocity = _snapshot_velocity_map(c)
    channel_velocity = defaultdict(list)
    for row in all_rows:
        vph = raw_velocity.get(row["id"])
        if vph is not None:
            channel_velocity[(row["channel_id"], _age_cohort(row["create_time"], now))].append(vph)
    channel_velocity_baseline = {
        key: statistics.median(values) for key, values in channel_velocity.items() if values
    }
    # đánh giá AI (do workflow gán)
    ai_meta = {r["key"]: dict(r) for r in c.execute("SELECT * FROM format_ai")}

    grouped = defaultdict(list)
    for row in labeled_rows:
        grouped[row["format_key"]].append(row)

    out = []
    for key, videos in grouped.items():
        channels = {v["channel_id"] for v in videos}
        # Điều kiện độc lập áp dụng sau market/AI filter, không được mượn kênh từ thị trường khác.
        if len(channels) < config.FORMAT_MIN_CHANNELS:
            continue
        niches = sorted({v["niche"] for v in videos if v["niche"]})
        safe_hits = [v for v in videos if is_safe_hit(v)]
        any_outliers = [v for v in videos if is_any_outlier(v)]
        extreme_count = sum(1 for v in videos if float(v["outlier_score"] or 0) >= extreme_threshold)
        posts = len(videos)
        hit_rate = len(safe_hits) / posts
        hit_rate_lower = _wilson_lower_bound(len(safe_hits), posts)

        expected_hits = 0.0
        for video in videos:
            stat = channel_stats[video["channel_id"]]
            others = max(0, stat["posts"] - 1)
            if others:
                expected_hits += (stat["safe_hits"] - int(is_safe_hit(video))) / others
        channel_lift = (len(safe_hits) / expected_hits) if expected_hits > 0 else 0.0

        capped_scores = [min(float(v["outlier_score"] or 0), extreme_threshold) for v in videos]
        robust_score = statistics.median(capped_scores) if capped_scores else 0.0
        view_population = safe_hits or videos
        med_views = int(statistics.median([v["cur_views"] or 0 for v in view_population])) if view_population else 0
        last_ct = max((v["create_time"] or 0 for v in videos), default=0)
        last_age = int((now - last_ct) / DAY) if last_ct else None
        recent14 = sum(1 for v in videos if (v["create_time"] or 0) > r14)
        recent30 = sum(1 for v in videos if (v["create_time"] or 0) > r30)

        velocity_ratios = []
        for video in videos:
            if (video["create_time"] or 0) <= r14:
                continue
            vph = raw_velocity.get(video["id"])
            baseline_vph = channel_velocity_baseline.get(
                (video["channel_id"], _age_cohort(video["create_time"], now)))
            if vph is not None and baseline_vph and baseline_vph > 0:
                velocity_ratios.append(min(10.0, vph / baseline_vph))
        momentum_ratio = statistics.median(velocity_ratios) if velocity_ratios else None
        status = _format_status(posts, len(niches), recent14, last_age,
                                momentum_ratio, len(velocity_ratios))
        evidence = _evidence_level(len(channels), posts, channel_lift, hit_rate_lower)
        example = max(safe_hits, key=lambda v: float(v["outlier_score"] or 0), default=None)
        ai_count = sum(1 for v in videos if v["is_ai"])
        ai_share = round(100 * ai_count / posts)
        sources = {v["format_source"] or "text_pattern" for v in videos}
        source = next(iter(sources)) if len(sources) == 1 else "mixed"
        meta = ai_meta.get(key, {})
        out.append({
            "format": key,
            "format_source": source,
            "posts": posts,
            "videos": len(safe_hits),
            "outliers": len(any_outliers),
            "extreme": extreme_count,
            "hit_rate": round(100 * hit_rate, 1),
            "hit_rate_lower": round(100 * hit_rate_lower, 1),
            "channel_lift": round(channel_lift, 2),
            "evidence": evidence,
            "ai_videos": ai_count,
            "ai_share": ai_share,
            "channels": len(channels),
            "niches": len(niches),
            "niche_list": niches,
            "avg_score": round(robust_score, 1),
            "max_score": round(max((float(v["outlier_score"] or 0) for v in videos), default=0), 1),
            "peak_views": max((v["cur_views"] or 0 for v in videos), default=0),
            "median_views": med_views,
            "reach_tier": _reach_tier(med_views),
            "recent14": recent14,
            "recent30": recent30,
            "last_age_days": last_age,
            "momentum_ratio": round(momentum_ratio, 2) if momentum_ratio is not None else None,
            "velocity_samples": len(velocity_ratios),
            "status": status,
            # đánh giá khả thi AI (workflow gán)
            "ai_feasibility": meta.get("ai_feasibility", ""),
            "ai_score": meta.get("ai_score", 0),
            "ai_approach": meta.get("ai_approach", ""),
            "ai_note": meta.get("ai_note", ""),
            "ai_howto": meta.get("ai_howto", ""),
            "ai_caveat": meta.get("ai_caveat", ""),
            "example": ({"title": example["title"] or "", "url": example["url"] or "",
                         "score": round(example["outlier_score"], 1), "views": example["cur_views"]} if example else None),
        })
    if min_ai_share:
        out = [f for f in out if f["ai_share"] >= min_ai_share]
    # Sắp theo độ tin cậy trước, sau đó mới tới độ mới/độ phủ.
    rank = {"hot": 0, "emerging": 1, "universal": 2, "steady": 3, "cooling": 4}
    evidence_rank = {"proven": 0, "test": 1, "candidate": 2}
    if ai_only or min_ai_share:
        out.sort(key=lambda x: (-(x["ai_score"] or 0), evidence_rank.get(x["evidence"], 9),
                                -x["ai_share"], -x["channel_lift"]))
    else:
        out.sort(key=lambda x: (evidence_rank.get(x["evidence"], 9), rank.get(x["status"], 9),
                                -(x["momentum_ratio"] or 0), -x["channel_lift"], -x["channels"]))
    return out


def distill_summary(market=None, ai_only=False, min_ai_share=0, platform=None):
    """Vài con số headline cho đầu trang chưng cất."""
    fmts = format_distill(market=market, ai_only=ai_only, min_ai_share=min_ai_share, platform=platform)
    return {
        "total_formats": len(fmts),
        "universal": sum(1 for f in fmts if f["niches"] >= 8),
        "emerging": sum(1 for f in fmts if f["status"] in ("emerging", "hot")),
        "cross_niche_max": max((f["niches"] for f in fmts), default=0),
        "proven": sum(1 for f in fmts if f["evidence"] == "proven"),
        "ai_high": sum(1 for f in fmts if f["ai_feasibility"] == "cao"),
        "formats": fmts,
    }
