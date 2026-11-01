# -*- coding: utf-8 -*-
"""Collector TikTok phải mở lại Chrome và thử lại kênh khi socket CDP gãy."""
import json

import websocket as ws_lib

from app.collectors import tiktok


class FakeChrome:
    def __init__(self):
        self.restarts = 0
        self.closed_tabs = []

    def ensure_started(self, log=None):
        return True

    def restart(self, log=None):
        self.restarts += 1
        return True

    def is_alive(self):
        return False

    def open_tab(self):
        return "tid", "ws://fake"

    def close_tab(self, tid):
        self.closed_tabs.append(tid)


def _body(n):
    return json.dumps({"itemList": [
        {"id": str(i), "desc": f"v{i}", "createTime": 1700000000 + i,
         "stats": {"playCount": 100 * (i + 1)}} for i in range(n)]})


def _fake_tab_factory(fail_times):
    calls = {"n": 0}

    class FakeTab:
        def __init__(self, ws_url):
            pass

        def collect_api_bodies(self, *a, **k):
            calls["n"] += 1
            if calls["n"] <= fail_times:
                raise ws_lib.WebSocketConnectionClosedException("socket is already closed.")
            return [_body(3)]

        def close(self):
            pass

    return FakeTab, calls


def _collector(monkeypatch, fail_times):
    tab_cls, calls = _fake_tab_factory(fail_times)
    monkeypatch.setattr(tiktok, "CDPTab", tab_cls)
    monkeypatch.setattr(tiktok, "CDP_RETRY_DELAY_S", 0)
    chrome = FakeChrome()
    logs = []
    col = tiktok.TikTokCollector(chrome, log=logs.append)
    return col, chrome, calls, logs


def test_retries_after_closed_socket_then_succeeds(monkeypatch):
    col, chrome, calls, logs = _collector(monkeypatch, fail_times=1)
    res = col.collect_channel({"id": "tiktok:@x", "handle": "@x"})
    assert res.ok and len(res.videos) == 3
    assert calls["n"] == 2 and chrome.restarts == 1
    assert any("CDP gãy lần 1/3" in m for m in logs)


def test_gives_up_after_bounded_attempts(monkeypatch):
    col, chrome, calls, logs = _collector(monkeypatch, fail_times=99)
    res = col.collect_channel({"id": "tiktok:@x", "handle": "@x"})
    assert not res.ok
    assert calls["n"] == tiktok.CDP_MAX_ATTEMPTS
    assert "socket is already closed" in res.error
    assert len(chrome.closed_tabs) == tiktok.CDP_MAX_ATTEMPTS
