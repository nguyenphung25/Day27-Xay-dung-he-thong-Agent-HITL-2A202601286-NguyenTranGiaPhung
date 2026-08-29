import os
import sys
import json

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from langgraph.checkpoint.memory import MemorySaver
from graph import build_graph, GraphState
from models import load_audit_logs, AUDIT_LOG_FILE, AuditEntry


def setup_clean_audit_log():
    """Khởi tạo file audit log rỗng trước khi chạy test."""
    with open(AUDIT_LOG_FILE, "w", encoding="utf-8") as f:
        json.dump([], f)


def test_1_hard_policy_override():
    """
    Test Case 1: Hard Rule (Policy Override)
    - proposed_action = "increase_credit_limit"
    - confidence_score = 0.99
    -> Kết quả: Bắt buộc Human Review (Interrupt trước execute_high_risk_action),
       Tuyệt đối không được Auto Execute.
    """
    print("\n--- [TEST 1] Hard Policy Override (increase_credit_limit + conf 0.99) ---")
    memory = MemorySaver()
    graph = build_graph(checkpointer=memory)
    config = {"configurable": {"thread_id": "test_t1"}}
    
    state: GraphState = {
        "customer_id": "CUST_TEST_01",
        "proposed_action": "increase_credit_limit",
        "confidence_score": 0.99,
        "reasoning": "High churn probability but high risk financial action",
        "human_decision": None,
        "reviewer_id": None,
        "final_result": None
    }
    
    graph.invoke(state, config)
    snapshot = graph.get_state(config)
    
    # Kiểm tra graph đã dừng trước execute_high_risk_action
    assert "execute_high_risk_action" in snapshot.next, f"Lỗi: Graph không dừng tại execute_high_risk_action. Next: {snapshot.next}"
    assert snapshot.values["proposed_action"] == "increase_credit_limit"
    assert snapshot.values["confidence_score"] == 0.99
    assert snapshot.values.get("final_result") is None, "Lỗi: Action đã tự động chạy mà không chờ review!"
    print(" PASSED: Graph đã dừng chờ Human Review đúng theo Hard Rule.")


def test_2_auto_execute():
    """
    Test Case 2: Auto-Execute
    - proposed_action = "send_email"
    - confidence_score = 0.90 (>= 0.85)
    -> Kết quả: Route đến execute_low_risk_action và hoàn thành tự động.
    """
    print("\n--- [TEST 2] Auto-Execute (send_email + conf 0.90 >= 0.85) ---")
    memory = MemorySaver()
    graph = build_graph(checkpointer=memory)
    config = {"configurable": {"thread_id": "test_t2"}}
    
    state: GraphState = {
        "customer_id": "CUST_TEST_02",
        "proposed_action": "send_email",
        "confidence_score": 0.90,
        "reasoning": "Low risk email notification with high confidence",
        "human_decision": None,
        "reviewer_id": None,
        "final_result": None
    }
    
    graph.invoke(state, config)
    snapshot = graph.get_state(config)
    
    # Graph chạy hết và không còn node nào chờ
    assert len(snapshot.next) == 0, f"Lỗi: Graph bị dừng không mong muốn: {snapshot.next}"
    assert snapshot.values["final_result"] is not None
    assert "TỰ ĐỘNG THỰC THI" in snapshot.values["final_result"]
    print(" PASSED: Graph đã tự động thực thi thành công không cần can thiệp.")


def test_3_escalation():
    """
    Test Case 3: Escalation (Độ tin cậy thấp)
    - proposed_action = "send_email"
    - confidence_score = 0.82 (< 0.85)
    -> Kết quả: Route đến execute_high_risk_action (Bắt buộc Human Review).
    """
    print("\n--- [TEST 3] Escalation (send_email + conf 0.82 < 0.85) ---")
    memory = MemorySaver()
    graph = build_graph(checkpointer=memory)
    config = {"configurable": {"thread_id": "test_t3"}}
    
    state: GraphState = {
        "customer_id": "CUST_TEST_03",
        "proposed_action": "send_email",
        "confidence_score": 0.82,
        "reasoning": "Low confidence score below threshold",
        "human_decision": None,
        "reviewer_id": None,
        "final_result": None
    }
    
    graph.invoke(state, config)
    snapshot = graph.get_state(config)
    
    assert "execute_high_risk_action" in snapshot.next, f"Lỗi: Graph không escalate lên Human Review. Next: {snapshot.next}"
    print(" PASSED: Graph đã escalate thành công lên Human Review do confidence < 0.85.")


def test_4_hitl_cycle_and_audit_log():
    """
    Test Case 4: Kiểm tra toàn bộ vòng lặp HITL (Approve, Reject, Edit) và Audit Trail
    """
    print("\n--- [TEST 4] HITL Full Cycle (Approve, Reject, Edit) & Audit Log ---")
    setup_clean_audit_log()
    memory = MemorySaver()
    graph = build_graph(checkpointer=memory)
    
    # 4.1 Test Approve
    config_app = {"configurable": {"thread_id": "thread_approve"}}
    graph.invoke({
        "customer_id": "CUST_APP_01",
        "proposed_action": "increase_credit_limit",
        "confidence_score": 0.95,
        "reasoning": "VIP customer credit limit test",
        "human_decision": None,
        "reviewer_id": None,
        "final_result": None
    }, config_app)
    
    # Update state sang approve và resume
    graph.update_state(config_app, {"human_decision": "approve", "reviewer_id": "operator_alice"})
    graph.invoke(None, config_app)
    
    snap_app = graph.get_state(config_app)
    assert len(snap_app.next) == 0
    assert "ĐÃ PHÊ DUYỆT" in snap_app.values["final_result"]
    
    # 4.2 Test Reject
    config_rej = {"configurable": {"thread_id": "thread_reject"}}
    graph.invoke({
        "customer_id": "CUST_REJ_01",
        "proposed_action": "increase_credit_limit",
        "confidence_score": 0.88,
        "reasoning": "High risk test for rejection",
        "human_decision": None,
        "reviewer_id": None,
        "final_result": None
    }, config_rej)
    
    graph.update_state(config_rej, {"human_decision": "reject", "reviewer_id": "operator_bob"})
    graph.invoke(None, config_rej)
    
    snap_rej = graph.get_state(config_rej)
    assert len(snap_rej.next) == 0
    assert "ĐÃ TỪ CHỐI" in snap_rej.values["final_result"]
    
    # 4.3 Test Edit
    config_edit = {"configurable": {"thread_id": "thread_edit"}}
    graph.invoke({
        "customer_id": "CUST_EDIT_01",
        "proposed_action": "increase_credit_limit",
        "confidence_score": 0.91,
        "reasoning": "Edit test scenario",
        "human_decision": None,
        "reviewer_id": None,
        "final_result": None
    }, config_edit)
    
    graph.update_state(config_edit, {
        "proposed_action": "increase_credit_limit_20M",
        "human_decision": "edit",
        "reviewer_id": "operator_charlie"
    })
    graph.invoke(None, config_edit)
    
    snap_edit = graph.get_state(config_edit)
    assert len(snap_edit.next) == 0
    assert "increase_credit_limit_20M" in snap_edit.values["final_result"]
    
    # 4.4 Kiểm tra Audit Log
    logs = load_audit_logs()
    assert len(logs) == 3, f"Lỗi: Số lượng audit entries không đúng (kỳ vọng 3, thực tế {len(logs)})"
    
    assert logs[0]["decision"] == "approve"
    assert logs[0]["reviewer_id"] == "operator_alice"
    
    assert logs[1]["decision"] == "reject"
    assert logs[1]["reviewer_id"] == "operator_bob"
    
    assert logs[2]["decision"] == "edit"
    assert logs[2]["reviewer_id"] == "operator_charlie"
    assert logs[2]["action"] == "increase_credit_limit_20M"
    
    # Kiểm tra Pydantic schema cho từng log
    for entry_dict in logs:
        AuditEntry(**entry_dict)
        
    print(" PASSED: Toàn bộ luồng Approve, Reject, Edit và Audit Trail hợp lệ 100%!")


if __name__ == "__main__":
    print("==================================================================")
    print("   BẮT ĐẦU KIỂM THỬ TỰ ĐỘNG LANGGRAPH HUMAN-IN-THE-LOOP (HITL)    ")
    print("==================================================================")
    
    test_1_hard_policy_override()
    test_2_auto_execute()
    test_3_escalation()
    test_4_hitl_cycle_and_audit_log()
    
    print("\n==================================================================")
    print("    TẤT CẢ 4 BỘ TEST ĐÃ HOÀN THÀNH VÀ ĐẠT TIÊU CHUẨN 100%!       ")
    print("==================================================================")
