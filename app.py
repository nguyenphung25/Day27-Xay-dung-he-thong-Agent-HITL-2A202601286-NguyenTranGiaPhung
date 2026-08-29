import json
import os
import streamlit as st
from datetime import datetime

from graph import build_graph, GraphState
from models import load_audit_logs, AUDIT_LOG_FILE
from langgraph.checkpoint.memory import MemorySaver

# Cấu hình giao diện Streamlit
st.set_page_config(
    page_title="LangGraph HITL - Phê Duyệt Tự Động",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Khởi tạo trạng thái trong session_state
if "checkpointer" not in st.session_state:
    st.session_state.checkpointer = MemorySaver()

if "graph" not in st.session_state:
    st.session_state.graph = build_graph(checkpointer=st.session_state.checkpointer)

if "thread_id" not in st.session_state:
    st.session_state.thread_id = "session_001"

if "edit_mode" not in st.session_state:
    st.session_state.edit_mode = False


# ==============================================================================
# CSS TINH CHỈNH: GIAO DIỆN XANH - TRẮNG TRỰC QUAN, TƯƠNG PHẢN CAO, DỄ ĐỌC
# ==============================================================================
st.markdown("""
<style>
    /* Ép tông màu nền sáng và chữ đậm rõ ràng */
    .stApp {
        background-color: #F8FAFC !important;
        color: #0F172A !important;
    }
    
    /* Header chính */
    .header-box {
        background-color: #1E40AF;
        color: #FFFFFF;
        padding: 20px 24px;
        border-radius: 12px;
        margin-bottom: 20px;
        border-left: 8px solid #60A5FA;
    }
    .header-box h2 {
        color: #FFFFFF !important;
        margin: 0;
        font-size: 24px;
        font-weight: 700;
    }
    .header-box p {
        color: #E0E7FF !important;
        margin: 6px 0 0 0;
        font-size: 14px;
    }

    /* Thẻ quy tắc gợi ý ở sidebar */
    .scenario-box {
        background-color: #EFF6FF;
        border: 1px solid #BFDBFE;
        border-radius: 8px;
        padding: 12px;
        margin: 10px 0;
        font-size: 13px;
        color: #1E3A8A;
    }

    /* Thẻ Action Card khi cần phê duyệt */
    .review-card {
        background-color: #FFFFFF;
        border: 2px solid #2563EB;
        border-radius: 12px;
        padding: 16px;
        margin-bottom: 16px;
    }
    
    .status-badge-pending {
        background-color: #FEF3C7;
        color: #92400E;
        font-weight: 700;
        padding: 4px 10px;
        border-radius: 6px;
        border: 1px solid #FCD34D;
        font-size: 12px;
    }
    
    .status-badge-success {
        background-color: #DCFCE7;
        color: #166534;
        font-weight: 700;
        padding: 4px 10px;
        border-radius: 6px;
        border: 1px solid #86EFAC;
        font-size: 12px;
    }

    /* Nhãn và chữ trong form luôn có màu tối rõ ràng */
    label, p, span, div {
        color: #0F172A;
    }
</style>
""", unsafe_allow_html=True)


# ==============================================================================
# PHẦN 1: HEADER BANNER (MÀU XANH DƯƠNG - TRẮNG)
# ==============================================================================
st.markdown("""
<div class="header-box">
    <h2>🛡️ Hệ Thống Đánh Giá & Phê Duyệt Khách Hàng (LangGraph HITL)</h2>
    <p>Quy trình kiểm soát rủi ro Churn: Tự động hóa tác vụ an toàn và Can thiệp phê duyệt (Human-in-the-Loop) đối với tác vụ rủi ro cao.</p>
</div>
""", unsafe_allow_html=True)


# ==============================================================================
# PHẦN 2: SIDEBAR (CHỌN KỊCH BẢN & CẤU HÌNH)
# ==============================================================================
with st.sidebar:
    st.markdown("### ⚙️ Cấu Hình Phiên")
    thread_id = st.text_input("Mã phiên (Thread ID):", value=st.session_state.thread_id)
    st.session_state.thread_id = thread_id
    
    reviewer_id = st.text_input("Mã người kiểm duyệt (Reviewer ID):", value="operator_01")
    
    st.markdown("---")
    st.markdown("### 🧪 Chọn Kịch Bản Mẫu")
    scenario = st.radio(
        "Chọn trường hợp muốn thử:",
        [
            "1. Tự động chạy (send_email, Conf 0.92 >= 0.85)",
            "2. Luật cứng bắt buộc duyệt (increase_credit_limit, Conf 0.96)",
            "3. Thang cấp độ tin cậy thấp (send_email, Conf 0.82 < 0.85)",
            "4. Tự nhập thông tin (Custom)"
        ],
        index=0
    )

    if "1. Tự động chạy" in scenario:
        st.markdown("""
        <div class="scenario-box">
            <b>⚡ Tự động thực thi:</b><br>
            Hành động gửi email (rủi ro thấp) + độ tin cậy cao (0.92) &rarr; Hệ thống tự động gửi mà không cần duyệt.
        </div>
        """, unsafe_allow_html=True)
        default_cid = "CUST_AUTO_01"
        default_action = "send_email"
        default_conf = 0.92
        default_reasoning = "Khách hàng có nguy cơ rời bỏ ở mức thấp, chỉ cần gửi email ưu đãi thông thường."
        
    elif "2. Luật cứng" in scenario:
        st.markdown("""
        <div class="scenario-box">
            <b>🔒 Luật cứng (Hard Policy):</b><br>
            Tăng hạn mức tín dụng (rủi ro tài chính cao) &rarr; <b>Bắt buộc dừng chờ người duyệt</b> dù Confidence cao (0.96).
        </div>
        """, unsafe_allow_html=True)
        default_cid = "CUST_CREDIT_VIP"
        default_action = "increase_credit_limit"
        default_conf = 0.96
        default_reasoning = "Khách hàng VIP TOI lớn có nguy cơ rời bỏ; đề xuất tăng hạn mức tín dụng 50,000,000 VND để giữ chân."
        
    elif "3. Thang cấp" in scenario:
        st.markdown("""
        <div class="scenario-box">
            <b>⚠️ Thang cấp kiểm tra (Escalation):</b><br>
            Gửi email nhưng độ tin cậy thấp (0.82 &lt; 0.85) &rarr; Chuyển sang cho người duyệt để kiểm tra lại.
        </div>
        """, unsafe_allow_html=True)
        default_cid = "CUST_LOW_CONF_01"
        default_action = "send_email"
        default_conf = 0.82
        default_reasoning = "Dữ liệu tương tác gần đây không đồng nhất; điểm tin cậy thấp (0.82 < 0.85) cần người rà soát."
        
    else:
        st.markdown("""
        <div class="scenario-box">
            <b>✍️ Tùy chỉnh:</b><br>
            Bạn có thể tự nhập dữ liệu và chỉnh sửa slider ở form bên phải.
        </div>
        """, unsafe_allow_html=True)
        default_cid = "CUST_CUSTOM_01"
        default_action = "send_email"
        default_conf = 0.88
        default_reasoning = "Đánh giá khách hàng theo quy trình định kỳ."

    st.markdown("---")
    if st.button("🔄 Làm Mới Toàn Bộ Phiên (Reset)", use_container_width=True):
        st.session_state.checkpointer = MemorySaver()
        st.session_state.graph = build_graph(checkpointer=st.session_state.checkpointer)
        st.session_state.edit_mode = False
        st.success("Đã reset phiên làm việc thành công!")
        st.rerun()


# Cấu hình config cho LangGraph session
config = {"configurable": {"thread_id": st.session_state.thread_id}}


# ==============================================================================
# PHẦN 3: BẢNG ĐIỀU KHIỂN CHÍNH (2 CỘT RÕ RÀNG, DỄ NHÌN)
# ==============================================================================
col_input, col_action = st.columns([1, 1], gap="medium")

# ----------------- CỘT BÊN TRÁI: FORM NHẬP LIỆU & KHỞI CHẠY -----------------
with col_input:
    with st.container(border=True):
        st.markdown("### 📋 1. Nhập Dữ Liệu Khách Hàng")
        st.caption("Điền thông tin và bấm nút để AI Agent tiến hành đánh giá & định tuyến:")
        
        with st.form("input_form"):
            cid_input = st.text_input("Mã khách hàng (Customer ID):", value=default_cid)
            
            action_input = st.selectbox(
                "Hành động đề xuất (Proposed Action):",
                ["send_email", "increase_credit_limit"],
                index=0 if default_action == "send_email" else 1,
                help="send_email là tác vụ an toàn; increase_credit_limit là tác vụ tài chính nhạy cảm."
            )
            
            conf_input = st.slider(
                "Độ tin cậy của Agent (Confidence Score):",
                min_value=0.0,
                max_value=1.0,
                value=float(default_conf),
                step=0.01,
                help="Ngưỡng tự động chạy đối với send_email là >= 0.85."
            )
            
            reason_input = st.text_area(
                "Lý do suy luận của Agent (Reasoning):",
                value=default_reasoning,
                height=100
            )
            
            submit_btn = st.form_submit_button("🚀 Khởi Chạy Workflow", use_container_width=True, type="primary")
            
        if submit_btn:
            st.session_state.edit_mode = False
            initial_state: GraphState = {
                "customer_id": cid_input,
                "proposed_action": action_input,
                "confidence_score": conf_input,
                "reasoning": reason_input,
                "human_decision": None,
                "reviewer_id": reviewer_id,
                "final_result": None
            }
            
            with st.spinner("Đang chạy LangGraph..."):
                st.session_state.graph.invoke(initial_state, config)
                st.rerun()


# ----------------- CỘT BÊN PHẢI: KHU VỰC PHÊ DUYỆT & KẾT QUẢ -----------------
with col_action:
    with st.container(border=True):
        st.markdown("### 🛡️ 2. Trạng Thái Workflow & Phê Duyệt")
        
        # Lấy trạng thái hiện tại từ MemorySaver
        snapshot = st.session_state.graph.get_state(config)
        
        if snapshot.values:
            state_vals = snapshot.values
            next_nodes = snapshot.next
            
            # TRƯỜNG HỢP 1: GRAPH BỊ TẠM DỪNG (INTERRUPT) TRƯỚC EXECUTE_HIGH_RISK_ACTION
            if "execute_high_risk_action" in next_nodes:
                st.markdown("""
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <span style="font-size: 16px; font-weight: 700; color: #1E40AF;">Phiếu Đánh Giá Duyệt (Action Card)</span>
                    <span class="status-badge-pending">⏸️ TẠM DỪNG CHỜ DUYỆT</span>
                </div>
                """, unsafe_allow_html=True)
                
                is_credit = "increase_credit_limit" in state_vals.get('proposed_action', '')
                reason_type = "🔒 Luật cứng (Hard Policy): Thao tác tài chính hạn mức" if is_credit else "⚠️ Thang cấp (Escalation): Độ tin cậy thấp < 0.85"
                
                # Hiển thị thông tin rõ ràng dạng bảng
                st.info(f"**Lý do cần duyệt:** {reason_type}")
                
                st.markdown(f"""
                - **Mã khách hàng:** `{state_vals.get('customer_id')}`
                - **Hành động đề xuất:** **`{state_vals.get('proposed_action')}`**
                - **Độ tin cậy:** **`{state_vals.get('confidence_score'):.2f} / 1.00`**
                - **Lý do Agent:** *"{state_vals.get('reasoning')}"*
                """)
                
                st.progress(float(state_vals.get('confidence_score', 0.0)))
                
                st.markdown("---")
                st.markdown("**Chọn quyết định của bạn:**")
                
                # 3 Nút lựa chọn của con người
                btn1, btn2, btn3 = st.columns(3)
                
                with btn1:
                    if st.button("✅ Duyệt (Approve)", use_container_width=True, type="primary"):
                        st.session_state.graph.update_state(
                            config,
                            {"human_decision": "approve", "reviewer_id": reviewer_id}
                        )
                        st.session_state.graph.invoke(None, config)
                        st.session_state.edit_mode = False
                        st.rerun()
                        
                with btn2:
                    if st.button("❌ Từ chối (Reject)", use_container_width=True):
                        st.session_state.graph.update_state(
                            config,
                            {"human_decision": "reject", "reviewer_id": reviewer_id}
                        )
                        st.session_state.graph.invoke(None, config)
                        st.session_state.edit_mode = False
                        st.rerun()
                        
                with btn3:
                    if st.button("✏️ Sửa đổi (Edit)", use_container_width=True):
                        st.session_state.edit_mode = not st.session_state.edit_mode
                        st.rerun()
                
                # Form chỉnh sửa khi bấm nút Sửa đổi
                if st.session_state.edit_mode:
                    st.markdown("---")
                    st.markdown("**✍️ Nhập hành động đã điều chỉnh:**")
                    with st.form("edit_form_action"):
                        edited_val = st.text_input(
                            "Hành động mới:",
                            value=f"{state_vals.get('proposed_action')}_adjusted_20M"
                        )
                        confirm_edit = st.form_submit_button("Xác nhận & Thực thi", type="primary")
                        if confirm_edit:
                            st.session_state.graph.update_state(
                                config,
                                {
                                    "proposed_action": edited_val,
                                    "human_decision": "edit",
                                    "reviewer_id": reviewer_id
                                }
                            )
                            st.session_state.graph.invoke(None, config)
                            st.session_state.edit_mode = False
                            st.rerun()
                            
            # TRƯỜNG HỢP 2: WORKFLOW ĐÃ HOÀN TẤT
            elif state_vals.get("final_result"):
                st.markdown("""
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                    <span style="font-size: 16px; font-weight: 700; color: #15803D;">Kết Quả Thực Thi</span>
                    <span class="status-badge-success">✅ HOÀN TẤT</span>
                </div>
                """, unsafe_allow_html=True)
                
                st.success(state_vals.get("final_result"))
                
                decision_label = state_vals.get("human_decision") or "Tự động chạy (Auto)"
                st.markdown(f"""
                - **Khách hàng:** `{state_vals.get('customer_id')}`
                - **Hành động:** `{state_vals.get('proposed_action')}`
                - **Quyết định:** **{decision_label.upper()}**
                - **Người thực hiện:** `{state_vals.get('reviewer_id', 'SYSTEM')}`
                """)
        else:
            st.info("👈 Hãy chọn kịch bản ở thanh bên trái và bấm **Khởi Chạy Workflow**.")


# ==============================================================================
# PHẦN 4: NHẬT KÝ KIỂM TOÁN (AUDIT TRAIL)
# ==============================================================================
st.markdown("---")
with st.container(border=True):
    st.markdown("### 📜 3. Nhật Ký Kiểm Toán (Audit Trail - audit_log.json)")
    st.caption("Toàn bộ quyết định của AI Agent và Người duyệt được lưu vết theo cơ chế Append-Only:")
    
    logs = load_audit_logs()
    
    # 4 thẻ thống kê
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Tổng bản ghi", len(logs))
    s2.metric("Phê duyệt (Approve)", sum(1 for item in logs if item.get("decision") == "approve"))
    s3.metric("Từ chối (Reject)", sum(1 for item in logs if item.get("decision") == "reject"))
    s4.metric("Tự động (Auto)", sum(1 for item in logs if item.get("decision") == "auto_executed"))
    
    if logs:
        st.dataframe(
            list(reversed(logs)),
            column_config={
                "timestamp": st.column_config.DatetimeColumn("Thời gian", format="YYYY-MM-DD HH:mm:ss"),
                "agent_id": "Agent",
                "action": "Hành động",
                "confidence": st.column_config.NumberColumn("Độ tin cậy", format="%.2f"),
                "reviewer_id": "Người duyệt",
                "decision": "Quyết định"
            },
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("Chưa có bản ghi nào trong nhật ký kiểm toán.")
        
    if st.button("🗑️ Xóa Lịch Sử Audit Log"):
        if os.path.exists(AUDIT_LOG_FILE):
            with open(AUDIT_LOG_FILE, "w", encoding="utf-8") as f:
                json.dump([], f)
            st.rerun()
