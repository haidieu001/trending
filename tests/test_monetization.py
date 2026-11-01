# -*- coding: utf-8 -*-
"""Test chấm fit của module kiếm tiền (thuần, không I/O)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.monetization import compute_fit, USER_PROFILE


def base(**kw):
    m = {"vn_eligible": "yes", "ai_friendly": 50, "income_high": 1000,
         "effort": 3, "content_type": "video"}
    m.update(kw)
    return m


def test_vn_blocked_scores_lower_than_vn_ok():
    ok, _ = compute_fit(base(vn_eligible="yes"))
    no, reason = compute_fit(base(vn_eligible="no"))
    assert ok > no, f"{ok} !> {no}"
    assert "VN không dùng được" in reason


def test_ai_hostile_policy_penalized():
    friendly, _ = compute_fit(base(ai_friendly=90))
    hostile, reason = compute_fit(base(ai_friendly=20))
    assert friendly > hostile
    assert "siết nội dung AI" in reason


def test_video_uses_existing_pipeline_bonus():
    vid, reason = compute_fit(base(content_type="video"))
    art, _ = compute_fit(base(content_type="article"))
    assert vid > art, "video phải được cộng điểm tận dụng pipeline"
    assert "pipeline video AI" in reason


def test_needs_face_penalized_for_faceless_user():
    normal, _ = compute_fit(base())
    face, reason = compute_fit(base(needs_face=True))
    assert face < normal
    assert "Cần lên hình" in reason


def test_lower_effort_scores_higher():
    easy, _ = compute_fit(base(effort=1))
    hard, _ = compute_fit(base(effort=5))
    assert easy > hard


def test_income_uses_log_scale_not_linear():
    small, _ = compute_fit(base(income_high=100))
    big, _ = compute_fit(base(income_high=10000))
    # cao hơn nhưng KHÔNG áp đảo (thang log, tối đa 20 điểm)
    assert big > small
    assert (big - small) <= 20


def test_score_bounded_0_100():
    hi, _ = compute_fit(base(vn_eligible="yes", ai_friendly=100, income_high=100000, effort=1))
    lo, _ = compute_fit(base(vn_eligible="no", ai_friendly=0, income_high=0, effort=5,
                             content_type="article", needs_face=True))
    assert 0 <= lo <= 100 and 0 <= hi <= 100
    assert hi > lo


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    passed = 0
    for fn in fns:
        try:
            fn(); print(f"  PASS  {fn.__name__}"); passed += 1
        except AssertionError as e:
            print(f"  FAIL  {fn.__name__}: {e}")
        except Exception as e:
            print(f"  ERROR {fn.__name__}: {type(e).__name__}: {e}")
    print(f"\n{passed}/{len(fns)} passed")
    sys.exit(0 if passed == len(fns) else 1)
