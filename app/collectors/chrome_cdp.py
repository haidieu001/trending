# -*- coding: utf-8 -*-
"""Quản lý một Chrome RIÊNG của app + tiện ích CDP (Chrome DevTools Protocol) qua websocket thuần.

Không dùng Playwright: nói chuyện trực tiếp với Chrome qua /json endpoints + websocket
(giống cơ chế của KICH BAN). Nhờ đó Chrome là Chrome THẬT → TikTok không chặn như
headless/automation browser (đã kiểm chứng: navigator.webdriver=False, lấy được view).

Chrome dùng profile riêng tại config.CHROME_PROFILE_DIR và cổng CDP riêng
(config.CDP_PORT) để không đụng KICH BAN(9422)/VEO3_PRO(9222/9333).
"""
from __future__ import annotations

import os
import json
import time
import base64
import subprocess
import threading
import urllib.request

import websocket as ws_lib   # websocket-client

from .. import config


class ChromeManager:
    """Khởi động & giữ 1 tiến trình Chrome (profile riêng), cung cấp tab CDP để điều khiển."""

    def __init__(self, port=None, profile_dir=None, headless=False):
        self.port = port or config.CDP_PORT
        self.profile_dir = profile_dir or config.CHROME_PROFILE_DIR
        self.headless = headless
        self.proc = None
        self._lock = threading.Lock()
        os.makedirs(self.profile_dir, exist_ok=True)

    # ─────────── vòng đời tiến trình ───────────

    def _cdp_alive(self):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=2)
            return True
        except Exception:
            return False

    def ensure_started(self, log=None):
        log = log or (lambda m: None)
        if self._cdp_alive():
            return True
        chrome = config.find_chrome()
        if not chrome:
            raise RuntimeError("Không tìm thấy chrome.exe — cài Google Chrome hoặc sửa CHROME_CANDIDATES.")
        # ★ 2026-07-16: bộ cờ "CLEAN" khớp main Chrome của KICH BAN (real profile → TikTok/Google
        #   không nhận diện là bot). Profile là bản clone gọn từ Chrome THẬT (fast_clone_profile,
        #   có Local State device-id + cookie thật). KHÔNG headless (tín hiệu bot lớn nhất),
        #   KHÔNG --window-position=-32000 (Google/TikTok detect). DBSC đã bị cloner dọn → tắt trong flags.
        args = [
            chrome,
            f"--remote-debugging-port={self.port}",
            "--remote-allow-origins=*",
            f"--user-data-dir={self.profile_dir}",
            "--profile-directory=Default",
            "--no-first-run", "--no-default-browser-check",
            "--disable-session-crashed-bubble",
            "--hide-crash-restore-bubble",
            "--disable-popup-blocking",
            ("--disable-features=InfiniteSessionRestore,DeviceBoundSessionCredentials,"
             "ProfilePicker,OptimizationGuideModelDownloading,OptimizationGuideOnDeviceModel"),
            "--disable-component-update",
            "--window-size=1280,900",
        ]
        # ⚠ CLEAN mode KHÔNG BAO GIỜ headless — headless=new là dấu hiệu bot rõ nhất, TikTok chặn thẳng.
        log(f"🚀 Khởi động Chrome CLEAN (cổng CDP {self.port})…")
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(40):
            if self._cdp_alive():
                log("✅ Chrome sẵn sàng")
                return True
            time.sleep(0.5)
        raise RuntimeError("Chrome không mở được cổng CDP kịp thời.")

    def is_alive(self):
        return self._cdp_alive()

    def _browser_close(self, wait=8.0):
        """Đóng êm Chrome đang nghe cổng CDP riêng của app (Browser.close) để cookie/profile
        được ghi xuống đĩa. Trả True nếu cổng CDP đã tắt."""
        try:
            ver = self._http_json("/json/version")
            c = ws_lib.create_connection(ver["webSocketDebuggerUrl"], timeout=5, suppress_origin=True)
            c.send(json.dumps({"id": 1, "method": "Browser.close"}))
            try:
                c.recv()          # chờ Chrome nhận lệnh; đóng socket sớm có thể làm lệnh bị hủy
            except Exception:
                pass
            c.close()
        except Exception:
            pass
        t0 = time.time()
        while time.time() - t0 < wait:
            if not self._cdp_alive():
                return True
            time.sleep(0.5)
        return not self._cdp_alive()

    def restart(self, log=None):
        """Mở lại Chrome sau khi socket CDP gãy (cửa sổ bị đóng / Chrome thoát)."""
        log = log or (lambda m: None)
        if self._cdp_alive():
            return True        # Chrome còn sống (chỉ tab bị đóng) → mở tab mới là đủ
        return self.ensure_started(log)

    def stop(self):
        """Tắt Chrome mà CHÍNH phiên này đã khởi động (cổng CDP + profile riêng của app).

        Lưu ý: trên Windows, chrome.exe do Popen mở thường chỉ là tiến trình trung gian,
        thoát ngay (exit 0) sau khi giao cho tiến trình browser thật, nên self.proc không
        đại diện cho Chrome đang chạy → đóng qua CDP thay vì terminate().
        """
        if self.proc:
            self._browser_close()
            try:
                if self.proc.poll() is None:
                    self.proc.terminate()
            except Exception:
                pass
            self.proc = None

    # ─────────── tab CDP ───────────

    def _http_json(self, path):
        return json.loads(urllib.request.urlopen(
            f"http://127.0.0.1:{self.port}{path}", timeout=6).read())

    def open_tab(self):
        """Tạo tab mới, trả (target_id, ws_url)."""
        ver = self._http_json("/json/version")
        bws = ws_lib.create_connection(ver["webSocketDebuggerUrl"], timeout=12, suppress_origin=True)
        bws.send(json.dumps({"id": 1, "method": "Target.createTarget",
                             "params": {"url": "about:blank"}}))
        tid = json.loads(bws.recv()).get("result", {}).get("targetId", "")
        bws.close()
        if not tid:
            raise RuntimeError("Không mở được tab CDP.")
        ws_url = None
        for _ in range(20):
            for t in self._http_json("/json"):
                if t.get("id") == tid:
                    ws_url = t.get("webSocketDebuggerUrl")
                    break
            if ws_url:
                break
            time.sleep(0.25)
        if not ws_url:
            raise RuntimeError("Không thấy websocket của tab.")
        return tid, ws_url

    def close_tab(self, tid):
        try:
            ver = self._http_json("/json/version")
            c = ws_lib.create_connection(ver["webSocketDebuggerUrl"], timeout=8, suppress_origin=True)
            c.send(json.dumps({"id": 99, "method": "Target.closeTarget", "params": {"targetId": tid}}))
            c.recv(); c.close()
        except Exception:
            pass


class CDPTab:
    """Bọc 1 tab: điều hướng + chặn response API bằng Fetch domain + cuộn trang."""

    def __init__(self, ws_url, max_size=200_000_000):
        self.ws = ws_lib.create_connection(ws_url, timeout=30, suppress_origin=True, max_size=max_size)
        self._mid = 0

    def send(self, method, params=None):
        self._mid += 1
        self.ws.send(json.dumps({"id": self._mid, "method": method, "params": params or {}}))
        return self._mid

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass

    def collect_api_bodies(self, nav_url, url_pattern, max_scroll=4, scroll_delay=1.6,
                           settle=6.0, hard_deadline=None):
        """Điều hướng tới nav_url, chặn mọi response khớp url_pattern (glob), cuộn để nạp thêm.

        Trả list[str] body JSON thô. Kỹ thuật: Fetch.enable ở requestStage=Response,
        mỗi requestPaused → getResponseBody → continueRequest.
        """
        bodies = []
        self.send("Fetch.enable", {"patterns": [
            {"urlPattern": url_pattern, "requestStage": "Response"}]})
        self.send("Page.enable")
        self.send("Runtime.enable")
        self.send("Page.navigate", {"url": nav_url})

        t0 = time.time()
        deadline = hard_deadline or (settle + max_scroll * (scroll_delay + 1.5) + 8)
        scrolls = 0
        last_scroll = 0.0
        self.ws.settimeout(2)
        while time.time() - t0 < deadline:
            try:
                msg = json.loads(self.ws.recv())
            except ws_lib.WebSocketConnectionClosedException:
                raise          # Chrome/tab đã đóng → báo ngay cho collector thử lại
            except Exception:
                # hết message chờ → cuộn thêm nếu còn lượt
                if scrolls < max_scroll and (time.time() - last_scroll) > scroll_delay:
                    self.send("Runtime.evaluate",
                              {"expression": "window.scrollBy(0, document.body.scrollHeight)"})
                    scrolls += 1
                    last_scroll = time.time()
                continue
            if msg.get("method") == "Fetch.requestPaused":
                fid = msg["params"]["requestId"]
                body = self._get_body(fid)
                if body:
                    bodies.append(body)
                try:
                    self.send("Fetch.continueRequest", {"requestId": fid})
                except Exception:
                    pass
        return bodies

    def _get_body(self, request_id):
        gid = self.send("Fetch.getResponseBody", {"requestId": request_id})
        t1 = time.time()
        self.ws.settimeout(4)
        raw = ""
        while time.time() - t1 < 4:
            try:
                mm = json.loads(self.ws.recv())
            except ws_lib.WebSocketConnectionClosedException:
                raise
            except Exception:
                break
            if mm.get("id") == gid:
                res = mm.get("result") or {}
                raw = res.get("body", "") or ""
                if res.get("base64Encoded") and raw:
                    try:
                        raw = base64.b64decode(raw).decode("utf-8", "replace")
                    except Exception:
                        raw = ""
                break
        self.ws.settimeout(2)
        return raw
