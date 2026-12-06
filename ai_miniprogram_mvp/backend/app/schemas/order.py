"""订单与会员套餐相关 Pydantic 模型."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PlanOut(BaseModel):
    """会员套餐输出模型（GET /api/plans）."""

    plan_id: int
    code: str
    name: str
    amount: int
    """价格，单位：分。"""
    amount_yuan: float
    """价格，单位：元，便于前端直接展示。"""
    bonus_credits: int
    period_days: int


class OrderCreateIn(BaseModel):
    """创建订单请求体."""

    plan_id: int


class WxPayParamsOut(BaseModel):
    """小程序端 wx.requestPayment / uni.requestPayment 所需的五个参数."""

    timeStamp: str
    nonceStr: str
    package: str
    signType: str
    paySign: str


class OrderOut(BaseModel):
    """订单输出模型."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    product_type: str
    product_id: int
    amount: int
    pay_channel: str
    wx_transaction_id: str | None
    status: str
    created_at: datetime
    paid_at: datetime | None


class OrderCreateOut(BaseModel):
    """创建订单接口响应：订单信息 + 支付参数.

    preview_mode=True 时，pay_params 为占位值（不能真实拉起微信支付），前端应改用
    POST /api/orders/{id}/mock-pay 走通整条链路，详见 README「支付订单模块」。
    """

    order: OrderOut
    pay_params: WxPayParamsOut
    preview_mode: bool = False
