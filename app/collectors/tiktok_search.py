# -*- coding: utf-8 -*-
"""Tìm kiếm TikTok theo TỪ KHÓA → khám phá kênh + video hot cho một ngách.

Khác adapter profile (lấy video của 1 kênh đã biết), collector này phục vụ giai đoạn
KHÁM PHÁ: chưa biết kênh nào → search từ khóa ngách → gom video theo tác giả →
xếp hạng kênh ứng viên (tổng view trong ngách) → nạp vào watchlist.

Cơ chế: chặn response /api/search/item/full/ bằng CDP Fetch domain (giống KICH BAN).
"""
from __future__ import annotations

import json
import urllib.parse

from .chrome_cdp import ChromeManager, CDPTab

SEARCH_PATTERN = "*/api/search/*/full/*"   # bắt cả /item/full/ và /general/full/


def _num(v):
    try:
        return int(v)
    except Exception:
        try:
            return int(float(v))
        except Exception:
            return 0


def parse_search_bodies(bodies):
    """list body JSON search → list node video thô (khử trùng lặp theo id)."""
    seen, nodes = set(), []
    for raw in bodies:
        try:
            o = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            continue
        lst = o.get("item_list") or o.get("data") or o.get("itemList") or []
        if not isinstance(lst, list):
            continue
        for it in lst:
            node = it.get("item") if isinstance(it, dict) and "item" in it else it
            if not isinstance(node, dict):
                continue
            vid = str(node.get("id") or "")
            if not vid or vid in seen:
                continue
            seen.add(vid)
            nodes.append(node)
    return nodes


def node_author(node):
    au = node.get("author") or {}
    return (au.get("uniqueId") or au.get("unique_id") or "",
            au.get("nickname") or "")


class TikTokSearchCollector:
    """Tìm kiếm nhiều từ khóa → gom kênh ứng viên cho ngách."""

    def __init__(self, chrome: ChromeManager = None, log=None):
        self.chrome = chrome or ChromeManager()
        self.log = log or (lambda m: None)

    def _search_one(self, keyword, max_scroll=4, scroll_delay=1.6):
        url = "https://www.tiktok.com/search/video?q=" + urllib.parse.quote(keyword)
        tid, ws_url = self.chrome.open_tab()
        try:
            tab = CDPTab(ws_url)
            bodies = tab.collect_api_bodies(url, SEARCH_PATTERN,
                                            max_scroll=max_scroll, scroll_delay=scroll_delay)
            tab.close()
        finally:
            self.chrome.close_tab(tid)
        return parse_search_bodies(bodies)

    def discover_channels(self, keywords, market="", max_scroll=4, top_n=15,
                          min_video_views=30_000):
        """Search các từ khóa → xếp hạng KÊNH ứng viên theo tổng view video trong ngách.

        Trả {ok, channels:[{handle, nickname, niche_views, video_count, top_view}], videos_scanned}.
        """
        try:
            self.chrome.ensure_started(self.log)
        except Exception as e:
            return {"ok": False, "error": f"Chrome: {e}", "channels": []}

        by_author = {}
        scanned = 0
        for kw in keywords:
            self.log(f"    🔎 search '{kw[:30]}'")
            try:
                nodes = self._search_one(kw, max_scroll=max_scroll)
            except Exception as e:
                self.log(f"      ✗ {e}")
                continue
            scanned += len(nodes)
            for n in nodes:
                handle, nick = node_author(n)
                if not handle:
                    continue
                st = n.get("stats") or {}
                views = _num(st.get("playCount") or st.get("play_count"))
                if views < min_video_views:
                    continue
                g = by_author.setdefault(handle, {
                    "handle": handle, "nickname": nick, "niche_views": 0,
                    "video_count": 0, "top_view": 0})
                g["niche_views"] += views
                g["video_count"] += 1
                g["top_view"] = max(g["top_view"], views)
                if nick and not g["nickname"]:
                    g["nickname"] = nick

        # xếp hạng: kênh có nhiều view TRONG NGÁCH = liên quan & đang nổi
        channels = sorted(by_author.values(),
                          key=lambda x: x["niche_views"], reverse=True)[:top_n]
        return {"ok": True, "channels": channels, "videos_scanned": scanned,
                "candidates": len(by_author)}
