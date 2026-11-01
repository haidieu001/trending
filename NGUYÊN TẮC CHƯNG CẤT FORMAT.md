# Nguyên tắc chưng cất Format — chuẩn làm việc chung

> Tài liệu này là nguồn tham chiếu cho người vận hành, Claude và mọi tác nhân sửa
> Trend Radar. Đọc tài liệu này trước khi thay đổi scoring, taxonomy hoặc luồng sinh
> ý tưởng. Cập nhật lần cuối: 18/07/2026.

## 1. Kết luận điều hành

Trend Radar **không dự đoán viral một cách tất định**. Vai trò đúng của nó là phát
hiện các giả thuyết cấu trúc nội dung có bằng chứng tốt hơn mức ngẫu nhiên, để ưu
tiên các thử nghiệm sản xuất tiếp theo.

Khung nghiên cứu ban đầu vẫn đúng ở lõi:

- chuẩn hóa hiệu quả theo trung vị của từng kênh;
- không trộn loại video khác nhau vào một baseline;
- coi outlier cực lớn là tín hiệu cần điều tra, không phải lệnh sao chép;
- yêu cầu nhiều kênh độc lập;
- tách **format** khỏi **topic**.

Tuy nhiên, từ khóa trong caption không phải format video. Trước khi có phân tích
hình/âm thanh, nhãn tự động chỉ được gọi là **mẫu text/hook** (text pattern). Chúng
được dùng để chọn video cần xem sâu, không được trình bày như một “công thức viral”
đã được chứng minh.

## 2. Định nghĩa phải giữ nhất quán

| Khái niệm | Định nghĩa | Ví dụ |
|---|---|---|
| Topic | Nội dung đang nói về gì; thay được mà không phá cấu trúc. | Khủng long, chăm tóc, mâu thuẫn gia đình |
| Text pattern | Cách câu chữ/title/hook được viết. Có thể phát hiện bằng rule. | “POV:…”, “7 điều…”, “Cách…” |
| Format recipe | Khung trải nghiệm tái dùng được: hook → diễn biến → hình/nhịp dựng → payoff. | “POV đi lạc vào thế giới X, camera góc nhìn thứ nhất, hé lộ dị thường, payoff/loop ở cuối.” |
| Trend trigger | Tác nhân nhất thời có thể nhanh hết hạn. | Sound, meme, hashtag, sự kiện, người nổi tiếng share |
| Evidence | Chất lượng bằng chứng rằng recipe có hiệu quả vượt baseline, không chỉ có một video thắng. | hit rate, lift, số creator độc lập, momentum |
| Production constraint | Điều kiện để tái sản xuất an toàn/hợp lý. | Khả thi AI, nhân vật nhất quán, originality, bản quyền |

Một format recipe tốt phải trả lời được: *mở gì để người xem dừng lại; lời hứa nào
được tạo ra; nhịp nào giữ họ; payoff là gì; phần nào thay topic vẫn hoạt động?*

TikTok từng mô tả một format bằng chuỗi đầy đủ: câu mở, lúc nhạc vào, chuyển nhân
vật và hiệu ứng hài — sau đó mới chỉ ra nó dùng được cho nhiều topic. Đây là chuẩn
tham chiếu phù hợp hơn việc chỉ đọc title.
Nguồn: <https://newsroom.tiktok.com/trending-on-tiktok-creators-tell-their-dramaticmoments?lang=en>

## 3. Những phát hiện từ dữ liệu trước khi nâng cấp (18/07/2026)

Dataset lúc rà soát gồm 326 kênh, 22.366 video TikTok, 5.877 outlier ≥3x và 57.243
snapshot. Các con số này là ảnh chụp tại thời điểm rà soát; không được xem là luật
thị trường chung.

1. Chỉ 1.331/5.877 outlier (22,7%) có `format_key`; phần lớn nội dung có thể là
   trực quan/AI nên không thể rút khung từ title.
2. 13.894/22.366 video có hook khác title. Logic cũ dùng `title or hook`, khiến
   hook gần như không được xét nếu title tồn tại.
3. Nhãn cũ là 18 nhóm regex rộng. Các lỗi minh họa: “Nếu một ngày…” bị hiểu là
   day-in-the-life; quy tắc chứa “21 viên, 9 ngày” bị coi là challenge; “what do
   you think?” bị hiểu là “what is”. Đây là lỗi taxonomy, không phải lỗi video.
4. 1.745/5.877 outlier là `extreme` (≥20x). Dùng trung bình raw score khiến vài
   cú nổ bất thường chi phối một nhãn.
5. 18.015 video có ít nhất hai snapshot (trung bình 2,56/video), nhưng trạng thái
   format cũ chỉ dựa ngày đăng và số bài mới. “Đang nóng” khi đó không có nghĩa là
   đang tăng tốc view.
6. Điều kiện “≥2 kênh” cũ không được áp dụng lại sau khi người dùng lọc theo thị
   trường, nên một pattern ở riêng VN/US vẫn có thể hiện như tín hiệu lặp.

Kết luận: cách cũ phù hợp để **gợi ý video cần nghiên cứu**, chưa đủ để quyết định
sản xuất hàng loạt.

## 4. Engine bằng chứng đang áp dụng

### 4.1. Nhãn đầu vào

`app/pipeline.py` dùng `classify_text_pattern(title, hook)`:

- xét title và hook **độc lập**, không để title lấn hook;
- ưu tiên dấu hiệu cấu trúc cụ thể (POV, series, before/after, versus...) trước;
- siết các regex tạo false positive (day-in-life phải nằm đầu câu; challenge không
  còn khớp mọi số ngày; `what is` không còn khớp `what do you think`);
- lưu `format_source='text_pattern'` và `format_confidence` 0–1.

Nhãn `text_pattern` có thể bị xóa/thay thế bởi `ai_recipe` hoặc `human` trong tương
lai. Tuyệt đối không ghi đè hai nguồn đã xác nhận khi chạy backfill.

### 4.2. Tất cả bài là mẫu số

Một pattern được đánh giá bằng **mọi video có nhãn**, gồm bài không đạt. Các chỉ số:

- `posts`: tất cả bài mang pattern;
- `videos`: số bài “safe hit” 3–20x;
- `outliers`: mọi bài ≥3x, chỉ để tham khảo;
- `extreme`: mọi bài ≥20x, hiển thị riêng và **không** tính là bằng chứng tái dùng;
- `hit_rate`: `safe hit / posts`;
- `hit_rate_lower`: cận dưới Wilson 95%, để không tin tỷ lệ đẹp từ mẫu ít;
- `channel_lift`: safe hit quan sát được / safe hit kỳ vọng từ baseline riêng của
  từng kênh (leave-one-out);
- `avg_score`: median outlier score sau khi cap ở 20x, chỉ là “lift bền” phụ trợ,
  không còn là trung bình raw score;
- `momentum_ratio`: median tốc độ view thực từ 2 snapshot mới nhất, so với median
  của các video cùng cohort tuổi trên chính kênh đó; chỉ lấy video đăng trong 14 ngày.

Không diễn giải `channel_lift` là quan hệ nhân quả. Nó chỉ giảm thiên lệch do một
kênh vốn đã có tỷ lệ hit cao; vẫn cần thử nghiệm trên kênh của mình.

### 4.3. Ngưỡng quyết định

- **Candidate / Tín hiệu sớm**: có từ 2 kênh độc lập (ngưỡng tối thiểu hiển thị),
  hoặc chưa đủ 3 kênh/8 bài. Chỉ để xem mẫu video và tạo giả thuyết.
- **Test / Nên thử**: ≥3 kênh và ≥8 bài, nhưng lift/cận hit rate chưa đủ mạnh. Có
  thể làm 2–3 bản thử kiểm soát biến.
- **Proven / Đã chứng minh**: ≥3 kênh, ≥8 bài, `channel_lift ≥1,25` và cận dưới
  hit rate ≥15%. Đây là ưu tiên thử trước, **không** là lời hứa viral.

Sau khi lọc thị trường hoặc chỉ-AI, phải áp dụng lại tối thiểu 2 kênh. Không được
mượn creator ở thị trường khác để hợp thức hóa bằng chứng.

Trạng thái thị trường:

- **Hot**: adoption mới đủ lớn, cộng với đà snapshot ≥1,2x baseline;
- **Emerging**: adoption mới tăng nhưng chưa đủ snapshot/momentum để gọi nóng;
- **Universal**: phủ nhiều ngách;
- **Cooling**: hơn 21 ngày không có adoption mới;
- **Steady**: còn lại.

“Universal” và “Proven” là hai trục khác nhau: cái đầu là độ phủ, cái sau là sức
mạnh bằng chứng.

## 5. Quy trình làm việc được khuyến nghị

1. **Collector**: lấy video, snapshot theo lịch, title, hook và cover.
2. **Outlier scoring**: so sánh với median cùng định dạng của chính kênh.
3. **Text pattern**: gắn nhãn sơ bộ, không tự tuyên bố format.
4. **Evidence ranking**: tính hit rate, Wilson lower bound, channel lift, creator
   độc lập và snapshot momentum; loại ảnh hưởng `extreme` khỏi tín hiệu tái dùng.
5. **AI/human review**: xem video đại diện và ghi format recipe gồm hook mechanism,
   story arc, visual engine, pacing/editing, payoff, topic variables và constraints.
6. **Test production**: chỉ thay 1–2 biến mỗi lượt (hook, visual engine, payoff),
   không sinh 30 bản clone cùng một khung.
7. **Feedback loop**: nhập hiệu quả video của chính mình và học theo kết quả đó.

Khi tích hợp YouTube, retention là tín hiệu quyết định recipe tốt hơn view tổng.
YouTube khuyến nghị đọc intro, top moment, spike và dip để tìm phần người xem ở lại
hoặc bỏ đi: <https://support.google.com/youtube/answer/9314415?hl=en>

## 6. Nguyên tắc sản xuất AI và an toàn kiếm tiền

Không tối ưu “khả năng nhân bản” một cách cô lập. Mỗi format recipe phải có trường
`originality plan`: insight/quan điểm riêng, biến số topic thực, payoff khác, cách
phân biệt nhân vật/series và giới hạn lặp hình ảnh/cốt truyện.

YouTube yêu cầu nội dung kiếm tiền phải nguyên bản, xác thực và không generic,
repetitive hoặc mass-produced; công cụ AI vẫn chấp nhận được khi sản phẩm cuối có
giá trị sáng tạo/giáo dục/giải trí riêng. Nguồn chính thức:
<https://support.google.com/youtube/answer/1311392?hl=en>

Vì vậy “AI feasibility” không phải điểm thưởng đơn lẻ. Một format dễ làm AI nhưng
nhìn như template sản xuất hàng loạt phải bị giảm ưu tiên hoặc yêu cầu originality
plan mạnh hơn.

## 7. Các hạng mục còn thiếu — không được ngộ nhận là đã xong

P0 đã làm trong mã: title+hook cùng được xét, backfill an toàn, mẫu số gồm bài thất
bại, lọc extreme, áp dụng min-channel sau filter, snapshot momentum, và UI bằng
chứng.

Các hạng mục tiếp theo:

1. **Multimodal review**: ASR/transcript, OCR 2 giây đầu, cover và phân đoạn visual
   để chuyển từ text pattern sang format recipe thật.
2. **Format assignments**: liên kết recipe AI/human với video nguồn thay vì chỉ lưu
   recipe rời trong bảng `formats`.
3. **Dedupe**: nhận diện repost/caption gần giống và giới hạn đóng góp mỗi creator.
4. **Feedback first-party**: kéo retention/watch time/conversion của video do mình
   đăng; public view không đủ để suy ra causal effect.
5. **Experiment ledger**: lưu biến nào được thay trong từng video thử và kết quả,
   để biết chính xác hook hay payoff tạo lift.

## 8. Quy tắc cho Claude/tác nhân tương lai

- Không gọi một regex title là “format viral đã chứng minh”.
- Không đề xuất sao chép `extreme` mà không kiểm tra trigger ngoại lai.
- Không đánh giá format chỉ bằng các video thắng; luôn yêu cầu mẫu số và creator độc lập.
- Không đổi ngưỡng/taxonomy chỉ để bảng nhìn đẹp; phải có test hoặc lý do dữ liệu.
- Khi thêm feature, ưu tiên đo lường và feedback loop hơn số lượng ý tưởng sinh ra.
- Khi chỉnh chính sách AI/YouTube/TikTok, kiểm tra nguồn chính thức và ghi ngày kiểm chứng.

