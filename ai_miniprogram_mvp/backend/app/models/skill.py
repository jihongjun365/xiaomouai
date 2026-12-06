"""技能广场：技能定义与用户已开启技能关联表."""
from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class Skill(Base, TimestampMixin):
    """技能广场中的技能定义（含Prompt模板）."""

    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    author: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    output_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cover_image_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_template: Mapped[str] = mapped_column(Text, nullable=False)
    popularity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)


class UserSkill(Base, TimestampMixin):
    """用户与技能的开启关系."""

    __tablename__ = "user_skills"
    __table_args__ = (UniqueConstraint("user_id", "skill_id", name="uq_user_skill"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, ForeignKey("users.id"), nullable=False, index=True)
    skill_id: Mapped[int] = mapped_column(BigIntType, ForeignKey("skills.id"), nullable=False, index=True)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)
