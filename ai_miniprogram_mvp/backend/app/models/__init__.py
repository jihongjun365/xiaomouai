"""Import all ORM models so Base.metadata is fully populated.

供 Alembic 自动生成迁移脚本、或在测试环境用 Base.metadata.create_all 建表时使用。
"""
from app.models.admin import AdminUser
from app.models.audit import ContentAuditLog
from app.models.base import Base
from app.models.conversation import Conversation
from app.models.credit import CreditFreeze, CreditLedger
from app.models.message import Message
from app.models.order import Order
from app.models.skill import Skill, UserSkill
from app.models.user import User
from app.models.work import Work
from app.models.video_task import VideoGenerationTask

__all__ = [
    "Base",
    "AdminUser",
    "User",
    "Skill",
    "UserSkill",
    "Conversation",
    "Message",
    "CreditFreeze",
    "CreditLedger",
    "Order",
    "Work",
    "ContentAuditLog",
    "VideoGenerationTask",
]
