from hitl.config import get_settings
from hitl.approvals.service import ApprovalService
from hitl.infrastructure.database import Database


def create_service() -> ApprovalService:
    return ApprovalService(Database(get_settings().database_url))
