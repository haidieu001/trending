# Trend Radar — hướng dẫn cho Codex

Trước khi thay đổi phần phát hiện/chưng cất format, bắt buộc đọc đầy đủ:
[NGUYÊN TẮC CHƯNG CẤT FORMAT.md](NGUYÊN%20TẮC%20CHƯNG%20CẤT%20FORMAT.md).

Tóm tắt bất biến:

- `format_key` gắn tự động hiện là **text pattern**, không phải format recipe đã xác nhận.
- Không suy ra hiệu quả chỉ từ các video thắng; dùng cả bài không đạt, creator độc lập,
  hit rate có cận tin cậy, channel-adjusted lift và snapshot momentum.
- Vùng 3–20x là bằng chứng tái sử dụng ban đầu; `extreme` ≥20x chỉ là tín hiệu cần
  điều tra trigger ngoại lai, không được dùng để nâng tỷ lệ trúng.
- ≥2 kênh là candidate; “proven” cần ≥3 kênh, ≥8 bài, lift ≥1,25 và Wilson lower
  bound ≥15%. Áp dụng lại điều kiện này sau mọi filter thị trường/AI.
- Không được làm suy giảm originality: AI feasibility không đủ để quyết định sản xuất.

Sau khi sửa logic Python, chạy `python -m pytest tests -q`; sau khi sửa UI desktop,
chạy `npm.cmd run build` trong thư mục `desktop`.
# Media evidence: read `MEDIA REVIEW & BẰNG CHỨNG VIDEO.md` before inferring a video format from frames, OCR, or transcript. Do not call sampled frames a full visual read, and do not turn one reviewed outlier into a proven recipe.

# Context Dự Án YouTube US AI Faceless (Tự động tải ở mọi phiên làm việc)
- Kế hoạch tổng thể đã chốt tại: `KE_HOACH_YOUTUBE_US.md`.
- Kênh 1 (Triển khai sau - RPM cao $11-$18): Cyber Warfare & Tech Heists.
- Kênh 2 (ĐANG TRIỂN KHAI ƯU TIÊN SỐ 1 - High Watch Time): Cozy Liminal Lore & Bedtime Surreal Fiction.
  * Tập 1 Master Production Package đã sẵn sàng tại: `PRODUCTION_EPISODE_1.md`.
  * Toolchain: ElevenLabs (Voice Brian/Daniel 0.85x) + Midjourney v6.1/Flux + Kling AI + CapCut (3 layers audio).
  * Hack 4.000h: Bản thường 25p + Bản 8-Hour Sleep Edition (dark screen sau 25p).
- Khi người dùng hỏi hoặc tiếp tục dự án YouTube/AI video trong bất kỳ phiên nào, BẮT BUỘC tự động load và tuân thủ `KE_HOACH_YOUTUBE_US.md` và `PRODUCTION_EPISODE_1.md` mà không cần người dùng nhắc lại.
