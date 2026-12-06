"""用户作品表 ORM 模型."""
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class Work(Base, TimestampMixin):
    """用户保存的AI生成作品（文章/文案/图片等）."""

    __tablename__ = "works"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # text / image / article ...
    title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    conversation_id: Mapped[int | None] = mapped_column(BigIntType, nullable=True)
    is_deleted: Mapped[bool] = mapped_column(default=False, nullable=False)
