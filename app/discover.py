# -*- coding: utf-8 -*-
"""Khám phá kênh theo ngách KICH BAN → nạp watchlist.

Đọc data/niche_seeds.json, với mỗi ngách search từ khóa TikTok, tìm kênh ứng viên,
thêm top N kênh (khử trùng lặp toàn cục) vào watchlist tagged theo niche_id + market.
Có STATE riêng để dashboard theo dõi.
"""
from __future__ import annotations

import os
import json
import time
import threading

from . import db, config, pipeline
from .collectors.tiktok_search import TikTokSearchCollector

STATE = {
    "running": False,
    "phase": "",
    "current": "",
    "done": 0,
    "total": 0,
    "added": 0,
    "log": [],
    "started_at": 0,
    "finished_at": 0,
    "by_niche": {},     # niche_id -> {added, candidates}
}


def _log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    STATE["log"].append(line)
    if len(STATE["log"]) > 200:
        STATE["log"] = STATE["log"][-200:]
    print(line, flush=True)


def load_seeds():
    try:
        with open(config.DATA_DIR + os.sep + "niche_seeds.json", "r", encoding="utf-8") as f:
            return json.load(f).get("niches", [])
    except Exception:
        return []


def run_discovery(niche_ids=None, top_per_niche=6, max_scroll=3):
    """Chạy khám phá cho các ngách trong seed (hoặc tập con). 1 thread, cập nhật STATE."""
    if STATE["running"]:
        return {"ok": False, "error": "đang khám phá rồi"}
    seeds = [s for s in load_seeds() if s.get("platform", "tiktok") == "tiktok"]
    if niche_ids:
        seeds = [s for s in seeds if s["id"] in set(niche_ids)]
    if not seeds:
        return {"ok": False, "error": "không có ngách nào trong niche_seeds.json"}

    def worker():
        STATE.update(running=True, phase="discovering", done=0, total=len(seeds),
                     added=0, started_at=int(time.time()), finished_at=0,
                     by_niche={}, log=[])
        _log(f"▶ Khám phá kênh cho {len(seeds)} ngách…")
        chrome = pipeline.get_chrome()
        col = TikTokSearchCollector(chrome, log=_log)
        seen_global = {c["id"] for c in db.list_channels()}   # khử trùng lặp với watchlist hiện có

        for s in seeds:
            nid, market = s["id"], s.get("market", "")
            STATE["current"] = s.get("name", nid)
            _log(f"  🧭 [{s.get('name', nid)}] ({market})")
            try:
                res = col.discover_channels(s.get("keywords", []), market=market,
                                            max_scroll=max_scroll, top_n=top_per_niche * 2)
            except Exception as e:
                _log(f"    ✗ lỗi: {e}")
                STATE["done"] += 1
                continue

            added = 0
            for c in res.get("channels", []):
                if added >= top_per_niche:
                    break
                handle = "@" + c["handle"].lstrip("@")
                cid = f"tiktok:{handle}"
                if cid in seen_global:
                    continue
                db.upsert_channel(cid, "tiktok", handle, market=market, niche=nid,
                                  display_name=c.get("nickname", ""),
                                  url=f"https://www.tiktok.com/{handle}",
                                  note="auto-discovered")
                seen_global.add(cid)
                added += 1
            STATE["added"] += added
            STATE["by_niche"][nid] = {"added": added, "candidates": res.get("candidates", 0)}
            _log(f"    ✅ thêm {added} kênh (từ {res.get('candidates', 0)} ứng viên)")
            STATE["done"] += 1
            time.sleep(0.8)

        STATE.update(running=False, phase="done", finished_at=int(time.time()), current="")
        _log(f"■ Xong. Thêm tổng {STATE['added']} kênh mới vào watchlist.")

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True, "total": len(seeds)}


def seeds_summary():
    seeds = load_seeds()
    return {
        "total_niches": len(seeds),
        "markets": sorted({s.get("market", "") for s in seeds}),
        "niches": [{"id": s["id"], "name": s.get("name", s["id"]),
                    "market": s.get("market", ""), "keywords": s.get("keywords", [])}
                   for s in seeds],
    }
