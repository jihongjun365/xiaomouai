"""会员套餐（月卡/季卡/年卡）静态配置。

不建新表：当前 MVP 范围内套餐是固定的运营配置，直接用 Python 常量描述即可；
真实项目如需运营后台可编辑套餐，再迁移为数据库表（并把 orders.product_id 指向该表主键）。

orders 表（见 database/schema.sql）中 `product_id BIGINT UNSIGNED` 要求数字主键，
这里的 plan_id 即直接对应该字段；`code` 只是给日志/前端展示用的可读短码，不入库。
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class MembershipPlan:
    """会员套餐定义."""

    plan_id: int
    """套餐ID，直接写入 orders.product_id。"""
    code: str
    """套餐短码（月卡/季卡/年卡英文标识），仅用于日志与前端展示。"""
    name: str
    """套餐名称（中文展示名）。"""
    amount: int
    """价格，单位：分（微信支付统一下单接口要求的最小货币单位）。"""
    bonus_credits: int
    """购买后赠送的积分数量。"""
    period_days: int
    """会员有效期（天）。当前 MVP 范围未实现会员到期表，仅用于展示，不做到期判定。"""

    @property
    def amount_yuan(self) -> float:
        """价格换算为元，仅用于前端展示，不参与微信支付下单（下单必须用分）。"""
        return round(self.amount / 100, 2)


# 月卡 / 季卡 / 年卡三档，价格与赠送积分为示例值，生产环境按实际运营策略调整。
MEMBERSHIP_PLANS: dict[int, MembershipPlan] = {
    1: MembershipPlan(plan_id=1, code="monthly", name="月卡会员", amount=2900, bonus_credits=300, period_days=30),
    2: MembershipPlan(plan_id=2, code="quarterly", name="季卡会员", amount=7900, bonus_credits=1000, period_days=90),
    3: MembershipPlan(plan_id=3, code="yearly", name="年卡会员", amount=29900, bonus_credits=5000, period_days=365),
}


def get_plan(plan_id: int) -> MembershipPlan | None:
    """按 plan_id 查找套餐，不存在返回 None。"""
    return MEMBERSHIP_PLANS.get(plan_id)


def list_plans() -> list[MembershipPlan]:
    """返回全部套餐列表，按 plan_id 升序。"""
    return [MEMBERSHIP_PLANS[k] for k in sorted(MEMBERSHIP_PLANS)]
