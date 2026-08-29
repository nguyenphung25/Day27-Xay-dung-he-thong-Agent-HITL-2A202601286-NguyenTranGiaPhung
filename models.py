import json
import os
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class AuditEntry(BaseModel):
    """
    Schema kiểm toán (Audit Entry) lưu vết toàn bộ quyết định của Agent và Human Reviewer.
    """
    timestamp: str = Field(
        default_factory=lambda: datetime.now().isoformat(),
        description="Thời gian ghi nhận quyết định (ISO format)"
    )
    agent_id: str = Field(..., description="Định danh của Agent đề xuất action")
    action: str = Field(..., description="Hành động được đề xuất hoặc thực thi")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Độ tin cậy của Agent (0.0 đến 1.0)")
    reviewer_id: str = Field(..., description="Định danh của Human Reviewer hoặc 'SYSTEM'")
    decision: str = Field(..., description="Quyết định cuối cùng (approve, reject, edit, auto_executed)")


AUDIT_LOG_FILE = os.path.join(os.path.dirname(__file__), "audit_log.json")


def append_audit_log(entry: AuditEntry, file_path: str = AUDIT_LOG_FILE) -> None:
    """
    Thêm một bản ghi kiểm toán mới vào file JSON mà không ghi đè dữ liệu cũ.
    """
    logs = load_audit_logs(file_path)
    logs.append(entry.model_dump())
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)


def load_audit_logs(file_path: str = AUDIT_LOG_FILE) -> List[dict]:
    """
    Đọc toàn bộ lịch sử audit log từ file JSON.
    """
    if not os.path.exists(file_path):
        return []
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            return []
    except (json.JSONDecodeError, IOError):
        return []
