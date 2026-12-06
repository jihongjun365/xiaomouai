"""会话消息表 ORM 模型."""
from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class Message(Base, TimestampMixin):
    """会话中的一条消息（用户输入或AI生成结果）."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user / assistant / system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    skill_id: Mapped[int | None] = mapped_column(BigIntType, nullable=True)
    style_params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    tokens_used: Mapped[int | None] = mapped_column(BigIntType, nullable=True)
