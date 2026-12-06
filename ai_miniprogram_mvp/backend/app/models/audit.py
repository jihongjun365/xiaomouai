"""内容安全审核日志表 ORM 模型."""
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class ContentAuditLog(Base, TimestampMixin):
    """内容安全审核日志."""

    __tablename__ = "content_audit_log"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)  # text / image
    content_ref: Mapped[str] = mapped_column(String(256), nullable=False)  # 消息/作品的引用标识或摘要
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # input / output
    audit_result: Mapped[str] = mapped_column(String(16), nullable=False)  # pass / reject / review
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
