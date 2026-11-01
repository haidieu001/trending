# -*- coding: utf-8 -*-
"""Khám phá kênh YouTube theo ngách → nạp watchlist (platform='youtube').

Đọc data/niche_seeds.json, chỉ lấy ngách có "platform": "youtube". Với mỗi từ khóa,
tìm trên trang kết quả YouTube bằng yt-dlp (không tốn quota API), gom kênh theo tổng
lượt xem video khớp, thêm top N kênh mỗi ngách vào watchlist. Sau đó chạy thu thập
(pipeline) như kênh TikTok: baseline trung vị cùng định dạng, outlier, chưng cất pattern.
"""
from __future__ import annotations

import time

from . import db
from .collectors.youtube import discover_channels
from .discover import load_seeds


def youtube_seeds(niche_ids=None):
    seeds = [s for s in load_seeds() if s.get("platform") == "youtube"]
    if niche_ids:
        seeds = [s for s in seeds if s["id"] in set(niche_ids)]
    return seeds


def run_youtube_discovery(niche_ids=None, top_per_niche=8, per_keyword=60, log=print):
    """Chạy đồng bộ (CLI). Trả {ok, added, by_niche}."""
    seeds = youtube_seeds(niche_ids)
    if not seeds:
        return {"ok": False, "error": "niche_seeds.json chưa có ngách nào platform=youtube"}
    seen_global = {c["id"] for c in db.list_channels()}
    by_niche, total = {}, 0
    for s in seeds:
        nid, market = s["id"], s.get("market", "US")
        exclude = {x.lower() for x in s.get("exclude_channels", [])}
        log(f"  🧭 [{s.get('name', nid)}] ({market})")
        agg: dict[str, dict] = {}
        for kw in s.get("keywords", []):
            for c in discover_channels(kw, limit=per_keyword, log=log):
                a = agg.setdefault(c["channel_id"], dict(c, hits=0, total_views=0))
                a["hits"] += c["hits"]
                a["total_views"] += c["total_views"]
            time.sleep(0.5)
        cands = sorted(agg.values(), key=lambda a: -a["total_views"])
        added = 0
        for c in cands:
            if added >= top_per_niche:
                break
            cid = f"youtube:{c['channel_id']}"
            if cid in seen_global or c["name"].lower() in exclude:
                continue
            db.upsert_channel(cid, "youtube", c["channel_id"], market=market, niche=nid,
                              display_name=c["name"], url=f"https://www.youtube.com/channel/{c['channel_id']}",
                              note="auto-discovered (youtube)")
            seen_global.add(cid)
            added += 1
        by_niche[nid] = {"added": added, "candidates": len(cands)}
        total += added
        log(f"    ✅ thêm {added} kênh (từ {len(cands)} ứng viên)")
    return {"ok": True, "added": total, "by_niche": by_niche}
