# -*- coding: utf-8 -*-
"""Scoring engine — outlier score theo TRUNG VỊ của kênh (THUẦN, không I/O → test được).

Đây là phần giá trị nhất, tái hiện phương pháp trong bài viết (1of10/vidIQ/ViewStats
cũng làm vậy) NHƯNG sửa 5 lỗi thống kê mà bài viết bỏ qua:

  1. Video còn non (<48h) bị chấm điểm thấp oan  → chuẩn hóa theo tuổi thay cho
     view tuyệt đối. Velocity snapshot thực được tính ở analytics/feed khi có ≥2 mốc.
  2. Trộn Shorts & long-form vào một baseline    → tính baseline RIÊNG theo định dạng
     (ở TikTok mọi video là short; ở YouTube tách short/long).
  3. Baseline trôi khi kênh lớn dần               → median của N video GẦN NHẤT cùng định dạng.
  4. Survivorship bias / outlier ăn may           → format phải lặp trên ≥2 kênh độc lập.
  5. ">30x = copy ngay" nhắm đúng lớp KHÓ lặp lại → phân dải: 3–10x hành động,
     ≥20x gắn cờ 'kiểm tra yếu tố ngoại lai'.

Đơn vị:
  - views: int lượt xem hiện tại của video
  - age_hours: tuổi video tính bằng giờ tại thời điểm chấm
  - fmt: nhãn định dạng ('tiktok', 'yt_short', 'yt_long', ...) để nhóm baseline
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from typing import Iterable, Optional


# ─────────────── Tham số mặc định (đồng bộ app/config.py) ───────────────
DEFAULT_BASELINE_WINDOW = 20
DEFAULT_MIN_SAMPLES = 5
DEFAULT_ACTION_MIN = 3.0
DEFAULT_NOTABLE = 10.0
DEFAULT_EXTREME = 20.0
DEFAULT_YOUNG_HOURS = 48.0


def median(values: Iterable[float]) -> float:
    vals = [v for v in values if v is not None]
    if not vals:
        return 0.0
    return float(statistics.median(vals))


@dataclass
class VideoStat:
    """Một video đã thu thập (chuẩn hóa, không phụ thuộc nền tảng)."""
    video_id: str
    channel_id: str
    fmt: str                      # nhãn định dạng để nhóm baseline
    views: int
    age_hours: float
    title: str = ""
    hook: str = ""                # dòng chữ / mô tả 2 giây đầu (nếu có)
    market: str = ""              # 'VN' | 'US' | ...
    url: str = ""


@dataclass
class OutlierResult:
    video_id: str
    channel_id: str
    fmt: str
    market: str
    views: int
    age_hours: float
    baseline: float               # median view (đã chuẩn hóa tuổi) của kênh cho định dạng này
    outlier_score: float          # views_norm / baseline
    velocity_vph: float           # view mỗi giờ
    is_young: bool                # video còn non → điểm dựa nhiều vào chuẩn hóa theo tuổi
    band: str                     # 'noise' | 'watch' | 'action' | 'strong' | 'extreme'
    flags: list = field(default_factory=list)
    title: str = ""
    hook: str = ""
    url: str = ""

    def to_dict(self):
        d = dict(self.__dict__)
        d["outlier_score"] = round(self.outlier_score, 2)
        d["baseline"] = round(self.baseline, 1)
        d["velocity_vph"] = round(self.velocity_vph, 1)
        d["age_hours"] = round(self.age_hours, 1)
        return d


def _normalize_views_for_age(views: int, age_hours: float,
                             young_hours: float) -> float:
    """Chuẩn hóa view để so công bằng giữa video non và video đã chín.

    Với video CHÍN (>= young_hours): dùng nguyên view (đã tích lũy đủ).
    Với video NON (< young_hours): ước lượng view mà nó SẼ đạt ở mốc young_hours
    dựa trên tốc độ hiện tại — nhưng bóp bớt (d/ sqrt) vì view non tăng nhanh rồi
    chậm dần, tránh thổi phồng.
    """
    age = max(age_hours, 0.5)     # tránh chia 0 và nhiễu ở phút đầu
    if age >= young_hours:
        return float(views)
    vph = views / age
    # phép chiếu bảo thủ: view_norm = views + vph_giảm_dần * số_giờ_còn_lại
    remaining = young_hours - age
    damping = math.sqrt(age / young_hours)     # càng non càng bóp mạnh
    return float(views + vph * remaining * damping)


def compute_baseline(channel_videos: list[VideoStat], fmt: str,
                     window: int = DEFAULT_BASELINE_WINDOW,
                     young_hours: float = DEFAULT_YOUNG_HOURS) -> float:
    """Median view (đã chuẩn hóa tuổi) của N video CHÍN gần nhất CÙNG định dạng.

    Chỉ lấy video đã đủ chín để baseline không bị kéo lệch bởi video non.
    Giả định channel_videos đã sắp theo thời gian giảm dần (mới → cũ) HOẶC hàm sẽ tự lọc.
    """
    mature = [v for v in channel_videos
              if v.fmt == fmt and v.age_hours >= young_hours]
    mature = mature[:window] if window else mature
    if not mature:
        # kênh chưa có video chín cùng định dạng → thử toàn bộ cùng định dạng
        anyfmt = [v for v in channel_videos if v.fmt == fmt][:window]
        return median(v.views for v in anyfmt)
    return median(v.views for v in mature)


def score_video(video: VideoStat, baseline: float,
                action_min: float = DEFAULT_ACTION_MIN,
                notable: float = DEFAULT_NOTABLE,
                extreme: float = DEFAULT_EXTREME,
                young_hours: float = DEFAULT_YOUNG_HOURS) -> OutlierResult:
    """Chấm 1 video so với baseline kênh (cùng định dạng)."""
    age = max(video.age_hours, 0.5)
    vph = video.views / age
    is_young = video.age_hours < young_hours
    views_norm = _normalize_views_for_age(video.views, video.age_hours, young_hours)

    score = (views_norm / baseline) if baseline > 0 else 0.0

    flags = []
    if baseline <= 0:
        flags.append("no_baseline")       # kênh chưa đủ dữ liệu → điểm không tin cậy
    if is_young:
        flags.append("young_video")       # điểm chuẩn hóa theo tuổi, còn biến động

    band = _band(score, action_min, notable, extreme, has_baseline=(baseline > 0))
    if score >= extreme:
        flags.append("check_external")    # ≥20x thường do share/news/luật thuật toán → khó lặp

    return OutlierResult(
        video_id=video.video_id,
        channel_id=video.channel_id,
        fmt=video.fmt,
        market=video.market,
        views=video.views,
        age_hours=video.age_hours,
        baseline=baseline,
        outlier_score=score,
        velocity_vph=vph,
        is_young=is_young,
        band=band,
        flags=flags,
        title=video.title,
        hook=video.hook,
        url=video.url,
    )


def _band(score: float, action_min: float, notable: float, extreme: float,
          has_baseline: bool) -> str:
    if not has_baseline:
        return "noise"
    if score >= extreme:
        return "extreme"
    if score >= notable:
        return "strong"
    if score >= action_min:
        return "action"
    if score >= 1.5:
        return "watch"
    return "noise"


def score_channel(channel_videos: list[VideoStat],
                  window: int = DEFAULT_BASELINE_WINDOW,
                  min_samples: int = DEFAULT_MIN_SAMPLES,
                  young_hours: float = DEFAULT_YOUNG_HOURS,
                  **thresholds) -> list[OutlierResult]:
    """Chấm toàn bộ video của MỘT kênh. Baseline tính riêng cho từng định dạng.

    Trả list OutlierResult (mọi video), sắp theo outlier_score giảm dần.
    """
    by_fmt: dict[str, list[VideoStat]] = {}
    for v in channel_videos:
        by_fmt.setdefault(v.fmt, []).append(v)

    results: list[OutlierResult] = []
    for fmt, vids in by_fmt.items():
        vids_sorted = sorted(vids, key=lambda x: x.age_hours)   # mới → cũ
        baseline = compute_baseline(vids_sorted, fmt, window, young_hours)
        mature_count = sum(1 for v in vids_sorted if v.age_hours >= young_hours)
        for v in vids_sorted:
            r = score_video(v, baseline, young_hours=young_hours,
                            **{k: thresholds[k] for k in
                               ("action_min", "notable", "extreme") if k in thresholds})
            if mature_count < min_samples and "no_baseline" not in r.flags:
                r.flags.append("low_confidence")   # baseline mỏng → điểm tham khảo
            results.append(r)
    results.sort(key=lambda r: r.outlier_score, reverse=True)
    return results


# ─────────────── Phát hiện format lặp trên NHIỀU kênh (mitigation survivorship bias) ───────────────

@dataclass
class FormatSignal:
    """Một 'format' (khóa gom cụm) xuất hiện ở nhiều kênh — tín hiệu đáng tin hơn 1 outlier lẻ."""
    key: str
    channels: set = field(default_factory=set)
    markets: set = field(default_factory=set)
    videos: list = field(default_factory=list)     # list[OutlierResult]
    max_score: float = 0.0
    total_views: int = 0

    @property
    def channel_count(self):
        return len(self.channels)

    def to_dict(self):
        return {
            "key": self.key,
            "channel_count": self.channel_count,
            "markets": sorted(self.markets),
            "video_count": len(self.videos),
            "max_score": round(self.max_score, 2),
            "total_views": self.total_views,
            "videos": [v.to_dict() for v in sorted(
                self.videos, key=lambda x: x.outlier_score, reverse=True)],
        }


def cluster_format_signals(results: Iterable[OutlierResult],
                           key_fn,
                           min_channels: int = 2,
                           min_score: float = DEFAULT_ACTION_MIN) -> list[FormatSignal]:
    """Gom các outlier (đã đạt ngưỡng) theo khóa format → giữ format lặp ≥ min_channels kênh.

    key_fn(OutlierResult) -> str : hàm sinh khóa gom cụm (vd chuẩn hóa hook, hoặc nhãn
    format do AI gán). Ở giai đoạn chưa có AI, có thể dùng heuristic đơn giản bên ngoài.
    """
    buckets: dict[str, FormatSignal] = {}
    for r in results:
        if r.outlier_score < min_score or r.band in ("noise", "watch"):
            continue
        k = key_fn(r)
        if not k:
            continue
        sig = buckets.setdefault(k, FormatSignal(key=k))
        sig.channels.add(r.channel_id)
        if r.market:
            sig.markets.add(r.market)
        sig.videos.append(r)
        sig.max_score = max(sig.max_score, r.outlier_score)
        sig.total_views += r.views

    signals = [s for s in buckets.values() if s.channel_count >= min_channels]
    signals.sort(key=lambda s: (s.channel_count, s.max_score), reverse=True)
    return signals
