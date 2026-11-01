# -*- coding: utf-8 -*-
"""Regression tests for the selected-video evidence pipeline (no network download)."""
import os
import json
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import media
from app.media import _is_public_supported_url, generate_blueprint_with_gemini, ingest_blueprint, sample_times


def test_sample_times_prioritises_actual_hook_then_covers_video():
    times = sample_times(10)
    assert times[:4] == [0.0, 0.5, 1.0, 2.0]
    assert 2.5 in times and 5.0 in times and 9.5 in times
    assert all(0 <= point < 10 for point in times)


def test_sample_times_deduplicates_short_video_moments():
    times = sample_times(1)
    assert times[0] == 0.0
    assert len(times) < 8
    assert all(0 <= point < 1 for point in times)


def test_review_only_accepts_supported_public_video_hosts():
    assert _is_public_supported_url("https://www.tiktok.com/@creator/video/123")
    assert _is_public_supported_url("https://youtu.be/abc123")
    assert not _is_public_supported_url("https://example.com/video.mp4")
    assert not _is_public_supported_url("file:///C:/private.mp4")


def test_blueprint_ingest_requires_evidence_schema(monkeypatch):
    monkeypatch.setattr(media.db, "get_video_for_media", lambda _video_id: {"id": "v1"})
    saved = {}
    monkeypatch.setattr(media.db, "update_media_review", lambda video_id, **fields: saved.update(fields))
    bad = ingest_blueprint("v1", {"hook_0_2s": {}})
    assert not bad["ok"]
    good = ingest_blueprint("v1", {
        "hook_0_2s": {"visual": "result", "evidence": ["0-2s"]},
        "story_arc": [{"start": 0, "end": 2, "beat": "hook"}],
        "visual_engine": "demonstration",
        "payoff_and_cta": "reveal",
        "format_recipe": {"fixed_parts": ["reveal first"], "variable_parts": ["topic"]},
        "confidence": "medium",
        "evidence_limitations": "sampled frames",
    })
    assert good["ok"]
    assert saved["blueprint_status"] == "reviewed"
    assert '"video_id": "v1"' in saved["blueprint_json"]


def test_gemini_button_sends_image_and_saves_valid_json(monkeypatch, tmp_path):
    image = tmp_path / "contact_sheet.jpg"
    image.write_bytes(b"fake-jpeg")
    monkeypatch.setattr(media.db, "get_media_review", lambda _id: {
        "status": "ready", "contact_sheet": "contact_sheet.jpg", "review_prompt": "make blueprint"
    })
    monkeypatch.setattr(media.config, "load_settings", lambda: {
        "gemini_api_key": "secret", "gemini_model": "gemini-test"
    })
    monkeypatch.setattr(media, "asset_path", lambda _id, _asset: str(image))
    saved = {"hook_0_2s": {}, "story_arc": [], "visual_engine": "x", "payoff_and_cta": "y",
             "format_recipe": {}, "confidence": "medium", "evidence_limitations": "sample"}

    class Response:
        status_code = 200
        text = ""
        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": json.dumps(saved)}]}}]}

    request_data = {}
    def fake_post(url, **kwargs):
        request_data.update({"url": url, **kwargs})
        return Response()
    monkeypatch.setattr(media.requests, "post", fake_post)
    monkeypatch.setattr(media, "ingest_blueprint", lambda _id, data: {"ok": True, "blueprint": json.loads(data)})
    result = generate_blueprint_with_gemini("v1")
    assert result["ok"] and result["model"] == "gemini-test"
    parts = request_data["json"]["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "image/jpeg"
    assert parts[1]["text"] == "make blueprint"
    assert request_data["headers"]["x-goog-api-key"] == "secret"
