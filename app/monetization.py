# -*- coding: utf-8 -*-
"""Module KIẾM TIỀN — nghiên cứu, so sánh, đánh giá & lên phương án cho từng cách kiếm tiền
từ các nền tảng (video / hình ảnh / bài viết).

Khác 2 module kia (trend, commerce) vốn scrape TikTok: đây là CƠ SỞ TRI THỨC. Dữ liệu được
nghiên cứu thật (web) rồi nạp vào bảng `monetization`, kèm:
  - cơ chế, điều kiện, cách nhận tiền, tỷ lệ/RPM thực tế
  - VN có dùng được không (rất nhiều chương trình chặn VN)
  - ai_friendly: chính sách với nội dung AI (YouTube 'inauthentic content', stock cấm AI…)
  - fit: mức phù hợp với NĂNG LỰC CỦA USER (sản xuất video AI faceless quy mô lớn, VN+US)
  - action_plan: các bước thực hiện cụ thể

fit_score tính TỰ ĐỘNG (thuần, test được) từ các thuộc tính → không phụ thuộc cảm tính AI.
"""
from __future__ import annotations

import json

from . import db

# ─────────────── Hồ sơ năng lực của user (dùng để chấm fit) ───────────────
USER_PROFILE = {
    "has_ai_video_pipeline": True,    # VEO3_PRO + KICH BAN: sản xuất video AI hàng loạt
    "faceless": True,                 # không lên hình
    "markets": ["VN", "US"],
    "based_in": "VN",                 # ảnh hưởng điều kiện & cách nhận tiền
    "does_tiktok_shop": True,         # đã bán hàng qua video drama
    "can_write_articles": True,       # có AI viết
    "can_make_images": True,          # có AI ảnh
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS monetization (
    id            TEXT PRIMARY KEY,
    name          TEXT DEFAULT '',
    platform      TEXT DEFAULT '',
    content_type  TEXT DEFAULT '',   -- video | image | article | mixed
    category      TEXT DEFAULT '',   -- ad_share | affiliate | direct_sale | service | asset_sale | gift | flip
    how_it_works  TEXT DEFAULT '',
    requirements  TEXT DEFAULT '[]', -- JSON list
    vn_eligible   TEXT DEFAULT 'unknown',  -- yes | no | partial | unknown
    vn_note       TEXT DEFAULT '',
    payout        TEXT DEFAULT '',
    rate_note     TEXT DEFAULT '',
    income_low    INTEGER DEFAULT 0,       -- USD/tháng thực tế (thấp)
    income_high   INTEGER DEFAULT 0,       -- USD/tháng thực tế (cao)
    effort        INTEGER DEFAULT 3,       -- 1 (nhẹ) .. 5 (nặng)
    time_to_first TEXT DEFAULT '',
    ai_friendly   INTEGER DEFAULT 50,      -- 0-100 (chính sách với nội dung AI)
    risk          TEXT DEFAULT '',
    action_plan   TEXT DEFAULT '[]',       -- JSON list bước
    sources       TEXT DEFAULT '[]',       -- JSON list url
    fit_score     INTEGER DEFAULT 0,
    fit_reason    TEXT DEFAULT '',
    status        TEXT DEFAULT 'new',      -- new | trying | doing | rejected
    researched_at INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_monet_fit ON monetization(fit_score DESC);
"""


def init_db():
    conn = db.get_conn()
    conn.executescript(SCHEMA)
    conn.commit()


# ─────────────── Danh mục phương thức cần nghiên cứu ───────────────
# Chọn theo đúng năng lực user: video AI faceless + ảnh AI + bài viết AI, thị trường VN & US.
METHODS = [
    # — VIDEO —
    {"id": "tiktok_creator_rewards", "name": "TikTok Creator Rewards Program",
     "platform": "TikTok", "content_type": "video", "category": "ad_share"},
    {"id": "tiktok_shop_affiliate", "name": "TikTok Shop Affiliate (hoa hồng)",
     "platform": "TikTok", "content_type": "video", "category": "affiliate"},
    {"id": "tiktok_live_gift", "name": "TikTok LIVE (quà tặng)",
     "platform": "TikTok", "content_type": "video", "category": "gift"},
    {"id": "youtube_shorts_ads", "name": "YouTube Partner Program — Shorts",
     "platform": "YouTube", "content_type": "video", "category": "ad_share"},
    {"id": "youtube_long_ads", "name": "YouTube Partner Program — video dài",
     "platform": "YouTube", "content_type": "video", "category": "ad_share"},
    {"id": "youtube_shopping", "name": "YouTube Shopping affiliate",
     "platform": "YouTube", "content_type": "video", "category": "affiliate"},
    {"id": "facebook_reels_bonus", "name": "Facebook Content Monetization (Reels)",
     "platform": "Facebook", "content_type": "video", "category": "ad_share"},
    {"id": "instagram_reels", "name": "Instagram Reels / bonus",
     "platform": "Instagram", "content_type": "video", "category": "ad_share"},
    {"id": "brand_deals", "name": "Brand deal / video tài trợ",
     "platform": "Đa nền tảng", "content_type": "video", "category": "service"},
    {"id": "video_service", "name": "Làm video thuê (dịch vụ sản xuất)",
     "platform": "B2B", "content_type": "video", "category": "service"},
    {"id": "channel_flip", "name": "Bán kênh (channel flipping)",
     "platform": "Đa nền tảng", "content_type": "video", "category": "flip"},
    {"id": "shopee_affiliate", "name": "Shopee Affiliate (VN)",
     "platform": "Shopee", "content_type": "video", "category": "affiliate"},
    # — ẢNH —
    {"id": "stock_media", "name": "Bán ảnh/video stock (Adobe Stock, Shutterstock)",
     "platform": "Stock", "content_type": "image", "category": "asset_sale"},
    {"id": "print_on_demand", "name": "Print-on-demand (Redbubble, Merch, Etsy)",
     "platform": "POD", "content_type": "image", "category": "asset_sale"},
    # — BÀI VIẾT / SỐ HÓA —
    {"id": "blog_adsense", "name": "Blog + Google AdSense",
     "platform": "Web", "content_type": "article", "category": "ad_share"},
    {"id": "digital_products", "name": "Bán sản phẩm số (prompt pack, template, khóa học)",
     "platform": "Gumroad/Web", "content_type": "mixed", "category": "direct_sale"},
]


# ─────────────── Chấm fit (THUẦN — test được) ───────────────

def compute_fit(m: dict, profile: dict = None) -> tuple[int, str]:
    """Chấm mức phù hợp 0-100 với năng lực user + lý do.

    Trọng số: VN dùng được (quan trọng nhất — nhiều chương trình chặn VN) > chính sách AI
    > thu nhập tiềm năng > công sức > tốc độ ra tiền.
    """
    p = profile or USER_PROFILE
    score = 0.0
    reasons = []

    # 1. VN có dùng được không (0-30)
    vn = (m.get("vn_eligible") or "unknown").lower()
    if vn == "yes":
        score += 30
    elif vn == "partial":
        score += 15
        reasons.append("VN chỉ dùng được một phần")
    elif vn == "no":
        score += 0
        reasons.append("❌ VN không dùng được trực tiếp")
    else:
        score += 8

    # 2. Chính sách với nội dung AI (0-25) — user làm video AI hàng loạt
    ai = int(m.get("ai_friendly") or 50)
    score += ai * 0.25
    if ai <= 30:
        reasons.append("⚠ Chính sách siết nội dung AI/hàng loạt")
    elif ai >= 75:
        reasons.append("✅ Thân thiện nội dung AI")

    # 3. Thu nhập tiềm năng (0-20) — thang log để 100$ vs 10000$ không lệch quá
    import math
    hi = int(m.get("income_high") or 0)
    if hi > 0:
        score += min(math.log10(hi + 1) / 4.5 * 20, 20)

    # 4. Công sức (0-15) — nhẹ hơn = điểm cao hơn
    eff = int(m.get("effort") or 3)
    score += (5 - eff) / 4 * 15

    # 5. Tận dụng được pipeline sẵn có (0-10)
    ct = (m.get("content_type") or "").lower()
    if ct in ("video", "mixed") and p.get("has_ai_video_pipeline"):
        score += 10
        reasons.append("✅ Tận dụng thẳng pipeline video AI sẵn có")
    elif ct == "image" and p.get("can_make_images"):
        score += 5
    elif ct == "article" and p.get("can_write_articles"):
        score += 5

    # phạt: cần lên hình / cần mặt thật
    if m.get("needs_face") and p.get("faceless"):
        score -= 12
        reasons.append("⚠ Cần lên hình — trái mô hình faceless")

    return max(0, min(100, int(round(score)))), " · ".join(reasons)


# ─────────────── Ghi/đọc ───────────────

def upsert_method(m: dict):
    init_db()
    fit, reason = compute_fit(m)
    import time
    with db.tx() as c:
        c.execute("""
            INSERT INTO monetization (id, name, platform, content_type, category, how_it_works,
                requirements, vn_eligible, vn_note, payout, rate_note, income_low, income_high,
                effort, time_to_first, ai_friendly, risk, action_plan, sources, fit_score,
                fit_reason, researched_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name, platform=excluded.platform, content_type=excluded.content_type,
                category=excluded.category, how_it_works=excluded.how_it_works,
                requirements=excluded.requirements, vn_eligible=excluded.vn_eligible,
                vn_note=excluded.vn_note, payout=excluded.payout, rate_note=excluded.rate_note,
                income_low=excluded.income_low, income_high=excluded.income_high,
                effort=excluded.effort, time_to_first=excluded.time_to_first,
                ai_friendly=excluded.ai_friendly, risk=excluded.risk,
                action_plan=excluded.action_plan, sources=excluded.sources,
                fit_score=excluded.fit_score, fit_reason=excluded.fit_reason,
                researched_at=excluded.researched_at
        """, (m["id"], m.get("name", ""), m.get("platform", ""), m.get("content_type", ""),
              m.get("category", ""), m.get("how_it_works", ""),
              json.dumps(m.get("requirements", []), ensure_ascii=False),
              m.get("vn_eligible", "unknown"), m.get("vn_note", ""), m.get("payout", ""),
              m.get("rate_note", ""), int(m.get("income_low") or 0), int(m.get("income_high") or 0),
              int(m.get("effort") or 3), m.get("time_to_first", ""),
              int(m.get("ai_friendly") or 50), m.get("risk", ""),
              json.dumps(m.get("action_plan", []), ensure_ascii=False),
              json.dumps(m.get("sources", []), ensure_ascii=False),
              fit, reason, int(time.time())))
    return fit


def _row(r):
    d = dict(r)
    for k in ("requirements", "action_plan", "sources"):
        try:
            d[k] = json.loads(d.get(k) or "[]")
        except Exception:
            d[k] = []
    return d


def list_methods(content_type=None, status=None, vn_only=False):
    init_db()
    q = "SELECT * FROM monetization WHERE 1=1"
    args = []
    if content_type:
        q += " AND content_type=?"; args.append(content_type)
    if status:
        q += " AND status=?"; args.append(status)
    if vn_only:
        q += " AND vn_eligible IN ('yes','partial')"
    q += " ORDER BY fit_score DESC"
    return [_row(r) for r in db.get_conn().execute(q, args)]


def get_method(mid):
    init_db()
    r = db.get_conn().execute("SELECT * FROM monetization WHERE id=?", (mid,)).fetchone()
    return _row(r) if r else None


def set_status(mid, status):
    with db.tx() as c:
        c.execute("UPDATE monetization SET status=? WHERE id=?", (status, mid))


def summary():
    init_db()
    c = db.get_conn()
    n = c.execute("SELECT COUNT(*) FROM monetization").fetchone()[0]
    vn_ok = c.execute("SELECT COUNT(*) FROM monetization WHERE vn_eligible='yes'").fetchone()[0]
    ai_ok = c.execute("SELECT COUNT(*) FROM monetization WHERE ai_friendly>=70").fetchone()[0]
    top = c.execute("SELECT name, fit_score FROM monetization ORDER BY fit_score DESC LIMIT 1").fetchone()
    return {
        "total": n,
        "vn_eligible": vn_ok,
        "ai_friendly": ai_ok,
        "top_method": (top["name"] if top else ""),
        "top_fit": (top["fit_score"] if top else 0),
        "researched": c.execute("SELECT COUNT(*) FROM monetization WHERE researched_at>0").fetchone()[0],
    }
