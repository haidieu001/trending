# -*- coding: utf-8 -*-
"""Unit test cho app/scoring.py — chạy: python -m pytest tests/ -q  (hoặc python tests/test_scoring.py)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.scoring import (
    VideoStat, compute_baseline, score_video, score_channel,
    cluster_format_signals, median, _normalize_views_for_age,
)


def _mk(vid, views, age_h, fmt="tiktok", ch="ch1", market="VN", title="", hook=""):
    return VideoStat(video_id=vid, channel_id=ch, fmt=fmt, views=views,
                     age_hours=age_h, market=market, title=title, hook=hook)


def test_median_basic():
    assert median([10, 20, 30]) == 20
    assert median([]) == 0.0
    assert median([5]) == 5


def test_baseline_uses_only_mature_videos():
    # kênh median ~20k; có 1 video non view thấp KHÔNG được kéo baseline xuống
    vids = [_mk(f"v{i}", 20000, age_h=200) for i in range(10)]
    vids.append(_mk("young", 100, age_h=2))     # non, view thấp
    base = compute_baseline(vids, "tiktok", window=20, young_hours=48)
    assert base == 20000, f"baseline phải bỏ qua video non, got {base}"


def test_outlier_score_matches_article_example():
    # Bài viết: kênh median 20k, 1 video 900k → outlier ~45x
    vids = [_mk(f"v{i}", 20000, age_h=300) for i in range(15)]
    hit = _mk("hit", 900000, age_h=300)         # đã chín → không chuẩn hóa tuổi
    base = compute_baseline(vids, "tiktok")
    r = score_video(hit, base)
    assert 44 <= r.outlier_score <= 46, r.outlier_score
    assert r.band == "extreme"                  # 45x ≥ 20 → gắn cờ kiểm tra
    assert "check_external" in r.flags


def test_young_video_uses_velocity_not_absolute():
    # video 6 giờ tuổi, 60k view (10k/h) — nếu chấm bằng view tuyệt đối sẽ ~thấp,
    # nhưng chuẩn hóa tuổi phải nâng nó lên đáng kể so với view thô.
    base = 50000.0
    young = _mk("y", 60000, age_h=6)
    r = score_video(young, base, young_hours=48)
    norm = _normalize_views_for_age(60000, 6, 48)
    assert norm > 60000, "view non phải được chiếu lên mốc chín"
    assert r.is_young and "young_video" in r.flags


def test_mature_video_not_inflated():
    # video đã chín thì view chuẩn hóa == view gốc (không thổi phồng)
    assert _normalize_views_for_age(100000, 200, 48) == 100000.0


def test_score_channel_separates_formats():
    # short baseline 10k, long baseline 1M — không được trộn
    vids = []
    vids += [_mk(f"s{i}", 10000, age_h=300, fmt="yt_short") for i in range(8)]
    vids += [_mk(f"l{i}", 1000000, age_h=300, fmt="yt_long") for i in range(8)]
    vids.append(_mk("shit", 80000, age_h=300, fmt="yt_short"))   # short viral 8x
    results = score_channel(vids)
    shit = next(r for r in results if r.video_id == "shit")
    assert 7.5 <= shit.outlier_score <= 8.5, shit.outlier_score  # so với 10k không phải 1M


def test_low_confidence_flag_when_thin_baseline():
    vids = [_mk(f"v{i}", 20000, age_h=300) for i in range(3)]     # chỉ 3 video chín < min 5
    vids.append(_mk("hit", 100000, age_h=300))
    results = score_channel(vids, min_samples=5)
    hit = next(r for r in results if r.video_id == "hit")
    assert "low_confidence" in hit.flags


def test_cluster_requires_multiple_channels():
    # cùng format "last_x" ở 2 kênh khác nhau → giữ; format lẻ 1 kênh → loại
    r1 = score_video(_mk("a", 90000, 300, ch="ch1"), 10000.0)
    r2 = score_video(_mk("b", 80000, 300, ch="ch2"), 10000.0)
    r3 = score_video(_mk("c", 70000, 300, ch="ch1"), 10000.0)

    def keyfn(r):
        return {"a": "last_x", "b": "last_x", "c": "solo"}.get(r.video_id, "")

    sigs = cluster_format_signals([r1, r2, r3], keyfn, min_channels=2)
    keys = {s.key for s in sigs}
    assert "last_x" in keys and "solo" not in keys
    lastx = next(s for s in sigs if s.key == "last_x")
    assert lastx.channel_count == 2


def test_band_thresholds():
    base = 10000.0
    assert score_video(_mk("x", 15000, 300), base).band == "watch"     # 1.5x
    assert score_video(_mk("x", 40000, 300), base).band == "action"    # 4x
    assert score_video(_mk("x", 120000, 300), base).band == "strong"   # 12x
    assert score_video(_mk("x", 250000, 300), base).band == "extreme"  # 25x


if __name__ == "__main__":
    # chạy không cần pytest
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for fn in fns:
        try:
            fn()
            print(f"  PASS  {fn.__name__}")
            passed += 1
        except AssertionError as e:
            print(f"  FAIL  {fn.__name__}: {e}")
        except Exception as e:
            print(f"  ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{passed}/{len(fns)} passed")
    sys.exit(0 if passed == len(fns) else 1)
