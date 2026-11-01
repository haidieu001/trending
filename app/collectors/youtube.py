# -*- coding: utf-8 -*-
"""YouTube adapter — thu thập video gần nhất của 1 kênh qua YouTube Data API v3.

Rẻ quota: đi qua uploads playlist (playlistItems 1 đơn vị/50 video + videos.list 1 đơn vị/50),
không dùng search (100 đơn vị/lần). Một kênh 100 video ≈ 5 đơn vị.

channel['handle'] là channelId dạng 'UC…'. Video ≤ 180 giây gắn fmt 'yt_short', còn lại 'yt_long'
— baseline/outlier tính riêng từng định dạng (scoring.score_channel tự tách theo fmt).

Khám phá kênh theo từ khóa (discover_channels) dùng trang kết quả tìm kiếm qua yt-dlp:
không tốn quota API.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime

import requests

from .base import CollectorAdapter, CollectResult, RawVideo
from .. import config

API = "https://www.googleapis.com/youtube/v3"
SHORT_MAX_S = 180


def api_key() -> str:
    """Khóa API: settings (youtube_api_key / yt_api_key) rồi biến môi trường YOUTUBE_API_KEY.
    Không bao giờ in hoặc log khóa."""
    s = config.load_settings()
    key = s.get("youtube_api_key", "") or s.get("yt_api_key", "") or os.environ.get("YOUTUBE_API_KEY", "")
    if not key and sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, "YOUTUBE_API_KEY")[0]
        except OSError:
            key = ""
    return (key or "").strip().strip("<>\"' ")


def iso_duration_s(d: str) -> int:
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    dd, h, mi, s = (int(x or 0) for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + s


def _get(path, **params):
    r = requests.get(f"{API}/{path}", params=params, timeout=30)
    if r.status_code != 200:
        # không đưa URL (chứa khóa) vào thông báo lỗi
        try:
            reason = r.json()["error"]["errors"][0]["reason"]
        except Exception:
            reason = f"HTTP {r.status_code}"
        raise RuntimeError(f"YouTube API: {reason}")
    return r.json()


class YouTubeCollector(CollectorAdapter):
    platform = "youtube"

    def __init__(self, log=print, key: str = ""):
        self.log = log
        self.key = key or api_key()

    def collect_channel(self, channel: dict, max_videos: int = 100, **_opts) -> CollectResult:
        if not self.key:
            return CollectResult(ok=False, error="thiếu YouTube API key (settings youtube_api_key hoặc biến YOUTUBE_API_KEY)")
        cid = (channel.get("handle") or "").strip()
        if not cid.startswith("UC"):
            return CollectResult(ok=False, error=f"handle YouTube phải là channelId 'UC…', nhận '{cid}'")
        try:
            info = _get("channels", part="snippet,contentDetails", id=cid, key=self.key).get("items", [])
            if not info:
                return CollectResult(ok=False, error="không tìm thấy kênh")
            name = info[0]["snippet"]["title"]
            uploads = info[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            ids, tok = [], None
            while len(ids) < max_videos:
                p = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50, "key": self.key}
                if tok:
                    p["pageToken"] = tok
                r = _get("playlistItems", **p)
                ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
                tok = r.get("nextPageToken")
                if not tok:
                    break
            ids = ids[:max_videos]
            items = []
            for i in range(0, len(ids), 50):
                items += _get("videos", part="snippet,statistics,contentDetails",
                              id=",".join(ids[i:i + 50]), key=self.key).get("items", [])
        except (RuntimeError, requests.RequestException) as e:
            return CollectResult(ok=False, error=str(e) if isinstance(e, RuntimeError) else type(e).__name__)

        videos = []
        for v in items:
            dur = iso_duration_s(v["contentDetails"].get("duration", ""))
            st = v.get("statistics", {})
            sn = v["snippet"]
            try:
                ts = int(datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00")).timestamp())
            except Exception:
                ts = 0
            thumbs = sn.get("thumbnails", {})
            videos.append(RawVideo(
                video_id=v["id"], platform="youtube", channel_id=channel["id"],
                fmt="yt_short" if 0 < dur <= SHORT_MAX_S else "yt_long",
                title=sn.get("title", ""), url=f"https://youtu.be/{v['id']}",
                cover_url=(thumbs.get("high") or thumbs.get("default") or {}).get("url", ""),
                views=int(st.get("viewCount", 0)), likes=int(st.get("likeCount", 0)),
                comments=int(st.get("commentCount", 0)), duration_s=dur, create_time=ts))
        self.log(f"  ✅ YouTube {name}: {len(videos)} video")
        return CollectResult(ok=True, videos=videos, channel_name=name, raw_count=len(items))


def discover_channels(keyword: str, limit: int = 60, log=print) -> list[dict]:
    """Tìm kênh ứng viên theo từ khóa qua trang kết quả YouTube (yt-dlp, không tốn quota).
    Trả [{channel_id, name, hits, best_views, best_title}] sắp theo tổng lượt xem các video khớp."""
    url = "https://www.youtube.com/results?search_query=" + requests.utils.quote(keyword)
    cmd = [sys.executable, "-m", "yt_dlp", url, "--flat-playlist", "--playlist-end", str(limit),
           "--print", "%(channel_id)s\t%(channel)s\t%(view_count)s\t%(title)s"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180).stdout
    except Exception as e:
        log(f"  ✗ yt-dlp lỗi khi tìm '{keyword}': {type(e).__name__}")
        return []
    agg: dict[str, dict] = {}
    for line in out.splitlines():
        p = line.split("\t", 3)
        if len(p) < 4 or not p[0].startswith("UC"):
            continue
        views = int(p[2]) if p[2].isdigit() else 0
        a = agg.setdefault(p[0], {"channel_id": p[0], "name": p[1], "hits": 0, "total_views": 0,
                                  "best_views": 0, "best_title": ""})
        a["hits"] += 1
        a["total_views"] += views
        if views > a["best_views"]:
            a["best_views"], a["best_title"] = views, p[3]
    return sorted(agg.values(), key=lambda a: -a["total_views"])
