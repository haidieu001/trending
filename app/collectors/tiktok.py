# -*- coding: utf-8 -*-
"""Adapter TikTok — lấy view TỪNG VIDEO của một kênh (để tính outlier theo trung vị).

Cơ chế (đã kiểm chứng chạy được, miễn phí):
  - Mở trang profile https://www.tiktok.com/@handle bằng Chrome THẬT (không headless).
  - TikTok tải danh sách video qua XHR /api/post/item_list (mỗi trang ~30 video kèm
    stats.playCount). Ta chặn response này bằng CDP Fetch domain và đọc thẳng.
  - Cuộn để nạp thêm trang → gộp, khử trùng lặp theo video id.

Chuẩn hóa mỗi video về RawVideo (views, likes, create_time, desc, url...).
Ở TikTok mọi video coi là 1 định dạng 'tiktok' (đều là short dọc) → baseline không lẫn.
"""
from __future__ import annotations

import json
import time

from .base import CollectorAdapter, CollectResult, RawVideo
from .chrome_cdp import ChromeManager, CDPTab


ITEM_LIST_PATTERN = "*/api/post/item_list/*"
CDP_MAX_ATTEMPTS = 3      # 1 lần đầu + 2 lần thử lại khi socket CDP gãy
CDP_RETRY_DELAY_S = 3.0


def _num(v):
    try:
        return int(v)
    except Exception:
        try:
            return int(float(v))
        except Exception:
            return 0


def parse_item_list_bodies(bodies):
    """list body JSON (/api/post/item_list) → list node video thô, khử trùng lặp."""
    seen = set()
    nodes = []
    for raw in bodies:
        try:
            o = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            continue
        lst = o.get("itemList") or o.get("item_list") or []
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


def node_to_rawvideo(node, channel_id, handle):
    st = node.get("stats") or node.get("statsV2") or {}
    vid = str(node.get("id") or "")
    desc = (node.get("desc") or "").strip()
    video = node.get("video") or {}
    duration = _num(video.get("duration"))
    cover = video.get("cover") or video.get("originCover") or ""
    return RawVideo(
        video_id=vid,
        platform="tiktok",
        channel_id=channel_id,
        fmt="tiktok",
        title=desc,
        hook=desc[:80],                       # 2 giây đầu: tạm lấy đầu desc; AI/OCR tinh chỉnh sau
        url=f"https://www.tiktok.com/@{handle.lstrip('@')}/video/{vid}",
        cover_url=cover,
        views=_num(st.get("playCount") or st.get("play_count")),
        likes=_num(st.get("diggCount") or st.get("digg_count")),
        comments=_num(st.get("commentCount") or st.get("comment_count")),
        shares=_num(st.get("shareCount") or st.get("share_count")),
        duration_s=duration,
        create_time=_num(node.get("createTime") or node.get("create_time")),
    )


class TikTokCollector(CollectorAdapter):
    platform = "tiktok"

    def __init__(self, chrome: ChromeManager = None, log=None):
        self.chrome = chrome or ChromeManager()
        self.log = log or (lambda m: None)

    def collect_channel(self, channel: dict, max_scroll=4, scroll_delay=1.6,
                        settle=6.0, **opts) -> CollectResult:
        handle = (channel.get("handle") or "").lstrip("@")
        if not handle:
            return CollectResult(ok=False, error="thiếu handle")
        channel_id = channel["id"]
        url = f"https://www.tiktok.com/@{handle}"

        try:
            self.chrome.ensure_started(self.log)
        except Exception as e:
            return CollectResult(ok=False, error=f"Chrome: {e}")

        # Socket CDP gãy (cửa sổ Chrome bị đóng, Chrome thoát/crash, tab bị đóng) → mở lại
        # Chrome cùng profile và thử lại CHÍNH kênh này, tối đa CDP_MAX_ATTEMPTS lần.
        bodies = None
        last_err = ""
        for attempt in range(1, CDP_MAX_ATTEMPTS + 1):
            tid, tab = None, None
            try:
                if attempt > 1:
                    self.chrome.restart(self.log)
                tid, ws_url = self.chrome.open_tab()
                tab = CDPTab(ws_url)
                self.log(f"  🎬 @{handle}: mở profile, chặn item_list…"
                         + (f" (thử lại {attempt}/{CDP_MAX_ATTEMPTS})" if attempt > 1 else ""))
                bodies = tab.collect_api_bodies(
                    url, ITEM_LIST_PATTERN,
                    max_scroll=max_scroll, scroll_delay=scroll_delay, settle=settle)
                break
            except Exception as e:
                last_err = f"{type(e).__name__}: {e}"
                self.log(f"  ⚠ @{handle}: CDP gãy lần {attempt}/{CDP_MAX_ATTEMPTS} ({last_err}); "
                         f"cổng CDP còn sống={self.chrome.is_alive()}"
                         + (" → mở lại Chrome và thử lại" if attempt < CDP_MAX_ATTEMPTS else " → bỏ qua kênh"))
                if attempt < CDP_MAX_ATTEMPTS:
                    time.sleep(CDP_RETRY_DELAY_S)
            finally:
                if tab:
                    tab.close()
                if tid:
                    self.chrome.close_tab(tid)
        if bodies is None:
            return CollectResult(ok=False, error=f"CDP: {last_err} (đã thử {CDP_MAX_ATTEMPTS} lần)")

        nodes = parse_item_list_bodies(bodies)
        if not nodes:
            return CollectResult(ok=False, error="không lấy được video (kênh riêng tư? bị chặn? cần đăng nhập?)",
                                 raw_count=0)
        videos = [node_to_rawvideo(n, channel_id, handle) for n in nodes]
        # tên kênh từ author của video đầu
        cname = ""
        try:
            au = nodes[0].get("author") or {}
            cname = au.get("nickname") or au.get("uniqueId") or ""
        except Exception:
            pass
        self.log(f"  ✅ @{handle}: {len(videos)} video")
        return CollectResult(ok=True, videos=videos, channel_name=cname, raw_count=len(nodes))

    def close(self):
        pass   # để ChromeManager sống xuyên suốt phiên; gọi chrome.stop() khi tắt app
