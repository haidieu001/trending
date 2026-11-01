# -*- coding: utf-8 -*-
"""Cấu hình tập trung cho Trend Radar.

Mọi đường dẫn suy ra từ thư mục gốc dự án (D:\\2026\\TRENDING) để chạy được cả
khi đóng gói EXE (PyInstaller) lẫn chạy python thường.
"""
import os
import sys
import json
import shutil

# ─────────────── Đường dẫn gốc ───────────────
if os.environ.get("TREND_RADAR_HOME"):
    ROOT_DIR = os.path.abspath(os.environ["TREND_RADAR_HOME"])
elif getattr(sys, "frozen", False):
    ROOT_DIR = os.path.dirname(sys.executable)
else:
    ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(ROOT_DIR, "data")
# ★ 2026-07-16: dùng bản CLONE từ Chrome THẬT (real profile → TikTok không chặn như profile ảo).
#   Clone gọn qua profile_cloner.fast_clone_profile (Local State device-id + cookie thật).
#   Nếu chưa clone thì fallback về chrome_profile ảo cũ.
_real_profile = os.path.join(ROOT_DIR, "chrome_profile_real")
CHROME_PROFILE_DIR = _real_profile if os.path.isdir(_real_profile) else os.path.join(ROOT_DIR, "chrome_profile")
EXPORT_DIR = os.path.join(ROOT_DIR, "exports")
LOG_DIR = os.path.join(DATA_DIR, "logs")
MEDIA_DIR = os.path.join(DATA_DIR, "media_review")
MEDIA_WORK_DIR = os.path.join(MEDIA_DIR, "_work")

DB_PATH = os.path.join(DATA_DIR, "trending.db")
WATCHLIST_PATH = os.path.join(DATA_DIR, "watchlist.json")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")

for _d in (DATA_DIR, EXPORT_DIR, LOG_DIR, MEDIA_DIR, MEDIA_WORK_DIR):
    os.makedirs(_d, exist_ok=True)

# Portable Electron extracts its bundled backend to a temporary directory.
# Seed a fresh, persistent data directory beside the portable executable.
if getattr(sys, "frozen", False):
    _bundled_data = os.path.join(os.path.dirname(sys.executable), "data")
    for _seed in ("niche_seeds.json", "product_seeds.json"):
        _source = os.path.join(_bundled_data, _seed)
        _target = os.path.join(DATA_DIR, _seed)
        if not os.path.exists(_target) and os.path.exists(_source):
            shutil.copy2(_source, _target)

# ─────────────── Web server ───────────────
# Mặc định chỉ nghe localhost. Muốn mở cho máy khác trong LAN: `python run.py --lan`
# hoặc đặt biến môi trường TREND_RADAR_HOST=0.0.0.0 (nên đặt access_token khi đó).
HOST = os.environ.get("TREND_RADAR_HOST", "127.0.0.1")
PORT = 8760
# Khóa truy cập đơn giản khi mở ra ngoài (đặt qua settings.json hoặc biến môi trường).
ACCESS_TOKEN = os.environ.get("TREND_RADAR_TOKEN", "")

# ─────────────── Chrome / CDP ───────────────
CDP_PORT = 9455           # cổng remote-debugging riêng, tránh đụng KICH BAN(9422)/VEO3_PRO(9222/9333)
CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
]

def find_chrome():
    for p in CHROME_CANDIDATES:
        if p and os.path.exists(p):
            return p
    return None

# ─────────────── Tham số scoring (xem app/scoring.py) ───────────────
# Ngưỡng outlier: 3–10x là vùng hành động; ≥ NOTABLE là đáng chú ý.
OUTLIER_ACTION_MIN = 3.0      # bắt đầu đáng làm
OUTLIER_NOTABLE = 10.0        # tín hiệu mạnh
OUTLIER_EXTREME = 20.0        # cẩn trọng: thường do yếu tố ngoại lai, khó lặp lại
BASELINE_WINDOW = 20          # median của N video gần nhất CÙNG định dạng
BASELINE_MIN_SAMPLES = 5      # cần tối thiểu bấy nhiêu video mới tính baseline tin cậy
FORMAT_MIN_CHANNELS = 2       # format phải xuất hiện ≥ bấy nhiêu kênh độc lập mới coi là tín hiệu
YOUNG_VIDEO_HOURS = 48        # video < ngưỡng này được chuẩn hóa theo tuổi; snapshot velocity dùng riêng cho Feed/Format

# ─────────────── Media review (chỉ chạy cho shortlist do người dùng chọn) ───────────────
MEDIA_MAX_FILE_MB = 80         # không tải video quá lớn từ nguồn công khai
MEDIA_FRAME_WIDTH = 720
# Luôn lấy hook thật trong 2 giây đầu, rồi thêm các mốc đại diện toàn video.
# Tách hai danh sách để 0.5 / 1.0 không bị hiểu nhầm thành 50% / 100% duration.
MEDIA_EARLY_FRAME_SECONDS = (0.0, 0.5, 1.0, 2.0)
MEDIA_FRAME_RATIOS = (0.25, 0.50, 0.75, 0.95)
WHISPER_MODEL = os.environ.get("TREND_RADAR_WHISPER_MODEL", "tiny")

def find_ytdlp():
    """Tìm yt-dlp cài cùng Python hoặc trong PATH."""
    return shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")

def find_ffmpeg():
    return shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")

def find_ffprobe():
    """ffprobe thường được cài cùng ffmpeg; dùng để đọc duration chính xác."""
    found = shutil.which("ffprobe") or shutil.which("ffprobe.exe")
    if found:
        return found
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        return None
    candidate = os.path.join(os.path.dirname(ffmpeg), "ffprobe.exe" if os.name == "nt" else "ffprobe")
    return candidate if os.path.exists(candidate) else None

# ─────────────── Thị trường & nền tảng ───────────────
MARKETS = ["VN", "US"]
PLATFORMS = ["tiktok", "youtube"]

# ─────────────── Tích hợp KICH BAN ───────────────
KICHBAN_API_BASE = "http://127.0.0.1:5000"   # web_app.py của KICH BAN (Flask)
KICHBAN_NICHES_DIR = r"D:\CODE TOOL\KICH BAN\niches"


# ─────────────── Settings động (đọc/ghi runtime) ───────────────
_DEFAULT_SETTINGS = {
    "access_token": "",
    "kichban_api_base": KICHBAN_API_BASE,
    "collect_scroll_batches": 4,     # số lần cuộn mỗi kênh khi thu thập
    "collect_delay_ms": 1600,        # nghỉ giữa các lần cuộn
    "gemini_api_key": "",
    "gemini_model": "gemini-3.5-flash",
}

def load_settings():
    s = dict(_DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    return s

def save_settings(s):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False
