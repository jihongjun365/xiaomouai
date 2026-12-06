"""AI对话创作台：会话表 ORM 模型."""
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class Conversation(Base, TimestampMixin):
    """AI对话创作台中的一个会话."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    skill_id: Mapped[int | None] = mapped_column(BigIntType, nullable=True)
    status: Mapped[int] = mapped_column(default=1, nullable=False)  # 1=进行中 0=已结束
