# -*- coding: utf-8 -*-
"""Lớp AI phân tích format — tách FORMAT khỏi TOPIC, gom cụm, sinh ý tưởng.

Theo đúng bài viết: đưa ~20 outlier (tiêu đề + hook + score) cho AI, yêu cầu:
  1. Gom thành 5 format lặp lại, mô tả quy luật từng format.
  2. Xếp hạng format nào dễ tái sử dụng sang chủ đề mới.
  3. Với format mạnh nhất, sinh tối đa 6 ý tưởng thử nghiệm (hook ≤8 từ + hình ảnh
     2 giây đầu), mỗi ý tưởng chỉ rõ biến đang kiểm tra.

Vì người dùng chọn TÁI DÙNG Gemini/GPT web của KICH BAN (không tốn phí API), lớp này
KHÔNG tự gọi model. Nó (a) sinh sẵn PROMPT chuẩn để chạy qua bất kỳ AI nào, và
(b) NHẬN JSON kết quả AI trả về rồi lưu vào formats/ideas. Nếu sau này muốn tự động
hoàn toàn, chỉ cần thêm 1 hàm gọi AI ở giữa — kiến trúc đã chừa sẵn.
"""
from __future__ import annotations

import json
import os
import re
import requests

from . import db, config


def _gather_blueprints(market=None, limit=25):
    """Chỉ dùng video đã qua multimodal review; title không còn là bằng chứng chính."""
    rows = db.reviewed_blueprints(market=market, limit=limit)
    items = []
    for r in rows:
        try:
            blueprint = json.loads(r.get("blueprint_json") or "{}")
        except json.JSONDecodeError:
            continue
        items.append({
            "video_id": r["video_id"],
            "title": (r["title"] or "")[:160],
            "score": round(r["outlier_score"], 1),
            "market": r.get("channel_market", ""),
            "niche": r.get("channel_niche", ""),
            "channel": r.get("channel_name", "") or r["channel_id"],
            "url": r["url"],
            "blueprint": blueprint,
        })
    return items


CLUSTERING_INSTRUCTIONS = """Bạn là nhà phân tích nội dung short-form. Dưới đây là các VIDEO BLUEPRINT đã qua multimodal review, thuộc vùng 3–20x. Mỗi nhận định trong blueprint phải được xem trong giới hạn evidence/limitations của nó.

NHIỆM VỤ (KHÔNG brainstorm chủ đề ở bước này — chỉ TÌM QUY LUẬT):
1. Bỏ qua nhãn `text_pattern` nếu chỉ là kiểu câu (vd “cách…”, “câu hỏi…”). FORMAT chỉ hợp lệ khi bạn chỉ ra được recipe tái dùng: hook_mechanism → story_arc → visual_engine/pacing → payoff. Tách nó khỏi TOPIC (chủ đề thay được) và TREND TRIGGER (sound/meme/sự kiện).
2. Gom thành TỐI ĐA 5 Format DNA có cấu trúc lặp qua ít nhất 2 kênh độc lập. Nếu chưa đủ 2 kênh, không tạo format; đưa vào `insufficient_evidence`.
3. Với mỗi recipe: mô tả quy luật giữ chân, biến nào được phép thay, rủi ro originality/AI, và reusability 0-100.
4. Chỉ chọn tối đa 1 recipe mạnh nhất để sinh 6 Ý TƯỞNG thử nghiệm (không phải 30 bản clone) cho ngách "@@NICHE@@" thị trường "@@MARKET@@". Mỗi ý tưởng phải nêu biến đang thử: hook, visual_engine hoặc payoff.

QUAN TRỌNG:
- Ưu tiên creator độc lập. Đừng kết luận chỉ vì một kênh đăng nhiều bản tương tự.
- Không hứa viral và không đề xuất sao chép trực tiếp. Mỗi recipe phải có originality_plan: góc nhìn/insight riêng, biến số nội dung và cách tránh video bị interchangeable.
- Nếu không có hình/transcript, nói rõ giới hạn. Title/hook chỉ là bằng chứng phụ.

TRẢ VỀ DUY NHẤT một khối JSON hợp lệ theo schema:
{
  "formats": [
    {"label": "...", "key": "...", "rule": "...", "viewer_promise": "...", "hook_mechanism": "...", "story_arc": [], "visual_engine": "...", "pacing": "...", "payoff": "...", "fixed_parts": [], "variable_parts": [], "topic_variables": ["..."], "originality_plan": "...", "needs_visual_review": false, "reusability": 0-100, "example_videos": ["video_id"], "evidence_timestamps": {"video_id":["0-2s"]}}
  ],
  "insufficient_evidence": [],
  "best_format_key": "...",
  "ideas": [
    {"hook": "...", "first_2s": "...", "idea": "...", "test_variable": "hook|visual_engine|payoff", "ai_rank": 1}
  ]
}
Không giải thích gì thêm ngoài khối JSON."""


def build_clustering_prompt(market=None, niche="", limit=25):
    items = _gather_blueprints(market=market, limit=limit)
    if not items:
        return "(Chưa có Video Blueprint đã review. Hãy vào Đọc video, nhập JSON Blueprint trước khi chưng cất format.)"
    if len({x["channel"] for x in items}) < 2:
        return "(Chưa đủ ít nhất 2 kênh độc lập có Video Blueprint để chưng cất format.)"
    header = (CLUSTERING_INSTRUCTIONS
              .replace("@@NICHE@@", niche or "(ngách của bạn)")
              .replace("@@MARKET@@", market or "(thị trường)"))
    data_block = json.dumps(items, ensure_ascii=False, indent=1)
    return f"{header}\n\n=== {len(items)} VIDEO BLUEPRINT ĐÃ REVIEW ===\n{data_block}"


def _extract_json(text):
    """Rút khối JSON đầu tiên trong text (AI hay bọc trong ```json ... ```)."""
    if isinstance(text, (dict, list)):
        return text
    s = str(text).strip()
    if "```" in s:
        # lấy phần trong fence
        import re
        m = re.search(r"```(?:json)?\s*(.*?)```", s, re.S)
        if m:
            s = m.group(1).strip()
    # cắt từ dấu { đầu đến } cuối
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        s = s[i:j + 1]
    return json.loads(s)


def ingest_ai_result(data, market="", niche=""):
    """Nhận kết quả AI (dict đã parse HOẶC chuỗi JSON/text) → lưu formats + ideas."""
    try:
        obj = _extract_json(data)
    except Exception as e:
        return {"ok": False, "error": f"JSON không hợp lệ: {e}"}

    n_fmt = 0
    for fm in obj.get("formats", []):
        key = fm.get("key") or fm.get("label", "")
        if not key:
            continue
        recipe = {k: fm.get(k) for k in (
            "viewer_promise", "hook_mechanism", "story_arc", "visual_engine", "pacing",
            "payoff", "fixed_parts", "variable_parts", "topic_variables", "originality_plan",
            "needs_visual_review", "example_videos", "evidence_timestamps"
        ) if fm.get(k) not in (None, "", [])}
        # Không lưu nhãn như một recipe xác nhận nếu AI tự khai thiếu visual review.
        if recipe.get("needs_visual_review") is True:
            continue
        evidence_ids = set(recipe.get("example_videos") or [])
        sources = {r["channel_id"] for r in db.reviewed_blueprints(market=market or None, limit=200)
                   if r["video_id"] in evidence_ids}
        if len(sources) < 2:
            continue
        db.upsert_format(key, fm.get("label", key), description=fm.get("rule", ""),
                         reusability=int(fm.get("reusability", 0) or 0),
                         recipe_json=json.dumps(recipe, ensure_ascii=False))
        n_fmt += 1

    best_label = ""
    best_key = obj.get("best_format_key", "")
    for fm in obj.get("formats", []):
        if (fm.get("key") or fm.get("label")) == best_key:
            best_label = fm.get("label", best_key)
            break

    saved_keys = {r["key"] for r in db.list_formats(limit=500)}
    if best_key not in saved_keys:
        best_key = ""
        best_label = ""

    n_idea = 0
    for idea in obj.get("ideas", []):
        if not best_key:
            continue
        db.add_idea(market=market, niche=niche,
                    format_label=best_label or best_key,
                    format_key=best_key,
                    hook=idea.get("hook", ""), first_2s=idea.get("first_2s", ""),
                    idea=idea.get("idea", ""), ai_rank=int(idea.get("ai_rank", 0) or 0))
        n_idea += 1

    return {"ok": True, "formats": n_fmt, "ideas": n_idea}


def distill_with_gemini(market=None, niche="", limit=25):
    """Chưng cất Format DNA và lưu kết quả trong một nút, không qua clipboard."""
    prompt = build_clustering_prompt(market=market, niche=niche, limit=limit)
    if prompt.startswith("("):
        return {"ok": False, "error": prompt.strip("()")}
    settings = config.load_settings()
    key = (settings.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY", "")).strip()
    model = (settings.get("gemini_model") or "gemini-3.5-flash").strip()
    if not key:
        return {"ok": False, "error": "Chưa có Gemini API key trong Cài đặt."}
    if not re.fullmatch(r"[A-Za-z0-9._-]+", model):
        return {"ok": False, "error": "Tên model Gemini không hợp lệ."}
    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                  "generationConfig": {"responseMimeType": "application/json", "temperature": 0.15}},
            timeout=240,
        )
        body = response.json()
        if response.status_code != 200:
            message = ((body.get("error") or {}).get("message") if isinstance(body, dict) else "") or response.text[:300]
            return {"ok": False, "error": f"Gemini trả lỗi {response.status_code}: {message[:360]}"}
        parts = (((body.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        text = "\n".join(x.get("text", "") for x in parts if isinstance(x, dict) and x.get("text"))
        result = ingest_ai_result(text, market=market or "", niche=niche)
        result["model"] = model
        return result
    except requests.RequestException as exc:
        return {"ok": False, "error": f"Không kết nối được Gemini: {str(exc)[:300]}"}
