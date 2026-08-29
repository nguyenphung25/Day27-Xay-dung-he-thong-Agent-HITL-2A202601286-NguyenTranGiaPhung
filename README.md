# Hướng dẫn Xây dựng LangGraph Human-in-the-Loop Workflow

**Họ và tên:** Nguyễn Trần Gia Phụng  
**MSSV:** 2A202601286

## 1. Mục tiêu & Đầu ra

Bạn hoàn thành khi xây dựng được một LangGraph workflow đánh giá rủi ro khách hàng rời bỏ (`churn risk`) và xử lý hành động bằng cơ chế Human-in-the-Loop.

### Toàn bộ luồng workflow cần thực hiện:

```text
Customer Data
    |
    v
Agent Reasoning
    |
    | proposed_action
    | confidence_score
    | reasoning
    v
Confidence Routing + Hard Rules
    |
    +-----------------------+
    |                       |
    | Low-risk              | High-risk / cần review
    v                       v
Auto Execute          Interrupt Graph
                            |
                            v
                     Streamlit Review
                       /    |    \
                 Approve  Reject  Edit
                      \     |     /
                       +----+----+
                            |
                            v
                       Resume Graph
                            |
                            v
                        Audit Log
```

### Đầu ra cần có:

- **Một `GraphState` lưu:**
  - `customer_id`
  - `proposed_action`
  - `confidence_score`
  - `reasoning`
  - `human_decision`

- **Một Pydantic `AuditEntry` có:**
  - `timestamp`
  - `agent_id`
  - `action`
  - `confidence`
  - `reviewer_id`
  - `decision`

- **Một node:**
  ```python
  evaluate_customer(state)
  ```
  Đánh giá khách hàng và trả về:
  - `proposed_action`
  - `confidence_score`
  - `reasoning`

- **Một conditional edge function:**
  ```python
  route_action(state)
  ```
  Thực hiện:
  - Policy Override.
  - Auto-Execute.
  - Escalate/Suggest.

- **LangGraph được compile với:**
  - `MemorySaver()`
  - `interrupt_before=["execute_high_risk_action"]`

- **Một Streamlit approval interface cho phép:**
  - Approve.
  - Reject.
  - Edit.

- **Một audit trail ghi lại quyết định của agent và human reviewer.**

---

## 2. Chuẩn bị

### Yêu cầu môi trường
- **Python**: `Python 3.10+`

### Cài đặt thư viện
Cài toàn bộ dependency từ file `requirements.txt`:
```bash
pip install -r requirements.txt
```

Các thư viện chính:
- `langgraph`
- `langchain`
- `streamlit`
- `pydantic`

### Chạy project

Chạy bộ kiểm thử để thực thi và xác nhận toàn bộ LangGraph workflow:

```bash
python test_workflow.py
```

Khởi động giao diện phê duyệt Streamlit:

```bash
streamlit run app.py
```

Sau khi Streamlit khởi động, mở địa chỉ được hiển thị trong terminal (mặc định là `http://localhost:8501`).

### Cấu trúc project gợi ý

```text
day27-hitl/
├── app.py
├── graph.py
├── models.py
├── audit_log.json
└── requirements.txt
```

#### Chi tiết các file:

- **`graph.py`** chứa:
  - `GraphState`
  - Agent nodes
  - Routing logic
  - Graph compilation

- **`models.py`** chứa:
  - `AuditEntry` (Pydantic model)

- **`app.py`** chứa:
  - Streamlit UI
  - Human approval logic
  - Resume graph logic

- **`audit_log.json`** chứa:
  - Audit trail (lưu lại log quyết định)


---

## 3. Hướng dẫn thực hành

---

### 3.1. Định nghĩa State và Audit Schema

Graph cần một persistent state để giữ proposed action của agent trong khi chờ human approval.

Tạo một `GraphState` sử dụng `TypedDict`.

**State bao gồm các key:**
- `customer_id`
- `proposed_action`
- `confidence_score`
- `reasoning`
- `human_decision`

**Ví dụ:**
```python
from typing import TypedDict

class GraphState(TypedDict):
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: str | None
```

`GraphState` cần tồn tại xuyên suốt workflow.

**Ví dụ luồng State:**
```text
Agent đề xuất action
        |
        v
    GraphState
        |
        | graph tạm dừng
        v
   Human Review
        |
        | cập nhật decision
        v
    GraphState
```

---

Tiếp theo, định nghĩa một Pydantic `BaseModel` có tên `AuditEntry`:

**Bao gồm các trường:**
- `timestamp`
- `agent_id`
- `action`
- `confidence`
- `reviewer_id`
- `decision`

**Ví dụ:**
```python
from pydantic import BaseModel

class AuditEntry(BaseModel):
    timestamp: str
    agent_id: str
    action: str
    confidence: float
    reviewer_id: str
    decision: str
```

**Mục tiêu của audit schema là lưu lại đầy đủ:**
- Agent nào đưa ra quyết định?
- Hành động được đề xuất là gì?
- Confidence bao nhiêu?
- Ai review?
- Human quyết định gì?
- Thời điểm nào?

---

### 3.2. Implement Agent Reasoning Node

Giả lập một agent đánh giá:
- `Total Operating Income (TOI)`
- `churn probability` của khách hàng.

Tạo một node function: `evaluate_customer(state)`

**Ví dụ:**
```python
def evaluate_customer(state: GraphState):
    ...
```

**Có thể:**
- Hardcode một mock LLM output.
- Hoặc sử dụng một prompt cơ bản để generate mock output.

Agent cần đề xuất một action:
- `send_email` cho trường hợp: `low-risk`
- hoặc `increase_credit_limit` cho trường hợp: `high-risk`

Node phải output một `confidence_score` trong khoảng: `0.0 -> 1.0`

**Ví dụ output:**
```json
{
  "proposed_action": "send_email",
  "confidence_score": 0.92,
  "reasoning": "Customer has moderate churn probability and no high-risk financial action is required."
}
```

**Hoặc:**
```json
{
  "proposed_action": "increase_credit_limit",
  "confidence_score": 0.96,
  "reasoning": "Customer has high churn probability and increasing the credit limit may improve retention."
}
```

> [!NOTE]
> **Lưu ý:** `confidence_score` cao **KHÔNG** có nghĩa là agent được phép bypass policy.
> Hard policy rule ở bước tiếp theo có quyền override confidence.

---

### 3.3. Implement Confidence Routing và Hard Rules

Tạo một conditional edge function: `route_action(state)` để xác định bước tiếp theo dựa trên output của agent.

**Ví dụ:**
```python
def route_action(state: GraphState):
    ...
```

Routing phải thực hiện ba rule:

#### Rule 1 - Policy Override
Nếu action là `increase_credit_limit` thì route thẳng đến `execute_high_risk_action` bất kể `confidence_score` là bao nhiêu.

- **Ví dụ:** `action = increase_credit_limit`, `confidence = 0.99` vẫn phải `Human Review`, không được auto-execute.

**Luồng:**
```text
increase_credit_limit
         |
         | hard policy rule
         v
execute_high_risk_action
         |
         | interrupt_before
         v
   Human Review
```

#### Rule 2 - Auto-Execute
Nếu `confidence_score >= 0.85` và action là `low-risk` thì route đến `execute_low_risk_action`.

- **Ví dụ:** `action = send_email`, `confidence_score = 0.91` $\rightarrow$ **Auto Execute**.

#### Rule 3 - Escalate/Suggest
Nếu `confidence_score < 0.85` thì route đến `execute_high_risk_action` để ép buộc human review.

- **Ví dụ:** `action = send_email`, `confidence_score = 0.82` $\rightarrow$ Mặc dù action là low-risk nhưng confidence thấp hơn threshold nên: **Human Review**.

#### Tóm tắt routing:
```text
                  proposed_action
                         |
                         v
       +-----------------------------------+
       |     increase_credit_limit ?       |
       +-----------------------------------+
             | YES                   | NO
             v                       v
         High Risk            confidence >= 0.85 ?
                                     |
                               +-----+-----+
                               |           |
                              YES         NO
                               |           |
                               v           v
                            Low Risk   High Risk
```

---

### 3.4. Compile Graph với Interrupts

Đây là phần lõi của HITL architecture. Bạn phải pause graph trước khi bất kỳ destructive action hoặc high-risk action nào diễn ra.

Khởi tạo `MemorySaver()` checkpointer.

**Import:**
```python
from langgraph.checkpoint.memory import MemorySaver
```

**Khởi tạo:**
```python
memory = MemorySaver()
```

> [!IMPORTANT]
> **Điều này là bắt buộc:** Nếu không có persistent checkpoint, graph có thể mất customer data trong khi chờ con người review.

Build state graph và kết nối các node. Các node có thể gồm:
- `evaluate_customer`
- `execute_low_risk_action`
- `execute_high_risk_action`

Sau đó compile graph:
```python
from langgraph.checkpoint.memory import MemorySaver

memory = MemorySaver()

graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["execute_high_risk_action"]
)
```

**Điểm quan trọng:**
`interrupt_before=["execute_high_risk_action"]` có nghĩa là:
- Graph **KHÔNG** chạy `execute_high_risk_action` ngay.
- Graph dừng **TRƯỚC** node đó.

**Luồng:**
```text
evaluate_customer
        |
        v
   route_action
        |
        v
execute_high_risk_action
        X
        |
        | INTERRUPT BEFORE
        v
   Human Review
```

State phải vẫn tồn tại trong lúc graph đang tạm dừng.

---

### 3.5. Xây dựng Streamlit Approval Interface

Tạo một front-end dashboard nơi human operator review các pending actions.

Tạo file: `app.py`

Setup một Streamlit app.
- **Ví dụ chạy:**
  ```bash
  streamlit run app.py
  ```

Khởi tạo compiled graph trong `st.session_state` để graph không bị tạo lại không cần thiết mỗi lần Streamlit rerun.

Sử dụng:
```python
graph.get_state(config)
```
để lấy pending state hiện tại.

**Trích xuất:**
- `proposed_action`
- `confidence_score`
- `reasoning`

Render một Action Card trong Streamlit.

**Ví dụ thông tin:**
```text
Customer ID: CUST001

Proposed Action:
increase_credit_limit

Confidence:
0.91

Reasoning:
Customer has high churn probability...
```

Thêm ba button:
- `Approve`
- `Reject`
- `Edit`

#### 1. Approve
Human operator đồng ý với action.
```python
human_decision = "approve"
```

#### 2. Reject
Human operator từ chối action.
```python
human_decision = "reject"
```

#### 3. Edit
Human operator chỉnh sửa proposed action trước khi tiếp tục.

**Ví dụ:**
```text
Agent:
increase_credit_limit = 50,000,000

Human Edit:
increase_credit_limit = 20,000,000
```

Khi một button được click, trigger:
```python
graph.update_state(
    config,
    {"human_decision": decision}
)
```

Sau đó invoke graph lại:
```python
graph.invoke(None, config)
```
để resume execution.

**Luồng:**
```text
Graph interrupted
        |
        v
   Streamlit UI
        |
        +-------- Approve
        |
        +-------- Reject
        |
        +-------- Edit
        |
        v
graph.update_state(...)
        |
        v
graph.invoke(None, config)
        |
        v
   Resume Graph
```

---

### 3.6. Ghi Audit Log

Chỉnh sửa node `execute_high_risk_action` để kiểm tra: `state["human_decision"]`

- **Nếu decision là `Approve`:** $\rightarrow$ `execute action` (Ví dụ: `increase_credit_limit` được phép thực hiện).
- **Nếu decision là `Reject`:** $\rightarrow$ `abort action` (Không thực hiện proposed action).
- **Nếu decision là `Edit`:** $\rightarrow$ Thực hiện action sau khi đã được human operator chỉnh sửa.

Trong tất cả các trường hợp, khởi tạo một `AuditEntry` và append vào một file JSON cục bộ.

**Ví dụ:**
```json
{
  "timestamp": "2026-08-29T09:00:00",
  "agent_id": "churn-risk-agent",
  "action": "increase_credit_limit",
  "confidence": 0.94,
  "reviewer_id": "operator_01",
  "decision": "approve"
}
```

File `audit_log.json` có thể có dạng:
```json
[
  {
    "timestamp": "2026-08-29T09:00:00",
    "agent_id": "churn-risk-agent",
    "action": "increase_credit_limit",
    "confidence": 0.94,
    "reviewer_id": "operator_01",
    "decision": "approve"
  }
]
```

> [!TIP]
> **Mục tiêu:** Mọi quyết định quan trọng phải truy vết được.  
> Trong production, có thể ghi log vào `PostgreSQL append-only database` để tăng độ tin cậy và khả năng kiểm toán.

---

## 4. Câu hỏi suy ngẫm

### 4.1. Câu 1
Ở **Bước 4**, chúng ta đã dùng:
```python
interrupt_before=["execute_high_risk_action"]
```
Nếu mục tiêu của bạn là để con người rewrite một customer retention email vừa được generate trước khi nó di chuyển đến một routing node, bạn sẽ dùng:
```python
interrupt_before
```
hay:
```python
interrupt_after
```
**Tại sao?**

---

### 4.2. Câu 2
Giả sử Streamlit UI của bạn hiện đang ép human phải review:
```text
500 actions send_email mỗi ngày
```
vì confidence của agent bị kẹt ở:
```text
0.82
```
ngay dưới threshold:
```text
0.85
```

Hãy nêu thay đổi cụ thể về UI/UX hoặc architecture nào bạn có thể thực hiện để ngăn chặn:
```text
Alert Fatigue (Hội chứng mệt mỏi vì cảnh báo)?
```

---

### 4.3. Câu 3
Bạn nhận thấy agent thường xuyên tự báo confidence là:
```text
0.95
```
khi đề xuất:
```text
increase_credit_limit
```
nhưng nó lại thường xuyên sai về thu nhập thực tế của khách hàng.

- **Tại sao việc chỉ phụ thuộc vào sự tự đánh giá confidence của LLM lại nguy hiểm?**
- **Và làm thế nào bạn có thể calibrate điểm số này trước bước routing?**

---

## 5. Kiểm tra kết quả & Tiêu chí cần đạt

Nêu cách tự kiểm tra các thành phần trong hệ thống và tránh các lỗi thường gặp.

---

### 5.1. Kiểm tra State

Đảm bảo `GraphState` có đầy đủ các key:
- `customer_id`
- `proposed_action`
- `confidence_score`
- `reasoning`
- `human_decision`

#### Checklist:
- [x] State tồn tại xuyên suốt graph.
- [x] State không bị mất khi graph bị interrupt.
- [x] `human_decision` có thể được cập nhật từ giao diện Streamlit.

---

### 5.2. Kiểm tra Agent Reasoning

Chạy một customer input bất kỳ.

#### Checklist:
- [x] Đảm bảo agent output đủ:
  - `proposed_action`
  - `confidence_score`
  - `reasoning`
- [x] Đảm bảo: `0.0 <= confidence_score <= 1.0`

---

### 5.3. Kiểm tra Routing & Rules

#### A. Kiểm tra Hard Rule (Policy Override)
**Test case:**
- `proposed_action = "increase_credit_limit"`
- `confidence_score = 0.99`

**Kết quả:**
- **Bắt buộc:** `Human Review`
- **Tuyệt đối không được:** `Auto Execute`

#### B. Kiểm tra Auto-Execute
**Test case:**
- `proposed_action = "send_email"`
- `confidence_score = 0.90` (>= 0.85)

**Kết quả:**
- Route đến: `execute_low_risk_action` (Tự động thực thi)

#### C. Kiểm tra Escalation
**Test case:**
- `proposed_action = "send_email"`
- `confidence_score = 0.82` (< 0.85)

**Kết quả:**
- Route đến: `Human Review` (Bắt buộc con người duyệt)

---

### 5.4. Kiểm tra Interrupt

Đảm bảo graph được compile với:
```python
graph = builder.compile(
    checkpointer=memory,
    interrupt_before=["execute_high_risk_action"]
)
```

#### Checklist khi route tới high-risk action:
- [x] `execute_high_risk_action` chưa được chạy ngay.
- [x] Graph dừng ở trạng thái chờ (pending state).
- [x] State vẫn bảo toàn toàn bộ dữ liệu customer.

---

### 5.5. Kiểm tra Giao diện Streamlit

Streamlit UI phải hiển thị đầy đủ:
- [x] `proposed_action`
- [x] `confidence_score`
- [x] `reasoning`
- [x] Nút `Approve`
- [x] Nút `Reject`
- [x] Nút `Edit`

#### Test Luồng Approve:
```text
Approve
   |
   v
update_state
   |
   v
resume graph
   |
   v
execute action
```

#### Test Luồng Reject:
```text
Reject
   |
   v
update_state
   |
   v
resume graph
   |
   v
abort action
```

---

### 5.6. Kiểm tra Audit Log

Sau mỗi quyết định của con người (human decision), file `audit_log.json` phải được ghi thêm một entry mới.

#### Cấu trúc mỗi Entry phải chứa:
- `timestamp`
- `agent_id`
- `action`
- `confidence`
- `reviewer_id`
- `decision`

#### Checklist:
- [x] Quyết định `Approve` được ghi log đầy đủ.
- [x] Quyết định `Reject` được ghi log đầy đủ.
- [x] Quyết định `Edit` được ghi log đầy đủ.
- [x] Cơ chế ghi log dạng append, **không ghi đè (overwrite)** lịch sử audit cũ.
