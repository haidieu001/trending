# -*- coding: utf-8 -*-
"""Điểm khởi động Trend Radar.

  python run.py            → chạy server (waitress), mở http://127.0.0.1:8760
  python run.py --dev      → chạy Flask dev server (auto-reload, chỉ để phát triển)
  python run.py --collect  → thu thập 1 lần rồi thoát (dùng cho cron/scheduler)
  python run.py --collect --market US [--limit 3]
                           → chỉ thu thập kênh thị trường US (limit: chạy thử N kênh đầu)
  python run.py --collect --platform youtube --market US
                           → thu thập kênh YouTube (API, ~5 quota/kênh, không cần Chrome)
  python run.py --yt-discover [--niches id1,id2] [--top 8]
                           → tìm kênh YouTube cho các ngách platform=youtube trong niche_seeds.json
                             (yt-dlp, không tốn quota)
  python run.py --lan      → mở server cho máy khác trong LAN (mặc định chỉ 127.0.0.1)
  python run.py --api-only → chỉ chạy API, KHÔNG mở browser (Electron desktop spawn cái này)

  Biến môi trường:
    TREND_RADAR_PORT → đổi cổng (mặc định 8760)
"""
import os
import sys
import io
import webbrowser
import threading

# in được tiếng Việt ra console Windows
try:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
except Exception:
    pass

from app import config
# cho phép Electron/biến môi trường đổi cổng trước khi server dùng
try:
    config.PORT = int(os.environ.get("TREND_RADAR_PORT", config.PORT))
except Exception:
    pass
from app.server import create_app


def _open_browser():
    try:
        webbrowser.open(f"http://127.0.0.1:{config.PORT}/")
    except Exception:
        pass


def _arg_value(name):
    """Đọc giá trị của cờ dạng `--market US` hoặc `--market=US`."""
    argv = sys.argv[1:]
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return None


def main():
    args = set(sys.argv[1:])

    if "--lan" in args:
        config.HOST = "0.0.0.0"   # opt-in: mở cho máy khác trong LAN

    if "--yt-discover" in args:
        from app import db
        from app.yt_discover import run_youtube_discovery
        db.init_db()
        niches = _arg_value("--niches")
        res = run_youtube_discovery(niche_ids=niches.split(",") if niches else None,
                                    top_per_niche=int(_arg_value("--top") or 8))
        print(res if not res.get("ok") else f"Xong: thêm {res['added']} kênh YouTube.")
        sys.exit(0 if res.get("ok") else 1)

    if "--collect" in args:
        from app import db, pipeline
        db.init_db()
        market = (_arg_value("--market") or "").upper() or None
        if market and market not in config.MARKETS:
            print(f"--market phải là một trong {config.MARKETS}")
            sys.exit(2)
        platform = (_arg_value("--platform") or "tiktok").lower()
        if platform not in ("tiktok", "youtube"):
            print("--platform phải là tiktok hoặc youtube")
            sys.exit(2)
        channel_ids = None
        limit = _arg_value("--limit")
        if limit:
            chans = db.list_channels(active_only=True, platform=platform, market=market)
            channel_ids = [c["id"] for c in chans[:int(limit)]]
        res = pipeline.run_collection(channel_ids=channel_ids, market=market, platform=platform)
        if not res.get("ok"):
            print(f"Không chạy được: {res.get('error')}")
            sys.exit(1)
        import time
        try:
            while pipeline.STATE["running"]:
                time.sleep(2)
        finally:
            pipeline.stop_chrome()   # chỉ tắt Chrome do chính phiên này mở
        print("Thu thập xong.")
        return

    api_only = "--api-only" in args
    app = create_app()
    token = config.load_settings().get("access_token", "")
    print(f"\n  Trend Radar v{config.__dict__.get('__version__','0.1.0')}")
    print(f"  ➜ Local:   http://127.0.0.1:{config.PORT}/")
    if config.HOST != "127.0.0.1":
        print(f"  ➜ Mạng:    http://<IP-máy-này>:{config.PORT}/" + (f"?token={token}" if token else ""))
    if api_only:
        print(f"  🖥  Chế độ API-only (Electron desktop)")
    elif token:
        print(f"  🔒 Khóa truy cập đang BẬT (token trong data/settings.json)")
    else:
        print(f"  ⚠ Chưa đặt khóa — nếu mở ra Internet hãy đặt access_token trong Cài đặt.")
    # báo hiệu cho tiến trình cha (Electron) biết server đã sẵn sàng
    print("TREND_RADAR_READY", flush=True)
    print()

    if "--dev" in args:
        app.run(host=config.HOST, port=config.PORT, debug=True, use_reloader=True)
    else:
        if not api_only:
            threading.Timer(1.2, _open_browser).start()
        from waitress import serve
        serve(app, host=config.HOST, port=config.PORT, threads=8)


if __name__ == "__main__":
    main()
