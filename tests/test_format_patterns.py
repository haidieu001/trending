# -*- coding: utf-8 -*-
"""Regression tests for text-pattern hints and format-evidence thresholds."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipeline import classify_text_pattern
from app.analytics import _wilson_lower_bound, _evidence_level, _format_status


def test_hook_is_used_when_title_is_generic():
    result = classify_text_pattern("Cinematic clip", "POV: you wake up in ancient Rome")
    assert result["key"] == "POV: ..."
    assert result["evidence"] == "hook"


def test_day_phrase_is_not_automatically_day_in_life():
    assert classify_text_pattern("Nếu một ngày bạn hiểu được điều này")["key"] == ""
    assert classify_text_pattern("Một ngày lạc vào cánh đồng tulip")["key"] == "Một ngày của ..."


def test_dosage_days_are_not_automatically_challenge():
    assert classify_text_pattern("Uống 21 viên, nghỉ 9 ngày là khỏe re")["key"] == ""
    assert classify_text_pattern("I did a 7 day challenge and here is what changed")["key"] == "Thử thách N ngày/giờ"


def test_question_is_not_explanation():
    assert classify_text_pattern("Dogman?! what do you think")["key"] != "Giải thích (X là gì)"
    assert classify_text_pattern("What is dark matter?")["key"] == "Giải thích (X là gì)"


def test_wilson_lower_bound_is_conservative_for_small_sample():
    assert _wilson_lower_bound(2, 2) < 1.0
    assert _wilson_lower_bound(8, 10) > _wilson_lower_bound(2, 2)


def test_evidence_needs_breadth_and_lift():
    assert _evidence_level(2, 20, 2.0, 0.5) == "candidate"
    assert _evidence_level(3, 8, 1.3, 0.16) == "proven"
    assert _evidence_level(3, 8, 1.1, 0.16) == "test"


def test_hot_requires_actual_momentum_samples():
    assert _format_status(10, 3, 4, 1, 1.0, 4) == "emerging"
    assert _format_status(10, 3, 4, 1, 1.3, 2) == "hot"
