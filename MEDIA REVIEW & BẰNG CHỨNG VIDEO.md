# Đọc video thật & bằng chứng format

Cập nhật: 18/07/2026. Tài liệu này bổ sung cho `NGUYÊN TẮC CHƯNG CẤT FORMAT.md` và là hướng dẫn bắt buộc khi Claude/AI xử lý kết quả từ màn **Đọc video**.

## Điều hệ thống hiện làm được

- Người dùng chủ động chọn một outlier TikTok hoặc YouTube công khai trong vùng 3–20x.
- Ứng dụng tải tạm video bằng `yt-dlp`, giới hạn 80 MB; không quét hàng loạt và không dùng cookie/tài khoản.
- `ffmpeg` lấy frame thật ở 0, 0,5, 1 và 2 giây đầu, rồi ở 25%, 50%, 75% và 95% thời lượng; ứng dụng tạo một contact sheet có mốc thời gian.
- Video gốc nằm trong thư mục tạm và bị xoá khi job kết thúc. Chỉ giữ các frame dẫn xuất, contact sheet, OCR, transcript và prompt trong `data/media_review/`.
- Nếu người dùng bật Whisper, toàn bộ audio được chép lời cục bộ. Lần đầu model `tiny` có thể cần tải về.
- Nếu máy có Tesseract, ứng dụng đọc chữ ở các frame hook đầu; không có Tesseract thì UI ghi rõ OCR chưa chạy, không bịa nội dung.
- Ứng dụng sinh prompt có cấu trúc để Claude/GPT Vision hoặc người review phân tích hook, visual engine, arc, nhịp, payoff, phần cố định/phần biến thiên và kế hoạch original.

## Điều hệ thống chưa được phép tuyên bố

Contact sheet là mẫu hình ảnh đại diện, **không phải mọi frame của video**. Transcript bao quát toàn bộ audio khi được bật, nhưng không chứng minh mọi chi tiết hình ảnh. Không có API vision đã cấu hình thì app chưa tự đưa ra phán đoán ngữ nghĩa đa phương thức; nó chuẩn bị bằng chứng thật để người dùng hoặc AI có vision xem.

Caption/title chỉ là metadata. Không được gọi `hook` thu thập từ caption là “hook hai giây đầu” sau khi đã có frame thật. Khi chứng cứ hình/âm thanh mâu thuẫn caption, ưu tiên chứng cứ media và nêu rõ mâu thuẫn.

Outlier cũng không tự chứng minh một recipe. Một kết luận format chỉ được ghi thành `ai_recipe` hoặc `human` sau khi xem media, tách topic khỏi cấu trúc, và qua tiêu chuẩn nhiều creator/bài/lift trong tài liệu nguyên tắc chính.

## Quy trình làm việc với Claude

1. Trong **Đọc video**, chọn một video; bật Whisper nếu lời thoại quan trọng.
2. Chờ trạng thái **Đã có bằng chứng**, mở contact sheet và kiểm tra frame 0–2 giây trước.
3. Chép prompt, đính kèm contact sheet (và frame riêng khi cần), sau đó gửi cho Claude/GPT có khả năng đọc ảnh.
4. Yêu cầu trả JSON đúng schema. Các trường `needs_human_check` và `evidence_limitations` không được bỏ qua.
5. Chỉ sau đó mới tổng hợp nhiều video vào recipe format; không chuyển thẳng một video thành “công thức viral”.

## Phụ thuộc và vận hành

- `yt-dlp`, Pillow và faster-whisper nằm trong `requirements.txt`.
- Cần `ffmpeg` và `ffprobe` có trên PATH để trích frame/đọc thời lượng. Nếu thiếu, job phải báo lỗi rõ ràng thay vì trả kết quả rỗng.
- Tesseract là tuỳ chọn hệ thống cho OCR.
- Chỉ dùng URL TikTok/YouTube công khai đã có trong database và do người dùng chọn. Không mở rộng thành crawler media hay lưu video gốc lâu dài.

## Các điểm mã chính

- `app/media.py`: tải tạm, rút evidence, Whisper/OCR tuỳ chọn, prompt và kiểm soát asset.
- `app/db.py`: bảng `media_reviews` chỉ chứa evidence dẫn xuất.
- `app/server.py`: API `/api/media/*`.
- `desktop/src/pages/Media.tsx`: UI chọn video, xem contact sheet, transcript và prompt.

Hướng phát triển hợp lý tiếp theo là thêm bước **ingest JSON review** có kiểm soát: lưu recipe của AI cùng liên kết video/media evidence và mức tin cậy, thay vì để AI ghi đè nhãn text-pattern.
