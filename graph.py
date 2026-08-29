import os
from typing import Optional, TypedDict
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from models import AuditEntry, append_audit_log


class GraphState(TypedDict):
    """
    State lưu trữ thông tin xuyên suốt workflow LangGraph.
    """
    customer_id: str
    proposed_action: str
    confidence_score: float
    reasoning: str
    human_decision: Optional[str]
    reviewer_id: Optional[str]
    final_result: Optional[str]


def evaluate_customer(state: GraphState) -> dict:
    """
    Agent Reasoning Node:
    Đánh giá rủi ro khách hàng rời bỏ (churn risk) và đề xuất hành động.
    """
    customer_id = state.get("customer_id", "CUST_DEFAULT")
    
    # Nếu state đã có thông tin đề xuất từ input kiểm thử thì giữ nguyên,
    # ngược lại sinh đề xuất giả lập theo kịch bản khách hàng.
    proposed_action = state.get("proposed_action")
    confidence_score = state.get("confidence_score")
    reasoning = state.get("reasoning")
    
    if not proposed_action or confidence_score is None:
        if "HIGH_RISK" in customer_id.upper() or "CREDIT" in customer_id.upper():
            proposed_action = "increase_credit_limit"
            confidence_score = 0.96
            reasoning = f"Khách hàng {customer_id} có tỷ lệ churn cao và TOI lớn; đề xuất tăng hạn mức tín dụng để giữ chân."
        elif "LOW_CONF" in customer_id.upper():
            proposed_action = "send_email"
            confidence_score = 0.82
            reasoning = f"Khách hàng {customer_id} có dữ liệu tương tác không ổn định; độ tin cậy thấp (0.82) cần con người kiểm tra."
        else:
            proposed_action = "send_email"
            confidence_score = 0.92
            reasoning = f"Khách hàng {customer_id} có mức độ churn vừa phải, chỉ cần gửi email chăm sóc ưu đãi thông thường."
            
    # Đảm bảo 0.0 <= confidence_score <= 1.0
    confidence_score = max(0.0, min(1.0, float(confidence_score)))
    
    return {
        "customer_id": customer_id,
        "proposed_action": proposed_action,
        "confidence_score": confidence_score,
        "reasoning": reasoning,
        "human_decision": state.get("human_decision", None),
        "reviewer_id": state.get("reviewer_id", None),
        "final_result": None
    }


def route_action(state: GraphState) -> str:
    """
    Conditional Edge Function:
    Định tuyến hành động dựa trên Hard Policy Rules và Confidence Thresholds:
    1. Hard Rule (Policy Override): 'increase_credit_limit' -> bắt buộc Human Review.
    2. Auto-Execute: action low-risk ('send_email') và confidence_score >= 0.85 -> Auto execute.
    3. Escalation/Suggest: confidence_score < 0.85 hoặc action rủi ro -> bắt buộc Human Review.
    """
    action = state.get("proposed_action", "")
    confidence = float(state.get("confidence_score", 0.0))
    
    # Rule 1: Policy Override (Hành động rủi ro tài chính cao)
    if "increase_credit_limit" in action or "credit" in action.lower():
        return "execute_high_risk_action"
    
    # Rule 2: Auto-Execute (Hành động rủi ro thấp & tự tin cao >= 0.85)
    if action == "send_email" and confidence >= 0.85:
        return "execute_low_risk_action"
    
    # Rule 3: Escalate / Suggest (Độ tin cậy thấp hơn ngưỡng 0.85 hoặc hành động lạ)
    return "execute_high_risk_action"


def execute_low_risk_action(state: GraphState) -> dict:
    """
    Node tự động thực thi hành động rủi ro thấp.
    """
    action = state.get("proposed_action", "send_email")
    cust_id = state.get("customer_id", "Unknown")
    
    result_msg = f"[TỰ ĐỘNG THỰC THI] Đã gửi hành động '{action}' cho khách hàng {cust_id} thành công (Confidence: {state.get('confidence_score')})."
    
    # Ghi log kiểm toán cho auto-execution
    entry = AuditEntry(
        agent_id="churn-risk-agent",
        action=action,
        confidence=float(state.get("confidence_score", 1.0)),
        reviewer_id="SYSTEM_AUTO",
        decision="auto_executed"
    )
    append_audit_log(entry)
    
    return {
        "final_result": result_msg
    }


def execute_high_risk_action(state: GraphState) -> dict:
    """
    Node thực thi sau khi Human Reviewer đưa ra quyết định (Approve / Reject / Edit).
    Node này được cấu hình interrupt_before nên sẽ tạm dừng trước khi chạy.
    """
    decision = state.get("human_decision", "reject")
    action = state.get("proposed_action", "Unknown")
    reviewer = state.get("reviewer_id", "operator_01")
    confidence = float(state.get("confidence_score", 0.0))
    
    if decision == "approve":
        result_msg = f"[ĐÃ PHÊ DUYỆT] Reviewer {reviewer} đã duyệt và thực thi hành động '{action}'."
    elif decision == "reject":
        result_msg = f"[ĐÃ TỪ CHỐI] Reviewer {reviewer} đã từ chối hành động '{action}'. Quy trình bị hủy bỏ an toàn."
    elif decision == "edit":
        result_msg = f"[ĐÃ CHỈNH SỬA & THỰC THI] Reviewer {reviewer} đã cập nhật hành động thành '{action}' và phê duyệt thực thi."
    else:
        result_msg = f"[CHƯA XÁC ĐỊNH] Quyết định '{decision}' không hợp lệ cho hành động '{action}'."
        
    # Ghi log kiểm toán theo Pydantic AuditEntry
    entry = AuditEntry(
        agent_id="churn-risk-agent",
        action=action,
        confidence=confidence,
        reviewer_id=reviewer,
        decision=decision
    )
    append_audit_log(entry)
    
    return {
        "final_result": result_msg
    }


def build_graph(checkpointer: Optional[MemorySaver] = None):
    """
    Xây dựng và biên dịch LangGraph HITL Workflow với MemorySaver checkpointer
    và interrupt_before=['execute_high_risk_action'].
    """
    if checkpointer is None:
        checkpointer = MemorySaver()
        
    builder = StateGraph(GraphState)
    
    # Đăng ký các Node
    builder.add_node("evaluate_customer", evaluate_customer)
    builder.add_node("execute_low_risk_action", execute_low_risk_action)
    builder.add_node("execute_high_risk_action", execute_high_risk_action)
    
    # Thiết lập Entry Point
    builder.set_entry_point("evaluate_customer")
    
    # Định tuyến có điều kiện từ evaluate_customer
    builder.add_conditional_edges(
        "evaluate_customer",
        route_action,
        {
            "execute_low_risk_action": "execute_low_risk_action",
            "execute_high_risk_action": "execute_high_risk_action"
        }
    )
    
    # Kết thúc sau khi thực thi
    builder.add_edge("execute_low_risk_action", END)
    builder.add_edge("execute_high_risk_action", END)
    
    # Compile với checkpointer và interrupt_before
    graph = builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["execute_high_risk_action"]
    )
    
    return graph
