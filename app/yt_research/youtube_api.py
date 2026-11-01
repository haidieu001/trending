# -*- coding: utf-8 -*-
"""YouTube Data API v3 wrapper — tìm kênh, lấy stats, video.

Không thêm dependency mới (chỉ dùng requests đã có).
Quota YouTube Data API v3: 10.000 units/ngày (mặc định).
"""
from __future__ import annotations

import re
import math
import requests

from .. import config

YT_API_BASE = "https://www.googleapis.com/youtube/v3"

# Quota cost cho mỗi loại call
QUOTA_COSTS = {
    "search": 100,
    "channels": 1,
    "videos": 1,
    "playlistItems": 1,
}


def _api_key():
    """Lấy YouTube API key từ settings (dùng chung trường với yt_api_key nếu có,
    fallback về gemini_api_key vì cùng Google Cloud)."""
    s = config.load_settings()
    key = s.get("youtube_api_key", "") or s.get("yt_api_key", "")
    return key.strip()


def _get(endpoint, params, timeout=15):
    """Gọi YouTube Data API. Raise nếu lỗi."""
    key = _api_key()
    if not key:
        raise ValueError("Chưa cấu hình YouTube API Key. Vào Cài đặt → nhập YouTube API Key.")
    params["key"] = key
    url = f"{YT_API_BASE}/{endpoint}"
    resp = requests.get(url, params=params, timeout=timeout)
    if resp.status_code == 403:
        data = resp.json()
        reason = ""
        for e in data.get("error", {}).get("errors", []):
            reason = e.get("reason", "")
        if "quotaExceeded" in reason:
            raise ValueError("YouTube API đã hết quota ngày (10.000 units). Thử lại vào ngày mai.")
        raise ValueError(f"YouTube API bị từ chối: {reason or resp.text[:200]}")
    resp.raise_for_status()
    return resp.json()


# ─────────────── Parse helpers ───────────────

def _parse_duration(iso_duration):
    """Parse ISO 8601 duration (PT1H2M3S) → seconds."""
    if not iso_duration:
        return 0
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso_duration)
    if not m:
        return 0
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def _safe_int(val):
    try:
        return int(val)
    except (TypeError, ValueError):
        return 0


# ─────────────── Search channels ───────────────

def search_channels(query, max_results=25):
    """Tìm kênh YouTube theo keyword. Trả list dict.

    Quota: 100 units/call.
    """
    data = _get("search", {
        "q": query,
        "type": "channel",
        "part": "snippet",
        "maxResults": min(max_results, 50),
        "order": "relevance",
    })
    channels = []
    for item in data.get("items", []):
        snippet = item.get("snippet", {})
        channels.append({
            "id": item.get("id", {}).get("channelId", ""),
            "title": snippet.get("channelTitle", "") or snippet.get("title", ""),
            "description": snippet.get("description", ""),
            "thumbnail_url": (snippet.get("thumbnails", {}).get("default", {}).get("url", "")),
        })
    return channels


def get_channel_stats(channel_ids):
    """Lấy statistics cho 1 hoặc nhiều channel ID. Trả dict {channel_id: stats}.

    Quota: 1 unit/call (batched, tối đa 50 IDs/call).
    """
    if isinstance(channel_ids, str):
        channel_ids = [channel_ids]
    results = {}
    # batch 50 IDs mỗi lần
    for i in range(0, len(channel_ids), 50):
        batch = channel_ids[i:i+50]
        data = _get("channels", {
            "id": ",".join(batch),
            "part": "snippet,statistics,brandingSettings",
        })
        for item in data.get("items", []):
            cid = item.get("id", "")
            snippet = item.get("snippet", {})
            stats = item.get("statistics", {})
            branding = item.get("brandingSettings", {}).get("channel", {})
            results[cid] = {
                "id": cid,
                "title": snippet.get("title", ""),
                "handle": snippet.get("customUrl", ""),
                "description": snippet.get("description", ""),
                "thumbnail_url": (snippet.get("thumbnails", {}).get("medium", {}).get("url", "")),
                "subscriber_count": _safe_int(stats.get("subscriberCount")),
                "view_count": _safe_int(stats.get("viewCount")),
                "video_count": _safe_int(stats.get("videoCount")),
                "country": snippet.get("country", ""),
                "keywords": branding.get("keywords", ""),
            }
    return results


def get_channel_videos(channel_id, max_results=30, order="viewCount"):
    """Lấy video từ kênh, mặc định xếp theo view.

    Quota: 100 (search) + 1 (video stats) = 101 units.
    """
    # Bước 1: search videos trong channel
    data = _get("search", {
        "channelId": channel_id,
        "type": "video",
        "part": "id",
        "order": order,
        "maxResults": min(max_results, 50),
    })
    video_ids = [item["id"]["videoId"] for item in data.get("items", [])
                 if item.get("id", {}).get("videoId")]
    if not video_ids:
        return []

    # Bước 2: lấy stats + snippet cho batch video
    return get_video_details(video_ids)


def get_video_details(video_ids):
    """Lấy chi tiết video (snippet + statistics + contentDetails).

    Quota: 1 unit/call (batched 50).
    """
    results = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i:i+50]
        data = _get("videos", {
            "id": ",".join(batch),
            "part": "snippet,statistics,contentDetails",
        })
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            stats = item.get("statistics", {})
            content = item.get("contentDetails", {})
            results.append({
                "id": item.get("id", ""),
                "channel_id": snippet.get("channelId", ""),
                "title": snippet.get("title", ""),
                "description": snippet.get("description", ""),
                "thumbnail_url": (snippet.get("thumbnails", {}).get("medium", {}).get("url", "")),
                "view_count": _safe_int(stats.get("viewCount")),
                "like_count": _safe_int(stats.get("likeCount")),
                "comment_count": _safe_int(stats.get("commentCount")),
                "duration_s": _parse_duration(content.get("duration", "")),
                "published_at": snippet.get("publishedAt", ""),
            })
    return results


# ─────────────── Analysis ───────────────

def compute_channel_metrics(videos):
    """Từ list video, tính avg_views, engagement_rate, top_video.

    Trả dict metrics.
    """
    if not videos:
        return {"avg_views": 0, "median_views": 0, "top_video_views": 0,
                "engagement_rate": 0, "total_views": 0, "video_count": 0}
    views = [v.get("view_count", 0) for v in videos]
    total_views = sum(views)
    total_likes = sum(v.get("like_count", 0) for v in videos)
    total_comments = sum(v.get("comment_count", 0) for v in videos)
    n = len(videos)
    sorted_views = sorted(views)
    median = sorted_views[n // 2] if n % 2 == 1 else (sorted_views[n//2-1] + sorted_views[n//2]) // 2

    engagement = 0
    if total_views > 0:
        engagement = round((total_likes + total_comments) / total_views * 100, 2)

    return {
        "avg_views": total_views // n if n else 0,
        "median_views": median,
        "top_video_views": max(views) if views else 0,
        "engagement_rate": engagement,
        "total_views": total_views,
        "video_count": n,
    }


def search_and_analyze(query, niche="", max_channels=20, videos_per_channel=20,
                       max_subs=0, min_subs=0, min_videos=0):
    """Pipeline: search channels → lấy stats → lọc subscriber + video count → lấy top videos → tính metrics.

    Args:
        max_subs: Loại kênh > N subscribers (0 = không giới hạn)
        min_subs: Loại kênh < N subscribers (0 = không giới hạn)
        min_videos: Loại kênh < N videos (0 = không giới hạn)

    Trả {ok, channels: [{...channel + metrics}], quota_used, filtered}.
    """
    quota_used = 0
    # 1. Search channels — LUÔN lấy tối đa 50 (max YouTube API cho phép) để có dư bù filter
    raw_channels = search_channels(query, max_results=50)
    quota_used += QUOTA_COSTS["search"]
    if not raw_channels:
        return {"ok": True, "channels": [], "quota_used": quota_used, "filtered": 0}

    channel_ids = [c["id"] for c in raw_channels if c["id"]]

    # 2. Get stats
    stats = get_channel_stats(channel_ids)
    quota_used += math.ceil(len(channel_ids) / 50) * QUOTA_COSTS["channels"]

    # 3. Filter TRƯỚC KHI fetch videos (tiết kiệm quota)
    filtered_count = 0
    filtered_channels = []
    for rc in raw_channels:
        cid = rc["id"]
        if cid not in stats:
            continue
        subs = stats[cid].get("subscriber_count", 0)
        vids = stats[cid].get("video_count", 0)
        if max_subs > 0 and subs > max_subs:
            filtered_count += 1
            continue
        if min_subs > 0 and subs < min_subs:
            filtered_count += 1
            continue
        if min_videos > 0 and vids < min_videos:
            filtered_count += 1
            continue
        filtered_channels.append(rc)

    # Chỉ lấy tối đa max_channels kênh
    filtered_channels = filtered_channels[:max_channels]

    # 4. Merge & enrich
    enriched = []
    for rc in filtered_channels:
        cid = rc["id"]
        ch = {**rc, **stats[cid]}

        # 5. Get top videos (nếu kênh có video)
        if ch.get("video_count", 0) > 0:
            try:
                videos = get_channel_videos(cid, max_results=videos_per_channel)
                quota_used += QUOTA_COSTS["search"] + math.ceil(len(videos) / 50) * QUOTA_COSTS["videos"]
                ch["metrics"] = compute_channel_metrics(videos)
                ch["avg_views"] = ch["metrics"]["avg_views"]
                ch["top_videos"] = videos[:5]  # chỉ giữ top 5 để UI hiển thị
            except Exception:
                ch["metrics"] = {}
                ch["top_videos"] = []

        ch["niche"] = niche
        enriched.append(ch)

    # Sort theo avg_views desc (ưu tiên kênh có view trung bình cao — kênh mới nổi)
    enriched.sort(key=lambda x: x.get("avg_views", 0), reverse=True)
    return {"ok": True, "channels": enriched, "quota_used": quota_used, "filtered": filtered_count}
