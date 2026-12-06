"""订单（会员订阅 / 积分充值）ORM 模型，对齐 database/schema.sql 中的 orders 表字段。"""
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.types import BigIntPK, BigIntType


class Order(Base):
    """订单表.

    status 取值：pending（待支付）/ paid（已支付）/ closed（已关闭，超时未支付自动关闭）/
    refunded（已退款）。

    字段对齐 schema.sql 中的 `orders` 表：id / user_id / product_type / product_id / amount /
    pay_channel / wx_transaction_id / status / created_at / paid_at。

    注意（与 schema.sql 的一处有意差异）：schema.sql 中 `amount` 为 DECIMAL(10,2)（单位：元），
    面向数据库/BI 展示；本模型中 amount 存的是**分**（int），因为微信支付统一下单接口的
    `amount.total` 字段硬性要求用分作为最小货币单位，应用层统一用分计算可以避免浮点/四舍五入
    误差。这与现有 `credit.py` 模型中 amount 用 BigInteger 存积分整数（而不是 schema.sql 里
    DECIMAL）的既有做法是一致的风格选择。
    """

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    product_type: Mapped[str] = mapped_column(String(16), nullable=False)  # 会员 / 积分包
    product_id: Mapped[int] = mapped_column(BigIntType, nullable=False)  # 对应 app/core/plans.py 的 plan_id
    amount: Mapped[int] = mapped_column(BigIntType, nullable=False)  # 分为单位
    pay_channel: Mapped[str] = mapped_column(String(32), default="wechat", nullable=False)
    wx_transaction_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
