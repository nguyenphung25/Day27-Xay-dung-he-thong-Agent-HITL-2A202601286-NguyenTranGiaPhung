# Trả lời các Câu hỏi Đào sâu (Reflection Questions) - Day 27: LangGraph HITL

---

### Câu 1: Sử dụng `interrupt_before` hay `interrupt_after` để Review & Rewrite Email trước khi Routing?

**Câu trả lời:** Dùng **`interrupt_after=["generate_retention_email"]`** (hoặc `interrupt_before=["route_action"]`).

**Giải thích chi tiết:**
1. **Tại sao dùng `interrupt_after`?**
   - Node `generate_retention_email` cần phải được thực thi trước để sinh ra nội dung email nháp (draft email content) và lưu vào `GraphState`.
   - Nếu dùng `interrupt_before=["generate_retention_email"]`, graph sẽ tạm dừng **trước** khi email được tạo ra, người duyệt (Human Reviewer) sẽ không có bất kỳ nội dung nào trong state để đọc, đánh giá hay viết lại (rewrite).
   - Khi dùng `interrupt_after=["generate_retention_email"]`, graph thực thi xong node sinh email rồi dừng lại. Con người có thể mở giao diện UI, xem nội dung email do Agent tạo, chỉnh sửa (rewrite) nội dung theo ý muốn, cập nhật vào state bằng `graph.update_state()`, sau đó resume graph để node định tuyến (`route_action`) hoặc gửi mail tiếp tục xử lý nội dung email đã được duyệt.

---

### Câu 2: Giải pháp ngăn chặn Alert Fatigue khi có 500 actions `send_email` bị kẹt ở confidence 0.82 (< 0.85) mỗi ngày

**Các giải pháp cụ thể về UI/UX và Architecture:**

#### 1. Về mặt Architecture (Kiến trúc & Chính sách):
- **Phân tầng ngưỡng chấp nhận rủi ro (Risk-based Dynamic Thresholding):**
  - Hành động `send_email` mang bản chất rủi ro thấp (không gây thiệt hại tài chính trực tiếp như cấp tín dụng hay khóa tài khoản).
  - Do đó, có thể điều chỉnh threshold riêng cho `send_email` từ `0.85` xuống `0.80` (hoặc `0.75`), trong khi vẫn giữ nguyên ngưỡng nghiêm ngặt cho các tác vụ nhạy cảm.
- **Cơ chế Batch Review / Sampling (Kiểm tra theo mẫu):**
  - Thay vì chặn 100% (500 email), hệ thống cho phép auto-execute và chỉ sample ngẫu nhiên 5-10% (25-50 email) gửi vào hàng đợi review hậu kiểm (Post-action audit).
- **Auto-execution với Guardrails / Template Whitelist:**
  - Nếu email được sinh dựa trên Template có sẵn đã được thẩm định (Standardized Templates) và chỉ điền biến số (variables), hệ thống cho phép tự động gửi nếu không chứa từ khóa nhạy cảm.

#### 2. Về mặt UI/UX (Trải nghiệm người dùng):
- **Batch Approval (Phê duyệt hàng loạt):**
  - Thêm tính năng "Select All" và nút "Approve Selected" trên Streamlit UI cho phép người vận hành duyệt 20-50 email tương tự cùng lúc thay vì bấm từng cái 500 lần.
- **Smart Grouping & Cluster Highlighting:**
  - Gom nhóm 500 email theo phân khúc khách hàng hoặc lý do suy luận tương đồng.
  - Highlight nhanh những điểm khác biệt (diff view) để reviewer chỉ cần lướt mắt 2-3 giây cho mỗi nhóm.
- **Rule-based Auto-Resolution:**
  - Cho phép reviewer tạo rule tạm thời trên UI: *"Tự động duyệt tất cả email ưu đãi cho khách hàng nhóm Bronze/Silver trong hôm nay"*.

---

### Câu 3: Mối nguy khi phụ thuộc vào điểm Confidence do LLM tự đánh giá & Phương pháp Calibration trước Routing

#### 1. Tại sao chỉ dựa vào Confidence của LLM là rất nguy hiểm?
- **Ảo giác và Tự tin thái quá (Overconfidence & Hallucination):** LLM là mô hình xác suất sinh từ tiếp theo (token predictor), không có nhận thức chân lý khách quan. LLM thường sinh ra các câu trả lời sai lệch nhưng gán điểm tự tin rất cao (`0.95 - 0.99`) do phong cách ngôn ngữ được huấn luyện.
- **Thiếu kết nối với dữ liệu thực tế (Groundedness Issue):** LLM có thể đọc sai số liệu thu nhập, tính toán sai tỷ lệ nợ (DTI) nhưng vẫn tự tin đề xuất tăng hạn mức thẻ tín dụng, dẫn đến rủi ro nợ xấu nghiêm trọng cho ngân hàng.
- **Dễ bị tấn công Prompt Injection / Jailbreak:** Khách hàng hoặc dữ liệu đầu vào có thể đánh lừa LLM tự gán điểm tự tin tuyệt đối.

#### 2. Làm thế nào để Calibrate (Hiệu chỉnh) điểm số này trước bước Routing?
1. **Calibrate bằng Deterministic Financial Rules (Luật cứng nghiệp vụ):**
   - Trước khi routing, chạy một node kiểm tra logic nghiệp vụ: Lấy thu nhập sao kê thực tế từ DB, tính `debt_to_income_ratio`.
   - Nếu `actual_income < required_threshold`, ép điểm confidence về `0.0` hoặc cưỡng chế chuyển sang nhánh `execute_high_risk_action`.
2. **Sử dụng Scoring Model chuyên dụng (Deterministic / ML Calibrator):**
   - Sử dụng mô hình Machine Learning truyền thống (như XGBoost / Logistic Regression / Isotonic Regression / Platt Scaling) được huấn luyện trên dữ liệu lịch sử churn và credit scoring để đưa ra xác suất thực tế chuẩn xác thay vì để LLM tự chấm.
3. **Multi-agent Cross-Check (Phản biện độc lập):**
   - Dùng một Critic/Evaluator Agent độc lập với prompt chuyên kiểm tra tính logic và xác thực dữ liệu nguồn (Fact-checking & Groundedness check) giữa input data và reasoning của reasoning agent.
4. **Logprobs & Consistency Sampling (Self-Consistency):**
   - Trích xuất token log probabilities từ API hoặc chạy nhiều lần sampling (Self-Consistency) với nhiệt độ > 0: nếu kết quả đề xuất không đồng nhất giữa các lần chạy, hạ điểm confidence xuống mức thấp.
