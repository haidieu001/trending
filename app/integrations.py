# -*- coding: utf-8 -*-
"""Tích hợp đầu ra: xuất báo cáo + gửi ý tưởng sang KICH BAN (Veo 3 Auto).

Hai đường ra theo lựa chọn của người dùng ('cả hai'):
  1. export_report()   — xuất báo cáo trend (Markdown + JSON + CSV) để tự dùng.
  2. send_to_kichban() — gọi API /api/scripts/generate của KICH BAN với {niche_id, prompt}
                         để tự sinh kịch bản từ ý tưởng đã duyệt.

KICH BAN không bắt buộc chạy: nếu không kết nối được, chỉ báo lỗi, không làm hỏng app.
"""
from __future__ import annotations

import os
import csv
import json
import time

import requests

from . import db, config


# ─────────────── KICH BAN niches (đọc để map) ───────────────

def list_kichban_niches():
    """Đọc niches có sẵn của KICH BAN (id + tên) để map ý tưởng → niche khi gửi."""
    out = []
    base = config.KICHBAN_NICHES_DIR
    if not os.path.isdir(base):
        return out
    for nid in os.listdir(base):
        d = os.path.join(base, nid)
        cfg = os.path.join(d, "config.json")
        if not os.path.isdir(d) or nid.startswith("_") or not os.path.exists(cfg):
            continue
        try:
            with open(cfg, "r", encoding="utf-8") as f:
                c = json.load(f)
            out.append({"id": nid, "name": c.get("name", nid),
                        "lang": c.get("lang", ""), "mode": c.get("mode", "")})
        except Exception:
            continue
    out.sort(key=lambda x: x["name"].lower())
    return out


def send_to_kichban(idea_id, niche_id, api_base=None, extra_context="") -> dict:
    """Gửi 1 ý tưởng sang KICH BAN để sinh kịch bản.

    Ghép prompt từ ý tưởng (format + hook + first_2s + idea) thành 'chủ đề' cho KICH BAN.
    """
    idea = db.get_idea(idea_id)
    if not idea:
        return {"ok": False, "error": "không tìm thấy ý tưởng"}
    api_base = api_base or config.load_settings().get("kichban_api_base", config.KICHBAN_API_BASE)

    prompt = _build_prompt_from_idea(idea, extra_context)
    try:
        r = requests.post(f"{api_base}/api/scripts/generate",
                          json={"niche_id": niche_id, "prompt": prompt, "script_count": 1},
                          timeout=180)
        ok = r.status_code == 200
        data = {}
        try:
            data = r.json()
        except Exception:
            pass
        if ok and (data.get("ok", True) is not False):
            db.update_idea_status(idea_id, "sent_kichban", kichban_niche=niche_id)
            return {"ok": True, "response": data, "prompt": prompt}
        return {"ok": False, "error": f"KICH BAN trả {r.status_code}: {data.get('error', r.text[:200])}",
                "prompt": prompt}
    except requests.exceptions.ConnectionError:
        return {"ok": False, "error": f"Không kết nối được KICH BAN ({api_base}). Mở Veo 3 Auto trước.",
                "prompt": prompt}
    except Exception as e:
        return {"ok": False, "error": f"lỗi: {e}", "prompt": prompt}


def _build_prompt_from_idea(idea, extra=""):
    parts = []
    if idea.get("format_label"):
        parts.append(f"FORMAT: {idea['format_label']}")
    if idea.get("hook"):
        parts.append(f"HOOK (≤8 từ): {idea['hook']}")
    if idea.get("first_2s"):
        parts.append(f"HÌNH ẢNH 2 GIÂY ĐẦU: {idea['first_2s']}")
    if idea.get("idea"):
        parts.append(f"Ý TƯỞNG: {idea['idea']}")
    if idea.get("format_key"):
        row = db.get_conn().execute("SELECT recipe_json FROM formats WHERE key=?", (idea["format_key"],)).fetchone()
        if row and row["recipe_json"]:
            try:
                recipe = json.loads(row["recipe_json"])
                parts.append("FORMAT DNA (bắt buộc chuyển thành beat sheet theo timeline, không sao chép ví dụ nguồn):\n" +
                             json.dumps(recipe, ensure_ascii=False, indent=2))
            except (ValueError, TypeError):
                pass
    parts.append("ĐẦU RA: adaptation plan → beat sheet có thời gian → lời thoại, hình ảnh, text/dựng cho từng beat → payoff → kiểm tra originality.")
    if extra:
        parts.append(extra)
    return "\n".join(parts)


def build_prompt_preview(idea_id, extra=""):
    idea = db.get_idea(idea_id)
    return _build_prompt_from_idea(idea, extra) if idea else ""


# ─────────────── Export báo cáo ───────────────

def export_report(market=None, min_score=None, fmt="md") -> dict:
    """Xuất báo cáo outlier + format vào exports/. fmt: 'md' | 'json' | 'csv'."""
    min_score = min_score if min_score is not None else config.OUTLIER_ACTION_MIN
    outliers = db.top_outliers(limit=300, market=market, min_score=min_score)
    formats = db.list_formats()
    ts = time.strftime("%Y%m%d_%H%M%S")
    tag = market or "all"
    base = os.path.join(config.EXPORT_DIR, f"trend_report_{tag}_{ts}")

    if fmt == "json":
        path = base + ".json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"generated": ts, "market": tag, "outliers": outliers,
                       "formats": formats}, f, ensure_ascii=False, indent=2)
    elif fmt == "csv":
        path = base + ".csv"
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["outlier_score", "band", "market", "niche", "channel", "views",
                        "format_key", "title", "url"])
            for o in outliers:
                w.writerow([round(o["outlier_score"], 1), o["band"], o.get("channel_market", ""),
                            o.get("channel_niche", ""), o.get("channel_name", ""), o["cur_views"],
                            o.get("format_key", ""), (o["title"] or "")[:120], o["url"]])
    else:  # markdown
        path = base + ".md"
        with open(path, "w", encoding="utf-8") as f:
            f.write(_render_markdown(tag, outliers, formats))
    return {"ok": True, "path": path, "outliers": len(outliers), "formats": len(formats)}


def _render_markdown(tag, outliers, formats):
    lines = [f"# Báo cáo Trend — {tag} — {time.strftime('%Y-%m-%d %H:%M')}", ""]
    lines.append(f"Tổng outlier (score ≥ {config.OUTLIER_ACTION_MIN}): **{len(outliers)}**  |  "
                 f"Format lặp: **{len(formats)}**\n")

    if formats:
        lines.append("## Format đang lặp trên nhiều kênh (tín hiệu mạnh nhất)\n")
        lines.append("| Format | Số kênh | Thị trường |")
        lines.append("|---|---|---|")
        for fm in formats:
            lines.append(f"| {fm['label'] or fm['key']} | {fm['channel_count']} | {fm['markets']} |")
        lines.append("")

    lines.append("## Video outlier (theo trung vị kênh)\n")
    lines.append("| Score | Dải | TT | Kênh | Views | Format | Tiêu đề |")
    lines.append("|---|---|---|---|---|---|---|")
    band_vi = {"extreme": "⚠️cực đại", "strong": "🔥mạnh", "action": "✅làm được",
               "watch": "👀theo dõi", "noise": "—"}
    for o in outliers[:120]:
        title = (o["title"] or "").replace("|", "/")[:70]
        lines.append(f"| {o['outlier_score']:.1f}x | {band_vi.get(o['band'], o['band'])} | "
                     f"{o.get('channel_market','')} | {o.get('channel_name','') or o['channel_id']} | "
                     f"{o['cur_views']:,} | {o.get('format_key','')} | [{title}]({o['url']}) |")
    lines.append("\n---\n*Outlier Score = views / trung vị kênh (cùng định dạng). "
                 "3–10x = vùng hành động; ≥20x thường do yếu tố ngoại lai, cần kiểm tra.*")
    return "\n".join(lines)
