# -*- coding: utf-8 -*-
"""YouTube adapter: phân loại Shorts/dài, chuẩn hóa video, không gọi mạng thật."""
from app.collectors import youtube
from app.pipeline import classify_text_pattern


def test_iso_duration():
    assert youtube.iso_duration_s("PT1H2M3S") == 3723
    assert youtube.iso_duration_s("PT59S") == 59
    assert youtube.iso_duration_s("P1DT1S") == 86401
    assert youtube.iso_duration_s("") == 0


def test_collect_channel_splits_formats(monkeypatch):
    def fake_get(path, **params):
        if path == "channels":
            return {"items": [{"snippet": {"title": "Kênh thử"},
                               "contentDetails": {"relatedPlaylists": {"uploads": "UUabc"}}}]}
        if path == "playlistItems":
            return {"items": [{"contentDetails": {"videoId": "s1"}}, {"contentDetails": {"videoId": "l1"}}]}
        if path == "videos":
            mk = lambda vid, dur, views: {
                "id": vid, "snippet": {"title": vid, "publishedAt": "2026-09-01T00:00:00Z", "thumbnails": {}},
                "statistics": {"viewCount": str(views)}, "contentDetails": {"duration": dur}}
            return {"items": [mk("s1", "PT45S", 1000), mk("l1", "PT15M", 50000)]}
        raise AssertionError(path)

    monkeypatch.setattr(youtube, "_get", fake_get)
    col = youtube.YouTubeCollector(log=lambda *_: None, key="k")
    res = col.collect_channel({"id": "youtube:UCabc", "handle": "UCabc"})
    assert res.ok and res.channel_name == "Kênh thử"
    fmts = {v.video_id: v.fmt for v in res.videos}
    assert fmts == {"s1": "yt_short", "l1": "yt_long"}
    assert res.videos[1].db_id == "youtube:l1" and res.videos[1].views == 50000


def test_collect_channel_rejects_handle_without_uc():
    col = youtube.YouTubeCollector(log=lambda *_: None, key="k")
    res = col.collect_channel({"id": "youtube:@abc", "handle": "@abc"})
    assert not res.ok


def test_english_title_patterns():
    cases = {
        "Why It Sucks to Be a Nun (in Medieval Times)": "Why it sucks to be ...",
        "The Great Depression Explained Like You're 5": "Explained like you're 5",
        "Why You Wouldn't Survive in Ancient Egypt": "Would you survive ...",
        "Every Drug & Its Effect Explained in 17 Minutes": "Every ... explained",
        "What if Germany won WW2": "What if ...",
    }
    for title, key in cases.items():
        assert classify_text_pattern(title)["key"] == key, title
    # 'what do you think' không bị hiểu nhầm thành 'What if'
    assert classify_text_pattern("so what do you think?")["key"] != "What if ..."
