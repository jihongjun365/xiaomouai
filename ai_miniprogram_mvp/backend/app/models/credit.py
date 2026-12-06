"""积分账本相关 ORM 模型：冻结记录 + 正式流水."""
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class CreditFreeze(Base, TimestampMixin):
    """积分预扣（冻结）记录.

    status 取值: frozen（已冻结，占用中）/ settled（已结算扣费）/ released（已释放返还）
    """

    __tablename__ = "credit_freezes"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    amount: Mapped[int] = mapped_column(BigIntType, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="frozen", nullable=False, index=True)
    biz_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)


class CreditLedger(Base, TimestampMixin):
    """积分正式流水（结算扣费 / 释放退款 / 充值等）."""

    __tablename__ = "credit_ledgers"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    amount: Mapped[int] = mapped_column(BigIntType, nullable=False)  # 正数=增加余额 负数=减少余额
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # settle / release / recharge
    freeze_id: Mapped[int | None] = mapped_column(BigIntType, nullable=True)
    remark: Mapped[str | None] = mapped_column(String(256), nullable=True)
    balance_after: Mapped[int] = mapped_column(BigIntType, nullable=False)
