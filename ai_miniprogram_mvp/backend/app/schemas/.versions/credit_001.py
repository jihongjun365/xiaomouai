"""积分账本相关 Pydantic 模型."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BalanceOut(BaseModel):
    """积分余额输出模型."""

    user_id: int
    credit_balance: int


class LedgerOut(BaseModel):
    """积分流水输出模型."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    amount: int
    type: str
    freeze_id: int | None
    remark: str | None
    balance_after: int
    created_at: datetime
