# -*- coding: utf-8 -*-
"""Giao diện adapter chung cho mọi nguồn dữ liệu.

Mỗi nền tảng (TikTok, YouTube, hoặc sau này đổi sang API bên thứ ba) cài đặt lớp con
CollectorAdapter. Nhờ vậy đổi nguồn TikTok (Chrome-scrape → ScrapeCreators) chỉ cần
thay adapter, không đụng scoring/DB/server.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RawVideo:
    """Video đã chuẩn hóa từ bất kỳ nguồn nào."""
    video_id: str            # id gốc trên nền tảng (chưa gắn prefix)
    platform: str            # 'tiktok' | 'youtube'
    channel_id: str          # id kênh trong DB (platform:handle)
    fmt: str                 # 'tiktok' | 'yt_short' | 'yt_long'
    title: str = ""
    hook: str = ""
    url: str = ""
    cover_url: str = ""
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    duration_s: int = 0
    create_time: int = 0     # Unix giây

    @property
    def db_id(self):
        return f"{self.platform}:{self.video_id}"


@dataclass
class CollectResult:
    ok: bool
    videos: list = field(default_factory=list)     # list[RawVideo]
    channel_name: str = ""
    error: str = ""
    raw_count: int = 0


class CollectorAdapter:
    platform = "base"

    def collect_channel(self, channel: dict, **opts) -> CollectResult:
        """Thu thập video mới nhất của 1 kênh. channel = dict từ DB (id, handle, market...)."""
        raise NotImplementedError

    def close(self):
        pass
