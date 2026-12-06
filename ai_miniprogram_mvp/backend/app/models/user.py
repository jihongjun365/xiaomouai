"""用户表 ORM 模型."""
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class User(Base, TimestampMixin):
    """微信小程序用户."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    openid: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    unionid: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    # 独立于自增主键 id 的对外展示ID（“个人中心”一键复制的那个数字ID）。
    # 自增主键 id 不应作为对外可复制/可枚举的标识暴露，否则可被遍历推测用户规模，
    # 这正是此前自检报告指出的中危问题，这里补一个独立字段修复。
    # 生成规则见 app/services/id_generator.py 中 generate_digital_id() 的说明。
    digital_id: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    nickname: Mapped[str | None] = mapped_column(String(128), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    credit_balance: Mapped[int] = mapped_column(BigIntType, default=0, nullable=False)
    status: Mapped[int] = mapped_column(default=1, nullable=False)  # 1=正常 0=禁用
