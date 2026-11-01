# -*- coding: utf-8 -*-
"""Review video có chọn lọc cho Trend Radar.

Module này không quét hàng loạt và không lưu MP4 gốc. Khi người dùng chọn một outlier
công khai, yt-dlp tải bản tạm, ffmpeg rút khung hình thật, rồi bản tạm bị xóa. Kết quả lưu lại
chỉ là contact sheet, các frame mẫu, OCR (nếu có) và transcript tuỳ chọn.
"""
from __future__ import annotations

import hashlib
import base64
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import re
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import config, db

_RUN_LOCK = threading.Lock()
_RUNNING: set[str] = set()
_ACTIVE_STATES = {"queued", "downloading", "extracting", "transcribing", "gemini_analyzing"}
_ALLOWED_HOSTS = ("tiktok.com", "youtube.com", "youtu.be")


def _safe_key(video_id: str) -> str:
    return hashlib.sha256(video_id.encode("utf-8")).hexdigest()[:20]


def _review_dir(video_id: str) -> str:
    return os.path.join(config.MEDIA_DIR, _safe_key(video_id))


def _is_public_supported_url(url: str) -> bool:
    try:
        p = urlparse(url)
        host = (p.hostname or "").lower()
        return p.scheme in {"http", "https"} and any(host == x or host.endswith("." + x) for x in _ALLOWED_HOSTS)
    except Exception:
        return False


def _clean_error(value: str, limit: int = 900) -> str:
    value = " ".join((value or "").split())
    return value[:limit]


def sample_times(duration_s: float) -> list[float]:
    """Mốc frame có hook thật và các lát cắt bao phủ toàn video."""
    duration_s = max(0.0, float(duration_s or 0))
    if duration_s <= 0:
        return []
    last = max(0.0, duration_s - 0.05)
    requested = list(config.MEDIA_EARLY_FRAME_SECONDS)
    requested += [duration_s * ratio for ratio in config.MEDIA_FRAME_RATIOS]
    out: list[float] = []
    for at in requested:
        at = min(max(0.0, float(at)), last)
        if not any(abs(at - existing) < 0.12 for existing in out):
            out.append(at)
    return out


def _scene_times(video_path: str, duration_s: float) -> list[float]:
    """Phát hiện chuyển cảnh bằng ffmpeg; trả rỗng an toàn nếu codec không hỗ trợ."""
    ffmpeg = config.find_ffmpeg()
    if not ffmpeg:
        return []
    result = _run([
        ffmpeg, "-hide_banner", "-i", video_path,
        "-vf", "select='gt(scene,0.28)',showinfo", "-an", "-f", "null", "-",
    ], 90)
    times = []
    for raw in re.findall(r"pts_time:([0-9.]+)", result.stderr or ""):
        at = float(raw)
        if 0.05 < at < duration_s - 0.05 and not any(abs(at - x) < 0.35 for x in times):
            times.append(at)
    # Giữ contact sheet đủ đọc; ưu tiên các cảnh đầu nếu video dựng quá dày.
    return times[:36]


def timeline_sample_times(video_path: str, duration_s: float) -> list[float]:
    points = sample_times(duration_s) + _scene_times(video_path, duration_s)
    return sorted({round(x, 3) for x in points})


def _run(command: list[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def _download_public_video(url: str, work_dir: str) -> str:
    ytdlp = config.find_ytdlp()
    if ytdlp:
        command = [ytdlp]
    else:
        # Pip có thể cài package nhưng không đưa Scripts/ vào PATH trên Windows.
        try:
            import yt_dlp  # noqa: F401
            command = [sys.executable, "-m", "yt_dlp"]
        except ImportError as exc:
            raise RuntimeError("Chưa có yt-dlp. Cài yt-dlp để tải video công khai khi bạn chọn review.") from exc
    output = os.path.join(work_dir, "source.%(ext)s")
    result = _run(command + [
        "--no-playlist", "--no-progress", "--no-warnings", "--retries", "2",
        "--socket-timeout", "30", "--max-filesize", f"{config.MEDIA_MAX_FILE_MB}M",
        "--windows-filenames", "--output", output, url,
    ], timeout=210)
    if result.returncode:
        raise RuntimeError(_clean_error(result.stderr or result.stdout or "yt-dlp không tải được video."))
    files = [p for p in Path(work_dir).glob("source.*") if p.is_file() and p.suffix.lower() not in {".part", ".ytdl"}]
    if not files:
        raise RuntimeError("Không nhận được file video từ nguồn công khai.")
    source = max(files, key=lambda p: p.stat().st_size)
    if source.stat().st_size > config.MEDIA_MAX_FILE_MB * 1024 * 1024:
        raise RuntimeError(f"Video vượt giới hạn {config.MEDIA_MAX_FILE_MB} MB.")
    return str(source)


def _probe_duration(video_path: str, fallback: float = 0.0) -> float:
    probe = config.find_ffprobe()
    if not probe:
        return float(fallback or 0)
    result = _run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_path], 30)
    try:
        duration = float((result.stdout or "").strip())
        return duration if math.isfinite(duration) and duration > 0 else float(fallback or 0)
    except (TypeError, ValueError):
        return float(fallback or 0)


def _extract_frames(video_path: str, video_id: str, duration_s: float) -> tuple[list[dict], list[str]]:
    ffmpeg = config.find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("Chưa có ffmpeg. Không thể trích khung hình thật từ video.")
    review_dir = _review_dir(video_id)
    os.makedirs(review_dir, exist_ok=True)
    for old in Path(review_dir).glob("frame_*.jpg"):
        old.unlink(missing_ok=True)
    for old in (Path(review_dir) / "contact_sheet.jpg",):
        old.unlink(missing_ok=True)

    frames: list[dict] = []
    paths: list[str] = []
    for index, at_s in enumerate(timeline_sample_times(video_path, duration_s)):
        asset = f"frame_{index:02d}_{int(at_s * 1000):06d}.jpg"
        output = os.path.join(review_dir, asset)
        result = _run([
            # Đặt -ss sau -i để ưu tiên frame chính xác quanh hook, không chỉ keyframe gần nhất.
            ffmpeg, "-hide_banner", "-loglevel", "error", "-i", video_path, "-ss", f"{at_s:.3f}",
            "-frames:v", "1", "-vf", f"scale={config.MEDIA_FRAME_WIDTH}:-2", "-q:v", "2", "-y", output,
        ], 50)
        if result.returncode or not os.path.exists(output):
            continue
        frames.append({"asset": asset, "at_s": round(at_s, 2), "source": "timeline"})
        paths.append(output)
    if not frames:
        raise RuntimeError("Không trích được frame nào từ video tải về.")
    return frames, paths


def _make_contact_sheet(frame_paths: list[str], frames: list[dict], video_id: str) -> str:
    try:
        from PIL import Image, ImageDraw, ImageOps
    except ImportError as exc:
        raise RuntimeError("Thiếu Pillow nên chưa thể tạo contact sheet.") from exc
    images = []
    for path in frame_paths:
        with Image.open(path) as source:
            images.append(source.convert("RGB"))
    columns = min(4, len(images))
    cell_w, cell_h, label_h, gap = 360, 232, 28, 8
    rows = math.ceil(len(images) / columns)
    sheet = Image.new("RGB", (columns * cell_w + (columns + 1) * gap, rows * (cell_h + label_h) + (rows + 1) * gap), "#111827")
    draw = ImageDraw.Draw(sheet)
    for index, image in enumerate(images):
        col, row = index % columns, index // columns
        x, y = gap + col * (cell_w + gap), gap + row * (cell_h + label_h + gap)
        fitted = ImageOps.fit(image, (cell_w, cell_h), method=Image.Resampling.LANCZOS)
        sheet.paste(fitted, (x, y))
        draw.text((x + 8, y + cell_h + 7), f"{frames[index]['at_s']:.2f}s", fill="#e5e7eb")
    asset = "contact_sheet.jpg"
    sheet.save(os.path.join(_review_dir(video_id), asset), quality=88, optimize=True)
    return asset


def _extract_ocr(frame_paths: list[str], frames: list[dict] | None = None) -> tuple[str, str]:
    tesseract = shutil.which("tesseract") or shutil.which("tesseract.exe")
    if not tesseract:
        return "", "OCR chưa chạy: máy chưa có Tesseract. Frame thật vẫn sẵn để xem/đưa vào AI vision."
    try:
        import pytesseract
        from PIL import Image
        pytesseract.pytesseract.tesseract_cmd = tesseract
        chunks = []
        for index, path in enumerate(frame_paths):
            with Image.open(path) as image:
                text = " ".join(pytesseract.image_to_string(image, lang="eng").split())
                if text:
                    at = (frames or [{}])[index].get("at_s", 0) if index < len(frames or []) else 0
                    line = f"[{at:.2f}s] {text}"
                    if line not in chunks:
                        chunks.append(line)
        return "\n".join(chunks)[:12000], "OCR theo timestamp trên toàn bộ các frame timeline."
    except Exception as exc:
        return "", f"OCR chưa đọc được: {_clean_error(str(exc), 240)}"


def _transcribe(video_path: str) -> tuple[str, str, list[dict]]:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return "", "Whisper chưa được cài. Cài faster-whisper để trích toàn bộ lời thoại cục bộ.", []
    try:
        model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
        segments, info = model.transcribe(video_path, vad_filter=True, beam_size=3)
        timeline = []
        for segment in segments:
            value = segment.text.strip()
            if value:
                timeline.append({"start": round(segment.start, 2), "end": round(segment.end, 2), "text": value})
        text = " ".join(x["text"] for x in timeline)
        language = getattr(info, "language", "")
        return text[:24000], f"Transcript Whisper có timestamp ({config.WHISPER_MODEL}, ngôn ngữ: {language or 'không rõ'}).", timeline
    except Exception as exc:
        return "", f"Whisper chưa hoàn tất: {_clean_error(str(exc), 300)}", []


def build_review_prompt(video_id: str) -> str:
    video = db.get_video_for_media(video_id)
    review = db.get_media_review(video_id) or {}
    if not video:
        raise ValueError("Không tìm thấy video.")
    frames = []
    try:
        frames = json.loads(review.get("frames_json") or "[]")
    except json.JSONDecodeError:
        pass
    frame_list = ", ".join(f"{x.get('at_s')}s" for x in frames) or "chưa có"
    return f"""Bạn là nhà phân tích format video ngắn. Hãy phân tích bằng chứng dưới đây, không suy diễn chi tiết không xuất hiện trong frame hoặc transcript.

VIDEO
- Tiêu đề/caption: {video.get('title') or '(trống)'}
- Kênh: {video.get('channel_name') or video.get('channel_handle') or ''}
- Thị trường/ngách: {video.get('channel_market') or ''} / {video.get('channel_niche') or ''}
- Outlier: {float(video.get('outlier_score') or 0):.1f}x so với trung vị của kênh
- Thời lượng thực tế: {float(review.get('duration_s') or video.get('duration_s') or 0):.1f}s
- Frame đã trích: {frame_list}
- OCR frame đầu: {review.get('ocr_text') or '(không có / chưa cài OCR)'}
- Lời thoại: {review.get('transcript') or '(chưa được yêu cầu hoặc không trích được)'}
- Transcript timeline: {review.get('transcript_json') or '[]'}

TỆP ĐÍNH KÈM BẮT BUỘC
1. contact_sheet.jpg: khung hình thật được lấy từ video ở các mốc trên.
2. (Tuỳ chọn) từng frame JPG nếu cần xem kỹ.

Hãy trả lời bằng JSON hợp lệ theo schema:
{{
  "hook_0_2s": {{"visual": "", "spoken_or_text": "", "tension_or_promise": "", "evidence": [""]}},
  "visual_engine": "",
  "viewer_promise": "",
  "story_arc": [{{"start": 0, "end": 2, "beat": "", "narrative_role": "", "evidence": ["0.0-2.0s"]}}],
  "pacing_and_editing": "",
  "audio_and_language": "",
  "open_loops": [],
  "payoff_and_cta": "",
  "format_recipe": {{"fixed_parts": [], "variable_parts": [], "repeatable_sequence": []}},
  "timeline": [{{"start": 0, "end": 2, "spoken_text": "", "screen_text": "", "visual_action": "", "camera": "", "editing": "", "audio_event": "", "narrative_role": ""}}],
  "why_it_may_hold": ["phân biệt bằng chứng với giả thuyết"],
  "originality_plan": "cách tái sử dụng cơ chế mà không sao chép chủ đề/câu chữ/cảnh quay",
  "confidence": "low|medium|high",
  "needs_human_check": [],
  "evidence_limitations": "frame là mẫu đại diện; transcript không chứng minh mọi chi tiết hình ảnh"
}}

Nguyên tắc: outlier là tín hiệu đáng điều tra, không tự nó chứng minh format. Không biến caption thành mô tả cảnh quay khi không có bằng chứng."""


def ingest_blueprint(video_id: str, data) -> dict:
    """Xác thực và lưu kết quả multimodal; không tự gán video vào format."""
    if not db.get_video_for_media(video_id):
        return {"ok": False, "error": "Không tìm thấy video."}
    try:
        from .formats import _extract_json
        obj = _extract_json(data)
    except Exception as exc:
        return {"ok": False, "error": f"JSON không hợp lệ: {_clean_error(str(exc), 240)}"}
    required = ("hook_0_2s", "story_arc", "visual_engine", "payoff_and_cta", "format_recipe", "confidence", "evidence_limitations")
    missing = [key for key in required if key not in obj]
    if missing:
        return {"ok": False, "error": "Blueprint thiếu trường: " + ", ".join(missing)}
    if obj.get("confidence") not in {"low", "medium", "high"}:
        return {"ok": False, "error": "confidence phải là low, medium hoặc high."}
    if not isinstance(obj.get("story_arc"), list) or not isinstance(obj.get("format_recipe"), dict):
        return {"ok": False, "error": "story_arc/format_recipe sai cấu trúc."}
    obj["video_id"] = video_id
    obj["reviewed_at"] = int(time.time())
    db.update_media_review(video_id, blueprint_json=json.dumps(obj, ensure_ascii=False), blueprint_status="reviewed")
    return {"ok": True, "blueprint": obj}


def generate_blueprint_with_gemini(video_id: str) -> dict:
    """Gửi prompt + contact sheet tới Gemini, xác thực rồi lưu Blueprint trong một bước."""
    review = db.get_media_review(video_id) or {}
    if review.get("status") != "ready" or not review.get("contact_sheet"):
        return {"ok": False, "error": "Video chưa có contact sheet sẵn sàng."}
    settings = config.load_settings()
    api_key = (settings.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY", "")).strip()
    if not api_key:
        return {"ok": False, "error": "Chưa có Gemini API key. Hãy nhập trong Cài đặt."}
    model = (settings.get("gemini_model") or "gemini-3.5-flash").strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        return {"ok": False, "error": "Tên model Gemini không hợp lệ."}
    image_path = asset_path(video_id, review["contact_sheet"])
    if not image_path:
        return {"ok": False, "error": "Không đọc được contact sheet."}
    prompt = review.get("review_prompt") or build_review_prompt(video_id)
    with open(image_path, "rb") as source:
        image_b64 = base64.b64encode(source.read()).decode("ascii")
    payload = {
        "contents": [{"role": "user", "parts": [
            {"inline_data": {"mime_type": "image/jpeg", "data": image_b64}},
            {"text": prompt},
        ]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.15},
    }
    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload, timeout=180,
        )
        body = response.json()
        if response.status_code != 200:
            message = ((body.get("error") or {}).get("message") if isinstance(body, dict) else "") or response.text[:300]
            return {"ok": False, "error": f"Gemini trả lỗi {response.status_code}: {_clean_error(message, 360)}"}
        parts = (((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        text = "\n".join(x.get("text", "") for x in parts if isinstance(x, dict) and x.get("text"))
        if not text:
            return {"ok": False, "error": "Gemini không trả về Blueprint dạng text."}
        result = ingest_blueprint(video_id, text)
        if result.get("ok"):
            result["model"] = model
        return result
    except requests.RequestException as exc:
        return {"ok": False, "error": f"Không kết nối được Gemini: {_clean_error(str(exc), 300)}"}


def _upload_gemini_file(path: str, api_key: str) -> dict:
    """Resumable upload theo Gemini Files API; dùng cho video gốc trước khi xóa local."""
    size = os.path.getsize(path)
    suffix = Path(path).suffix.lower()
    mime = {".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
            ".avi": "video/avi", ".mpeg": "video/mpeg", ".mpg": "video/mpg"}.get(suffix, "video/mp4")
    start = requests.post(
        "https://generativelanguage.googleapis.com/upload/v1beta/files",
        headers={"x-goog-api-key": api_key, "X-Goog-Upload-Protocol": "resumable",
                 "X-Goog-Upload-Command": "start", "X-Goog-Upload-Header-Content-Length": str(size),
                 "X-Goog-Upload-Header-Content-Type": mime, "Content-Type": "application/json"},
        json={"file": {"display_name": "trend-radar-review"}}, timeout=30,
    )
    if start.status_code not in (200, 201):
        raise RuntimeError(f"Gemini không mở được phiên upload ({start.status_code}).")
    upload_url = start.headers.get("X-Goog-Upload-URL") or start.headers.get("x-goog-upload-url")
    if not upload_url:
        raise RuntimeError("Gemini không trả upload URL.")
    with open(path, "rb") as source:
        uploaded = requests.post(upload_url, headers={"Content-Length": str(size),
                                 "X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize"},
                                 data=source, timeout=240)
    if uploaded.status_code not in (200, 201):
        raise RuntimeError(f"Gemini upload video thất bại ({uploaded.status_code}).")
    file_info = (uploaded.json() or {}).get("file") or {}
    if not file_info.get("name") or not file_info.get("uri"):
        raise RuntimeError("Gemini không trả thông tin file video.")
    return {**file_info, "mimeType": file_info.get("mimeType") or file_info.get("mime_type") or mime}


def generate_blueprint_from_video(video_id: str, video_path: str) -> dict:
    """Cho Gemini đọc video gốc (hình + âm thanh + timeline), xóa file remote sau khi dùng."""
    settings = config.load_settings()
    api_key = (settings.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY", "")).strip()
    model = (settings.get("gemini_model") or "gemini-3.5-flash").strip()
    if not api_key:
        return {"ok": False, "error": "Chưa có Gemini API key."}
    remote = None
    try:
        remote = _upload_gemini_file(video_path, api_key)
        for _ in range(36):
            status = requests.get(f"https://generativelanguage.googleapis.com/v1beta/{remote['name']}",
                                  headers={"x-goog-api-key": api_key}, timeout=30)
            info = (status.json() or {}) if status.status_code == 200 else {}
            state = info.get("state", "")
            if state == "ACTIVE":
                remote.update(info); break
            if state == "FAILED":
                raise RuntimeError("Gemini xử lý video thất bại.")
            time.sleep(2)
        else:
            raise RuntimeError("Gemini xử lý video quá thời gian chờ.")
        prompt = build_review_prompt(video_id).replace(
            "contact_sheet.jpg: khung hình thật được lấy từ video ở các mốc trên.",
            "video gốc đính kèm: hãy đọc cả hình, chuyển động và âm thanh theo timeline; contact sheet chỉ là bằng chứng phụ.")
        payload = {"contents": [{"role": "user", "parts": [
            {"file_data": {"mime_type": remote.get("mimeType", "video/mp4"), "file_uri": remote["uri"]}},
            {"text": prompt},
        ]}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0.15}}
        response = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                                 json=payload, timeout=240)
        body = response.json()
        if response.status_code != 200:
            message = ((body.get("error") or {}).get("message") if isinstance(body, dict) else "") or response.text[:300]
            return {"ok": False, "error": f"Gemini trả lỗi {response.status_code}: {_clean_error(message, 360)}"}
        parts = (((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        text = "\n".join(x.get("text", "") for x in parts if isinstance(x, dict) and x.get("text"))
        result = ingest_blueprint(video_id, text)
        if result.get("ok"):
            result.update({"model": model, "evidence_mode": "full_video"})
        return result
    except (requests.RequestException, RuntimeError) as exc:
        return {"ok": False, "error": _clean_error(str(exc), 360)}
    finally:
        if remote and remote.get("name"):
            try:
                requests.delete(f"https://generativelanguage.googleapis.com/v1beta/{remote['name']}",
                                headers={"x-goog-api-key": api_key}, timeout=30)
            except requests.RequestException:
                pass


def _write_prompt(video_id: str) -> str:
    prompt = build_review_prompt(video_id)
    db.update_media_review(video_id, review_prompt=prompt)
    return prompt


def _run_review(video_id: str, transcribe: bool, gemini_video: bool = False) -> None:
    work_dir = ""
    try:
        video = db.get_video_for_media(video_id)
        if not video:
            raise ValueError("Không tìm thấy video.")
        url = video.get("url") or ""
        if not _is_public_supported_url(url):
            raise ValueError("Chỉ hỗ trợ URL TikTok/YouTube công khai được chọn từ danh sách video.")
        db.update_media_review(video_id, status="downloading", source_url=url, error="")
        work_dir = tempfile.mkdtemp(prefix="review_", dir=config.MEDIA_WORK_DIR)
        source = _download_public_video(url, work_dir)
        duration_s = _probe_duration(source, float(video.get("duration_s") or 0))
        if duration_s <= 0:
            raise RuntimeError("Không xác định được thời lượng video để lấy mẫu frame.")

        db.update_media_review(video_id, status="extracting", duration_s=duration_s)
        frames, frame_paths = _extract_frames(source, video_id, duration_s)
        contact_sheet = _make_contact_sheet(frame_paths, frames, video_id)
        ocr_text, ocr_note = _extract_ocr(frame_paths, frames)
        db.update_media_review(
            video_id, duration_s=duration_s, frames_json=json.dumps(frames, ensure_ascii=False),
            contact_sheet=contact_sheet, ocr_text=ocr_text, transcript="", transcript_note=ocr_note,
        )

        if transcribe:
            db.update_media_review(video_id, status="transcribing")
            transcript, transcript_note, transcript_timeline = _transcribe(source)
            db.update_media_review(video_id, transcript=transcript, transcript_note=transcript_note,
                                   transcript_json=json.dumps(transcript_timeline, ensure_ascii=False))

        _write_prompt(video_id)
        gemini_error = ""
        if gemini_video:
            db.update_media_review(video_id, status="gemini_analyzing", error="")
            generated = generate_blueprint_from_video(video_id, source)
            if not generated.get("ok"):
                gemini_error = generated.get("error", "Gemini chưa tạo được Blueprint.")
        db.update_media_review(video_id, status="ready", error=gemini_error)
    except Exception as exc:
        db.update_media_review(video_id, status="failed", error=_clean_error(str(exc)))
    finally:
        if work_dir and os.path.commonpath([os.path.abspath(work_dir), os.path.abspath(config.MEDIA_WORK_DIR)]) == os.path.abspath(config.MEDIA_WORK_DIR):
            shutil.rmtree(work_dir, ignore_errors=True)
        with _RUN_LOCK:
            _RUNNING.discard(video_id)


def start_review(video_id: str, transcribe: bool = False, gemini_video: bool = False) -> dict:
    if not db.get_video_for_media(video_id):
        return {"ok": False, "error": "Không tìm thấy video."}
    with _RUN_LOCK:
        if video_id in _RUNNING:
            return {"ok": True, "started": False, "status": db.get_media_review(video_id) or {"status": "queued"}}
        _RUNNING.add(video_id)
        db.update_media_review(video_id, status="queued", requested_at=int(time.time()), error="")
        threading.Thread(target=_run_review, args=(video_id, bool(transcribe), bool(gemini_video)), daemon=True, name=f"media-{_safe_key(video_id)}").start()
    return {"ok": True, "started": True, "status": "queued"}


def detail(video_id: str) -> dict | None:
    video = db.get_video_for_media(video_id)
    if not video:
        return None
    review = db.get_media_review(video_id) or {}
    try:
        review["frames"] = json.loads(review.get("frames_json") or "[]")
    except json.JSONDecodeError:
        review["frames"] = []
    review.pop("frames_json", None)
    for field in ("transcript_json", "blueprint_json"):
        try:
            review[field.removesuffix("_json")] = json.loads(review.get(field) or ("[]" if field == "transcript_json" else "{}"))
        except json.JSONDecodeError:
            review[field.removesuffix("_json")] = [] if field == "transcript_json" else {}
    return {"video": video, "review": review}


def asset_path(video_id: str, asset: str) -> str | None:
    """Chỉ trả tệp dẫn xuất thuộc đúng review; chặn path traversal."""
    if not asset or os.path.basename(asset) != asset or asset not in {"contact_sheet.jpg"} | {x.get("asset", "") for x in (detail(video_id) or {}).get("review", {}).get("frames", [])}:
        return None
    root = os.path.abspath(_review_dir(video_id))
    path = os.path.abspath(os.path.join(root, asset))
    if os.path.commonpath([root, path]) != root or not os.path.isfile(path):
        return None
    return path


def candidates(market: str | None = None, limit: int = 80, include_extreme: bool = False) -> list[dict]:
    return db.media_candidates(market=market, limit=max(1, min(int(limit), 200)), include_extreme=include_extreme)
