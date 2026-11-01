# -*- coding: utf-8 -*-
"""Gemini AI assistant cho YouTube Research — chat trực tiếp trong app.

Dùng Gemini API (đã cấu hình) để:
1. Phân tích link kênh YouTube user paste vào → gợi ý niche/keyword
2. Gợi ý keywords search cho YouTube dựa trên mô tả lĩnh vực
3. Trao đổi tự do về chiến lược content/niche
"""
from __future__ import annotations

import json
import re
import requests

from .. import config

SYSTEM_PROMPT = """Bạn là chuyên gia nghiên cứu nội dung YouTube & TikTok. Bạn giúp người dùng:
1. Phân tích kênh YouTube từ link/tên kênh → xác định niche, phong cách, điểm mạnh
2. Gợi ý từ khóa tìm kiếm (search keywords) để tìm kênh YouTube tương tự hoặc cùng niche
3. Nghiên cứu & đề xuất niche tiềm năng dựa trên xu hướng
4. Đánh giá tiềm năng kênh YouTube cho việc tái sử dụng nội dung trên TikTok

NGUYÊN TẮC:
- Trả lời ngắn gọn, thực tế, có thể hành động ngay
- Khi phân tích kênh, nêu rõ: niche, đặc trưng, subscriber tier, content style
- Luôn trả lời bằng tiếng Việt trừ khi user nói tiếng Anh

BẮT BUỘC VỀ KEYWORDS:
Mỗi khi bạn gợi ý từ khóa tìm kiếm (search keywords), bạn PHẢI đặt chúng trong một JSON array bên trong code block có nhãn "keywords" như sau:

```keywords
["keyword 1", "keyword 2", "keyword 3"]
```

Quy tắc:
- LUÔN LUÔN dùng format ```keywords ... ``` khi có từ khóa gợi ý
- JSON array phải hợp lệ, mỗi keyword là 1 string
- Đặt block này Ở CUỐI câu trả lời, sau phần phân tích
- KHÔNG bỏ qua block này — app cần parse để tạo nút tìm kiếm nhanh
- Ngay cả khi user không yêu cầu keywords, nếu câu hỏi liên quan đến niche/kênh, hãy gợi ý keywords

Ví dụ đúng:
```keywords
["funny sports reaction", "comedy sports commentary", "sports hot take shorts"]
```
"""


def _get_gemini_config():
    settings = config.load_settings()
    key = (settings.get("gemini_api_key") or "").strip()
    model = (settings.get("gemini_model") or "gemini-2.5-flash").strip()
    if not key:
        raise ValueError("Chưa có Gemini API key trong Cài đặt.")
    return key, model


def _extract_keywords(reply):
    """Parse keywords từ reply Gemini — nhiều fallback levels.

    Level 1: ```keywords [...] ``` block (format chuẩn)
    Level 2: ```json [...] ``` hoặc ``` [...] ```
    Level 3: JSON array đứng riêng trên 1+ dòng: ["...", "..."]
    Level 4: Danh sách bullet/numbered có dấu ngoặc kép: - "keyword"
    Level 5: Danh sách dạng **keyword** hoặc `keyword`
    """
    keywords = []

    # Level 1: ```keywords block
    m = re.search(r"```keywords\s*\n(.*?)```", reply, re.S)
    if m:
        try:
            keywords = json.loads(m.group(1).strip())
            if isinstance(keywords, list) and keywords:
                return keywords
        except json.JSONDecodeError:
            pass

    # Level 2: ```json block hoặc generic code block chứa JSON array
    m = re.search(r"```(?:json)?\s*\n(\[.*?\])```", reply, re.S)
    if m:
        try:
            keywords = json.loads(m.group(1).strip())
            if isinstance(keywords, list) and keywords:
                return keywords
        except json.JSONDecodeError:
            pass

    # Level 3: JSON array đứng riêng (dòng bắt đầu bằng [" )
    m = re.search(r'^\s*(\["[^"]+?"(?:\s*,\s*"[^"]+?")*\])\s*$', reply, re.M)
    if m:
        try:
            keywords = json.loads(m.group(1))
            if isinstance(keywords, list) and keywords:
                return keywords
        except json.JSONDecodeError:
            pass

    # Level 4: Bullet list dạng - "keyword" hoặc * "keyword" hoặc 1. "keyword"
    bullets = re.findall(r'(?:^|\n)\s*(?:[-*•]|\d+[.)]) +"([^"]{3,80})"', reply)
    if len(bullets) >= 3:
        return bullets

    # Level 4b: Bullet list dạng - keyword (không ngoặc kép, nhưng trên dòng riêng,
    # trong section "từ khóa" / "keyword")
    kw_section = re.search(
        r"(?:từ khóa|keyword|search term|tìm kiếm)[^\n]*\n((?:\s*[-*•]\s*.+\n?)+)",
        reply, re.I
    )
    if kw_section:
        raw_bullets = re.findall(r'[-*•]\s*["`]?(.+?)["`]?\s*$', kw_section.group(1), re.M)
        cleaned = [b.strip().strip('"').strip("'").strip("`").strip("*") for b in raw_bullets]
        cleaned = [b for b in cleaned if 3 <= len(b) <= 80 and not b.startswith("http")]
        if len(cleaned) >= 3:
            return cleaned

    # Level 5: **keyword** hoặc `keyword` patterns sau section header chứa "keyword"
    kw_section2 = re.search(
        r"(?:từ khóa|keyword|search)[^\n]*\n((?:.+\n?){3,20})",
        reply, re.I
    )
    if kw_section2:
        bold_kw = re.findall(r'\*\*([^*]{3,60})\*\*', kw_section2.group(1))
        if len(bold_kw) >= 3:
            return bold_kw
        code_kw = re.findall(r'`([^`]{3,60})`', kw_section2.group(1))
        if len(code_kw) >= 3:
            return code_kw

    # Level 6: Numbered list dạng 1. keyword hoặc 1) keyword (trong section keyword)
    if kw_section2:
        numbered = re.findall(r'\d+[.)]\s*["`*]?([^"`*\n]{3,80})["`*]?', kw_section2.group(1))
        cleaned = [n.strip().strip('"').strip("'").strip("`").strip("*") for n in numbered]
        cleaned = [c for c in cleaned if 3 <= len(c) <= 80]
        if len(cleaned) >= 3:
            return cleaned

    return keywords


def chat(messages, channel_context=None):
    """Gọi Gemini chat với lịch sử hội thoại.

    Args:
        messages: list of {"role": "user"|"model", "text": "..."}
        channel_context: optional dict với thông tin kênh đã lưu (để AI có context)

    Returns:
        {"ok": True, "reply": "...", "keywords": [...], "model": "..."}
    """
    key, model = _get_gemini_config()

    # Build contents cho Gemini multi-turn
    contents = []

    # System instruction qua systemInstruction field (Gemini API hỗ trợ)
    system_text = SYSTEM_PROMPT
    if channel_context:
        system_text += f"\n\nCONTEXT: User đã lưu {channel_context.get('total', 0)} kênh YouTube trong app."
        if channel_context.get("niches"):
            system_text += f"\nCác niche đã tìm: {', '.join(channel_context['niches'])}"
        if channel_context.get("recent_searches"):
            system_text += f"\nTìm kiếm gần đây: {', '.join(channel_context['recent_searches'])}"

    for msg in messages:
        role = msg.get("role", "user")
        text = msg.get("text", "")
        contents.append({
            "role": role,
            "parts": [{"text": text}]
        })

    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={
                "systemInstruction": {"parts": [{"text": system_text}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.7, "maxOutputTokens": 4096},
            },
            timeout=60,
        )
        body = response.json()
        if response.status_code != 200:
            err = ((body.get("error") or {}).get("message") if isinstance(body, dict) else "") or response.text[:300]
            return {"ok": False, "error": f"Gemini lỗi {response.status_code}: {err[:360]}"}

        parts = (((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        reply = "\n".join(x.get("text", "") for x in parts if isinstance(x, dict) and x.get("text"))

        # Parse keywords (multi-level fallback)
        keywords = _extract_keywords(reply)

        return {"ok": True, "reply": reply, "keywords": keywords, "model": model}

    except requests.RequestException as e:
        return {"ok": False, "error": f"Không kết nối Gemini: {str(e)[:300]}"}


def suggest_keywords(description, num=10):
    """Shortcut: gợi ý keywords từ mô tả lĩnh vực."""
    prompt = f"""Gợi ý {num} từ khóa tìm kiếm YouTube (cả tiếng Anh lẫn tiếng Việt) để tìm các kênh về lĩnh vực sau:

{description}

Từ khóa phải cụ thể, không quá chung. Đặt trong block:
```keywords
["keyword1", "keyword2", ...]
```"""
    return chat([{"role": "user", "text": prompt}])


def analyze_channels(channel_urls):
    """Phân tích link kênh YouTube → gợi ý niche + keywords tương tự."""
    links = "\n".join(f"- {u}" for u in channel_urls)
    prompt = f"""Phân tích các kênh YouTube sau:
{links}

Giúp tôi:
1. Xác định niche/lĩnh vực chung
2. Điểm mạnh về nội dung
3. Đánh giá tiềm năng tái sử dụng trên TikTok
4. Gợi ý 10-15 từ khóa tìm kiếm YouTube kênh tương tự

Đặt keywords trong block:
```keywords
["keyword1", "keyword2", ...]
```"""
    return chat([{"role": "user", "text": prompt}])
