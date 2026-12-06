"""积分账本服务：预扣（冻结）+ 结算 + 释放，带分布式锁防并发.

核心并发安全设计：
- 使用 Redis 分布式锁（redis.asyncio 的 Lock，底层基于 SETNX + TTL）按 user_id 粒度加锁，
  防止同一用户并发请求在数据库事务提交前读到脏余额（"判断余额 + 扣减余额"的经典竞态问题）。
- 幂等性：以 idempotency_key 的数据库唯一索引兜底，即使锁失效/客户端重试，也不会重复扣减。
- 数据库层使用 SELECT ... FOR UPDATE 行锁，在事务内对用户余额行加锁，双重保障。
"""
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.credit import CreditFreeze, CreditLedger
from app.models.user import User


class InsufficientCreditsError(Exception):
    """积分余额不足."""


class FreezeNotFoundError(Exception):
    """冻结记录不存在."""


class FreezeStateError(Exception):
    """冻结记录当前状态不允许执行该操作."""


class CreditService:
    """积分预扣 / 结算 / 释放核心服务."""

    LOCK_PREFIX = "lock:credit:user:"
    LOCK_TIMEOUT_SECONDS = 10

    def __init__(self, db: AsyncSession, redis: Redis):
        self.db = db
        self.redis = redis

    async def freeze_credits(
        self,
        user_id: int,
        amount: int,
        idempotency_key: str,
        biz_ref: str | None = None,
    ) -> CreditFreeze:
        """预扣积分：锁定用户余额并插入冻结记录.

        若同一 idempotency_key 已经创建过冻结记录，直接返回该记录（幂等），
        不会重复扣减余额。
        """
        if amount <= 0:
            raise ValueError("冻结金额必须大于0")

        existing = await self.db.execute(
            select(CreditFreeze).where(CreditFreeze.idempotency_key == idempotency_key)
        )
        freeze = existing.scalar_one_or_none()
        if freeze is not None:
            return freeze

        lock = self.redis.lock(
            f"{self.LOCK_PREFIX}{user_id}",
            timeout=self.LOCK_TIMEOUT_SECONDS,
            blocking_timeout=5,
        )
        acquired = await lock.acquire()
        if not acquired:
            raise RuntimeError("获取积分锁超时，请稍后重试")

        try:
            # 双重检查：等锁期间可能有另一个请求已用相同 idempotency_key 创建了记录
            existing = await self.db.execute(
                select(CreditFreeze).where(CreditFreeze.idempotency_key == idempotency_key)
            )
            freeze = existing.scalar_one_or_none()
            if freeze is not None:
                return freeze

            user_result = await self.db.execute(
                select(User).where(User.id == user_id).with_for_update()
            )
            user = user_result.scalar_one_or_none()
            if user is None:
                raise ValueError("用户不存在")
            if user.credit_balance < amount:
                raise InsufficientCreditsError("积分余额不足")

            user.credit_balance -= amount
            freeze = CreditFreeze(
                user_id=user_id,
                amount=amount,
                idempotency_key=idempotency_key,
                status="frozen",
                biz_ref=biz_ref,
            )
            self.db.add(freeze)
            await self.db.commit()
            await self.db.refresh(freeze)
            return freeze
        except Exception:
            await self.db.rollback()
            raise
        finally:
            await lock.release()

    async def settle_credits(self, freeze_id: int, remark: str | None = None) -> CreditLedger:
        """结算：将冻结记录标记为已结算，插入正式扣费流水.

        余额已经在冻结阶段扣减，这里只做状态迁移和流水记录，不再变动余额。
        """
        freeze = await self._get_freeze_for_update(freeze_id)
        if freeze.status != "frozen":
            raise FreezeStateError(f"冻结记录状态为 {freeze.status}，无法结算")

        freeze.status = "settled"

        user_result = await self.db.execute(select(User).where(User.id == freeze.user_id))
        user = user_result.scalar_one()

        ledger = CreditLedger(
            user_id=freeze.user_id,
            amount=-freeze.amount,
            type="settle",
            freeze_id=freeze.id,
            remark=remark or "AI生成内容消费结算",
            balance_after=user.credit_balance,
        )
        self.db.add(ledger)
        await self.db.commit()
        await self.db.refresh(ledger)
        return ledger

    async def release_credits(self, freeze_id: int, remark: str | None = None) -> CreditLedger:
        """释放：将冻结记录标记为已释放，返还用户余额，插入退款流水."""
        freeze = await self._get_freeze_for_update(freeze_id)
        if freeze.status != "frozen":
            raise FreezeStateError(f"冻结记录状态为 {freeze.status}，无法释放")

        lock = self.redis.lock(
            f"{self.LOCK_PREFIX}{freeze.user_id}",
            timeout=self.LOCK_TIMEOUT_SECONDS,
            blocking_timeout=5,
        )
        acquired = await lock.acquire()
        if not acquired:
            raise RuntimeError("获取积分锁超时，请稍后重试")
        try:
            user_result = await self.db.execute(
                select(User).where(User.id == freeze.user_id).with_for_update()
            )
            user = user_result.scalar_one()
            user.credit_balance += freeze.amount
            freeze.status = "released"

            ledger = CreditLedger(
                user_id=freeze.user_id,
                amount=freeze.amount,
                type="release",
                freeze_id=freeze.id,
                remark=remark or "积分冻结释放",
                balance_after=user.credit_balance,
            )
            self.db.add(ledger)
            await self.db.commit()
            await self.db.refresh(ledger)
            return ledger
        except Exception:
            await self.db.rollback()
            raise
        finally:
            await lock.release()

    async def _get_freeze_for_update(self, freeze_id: int) -> CreditFreeze:
        result = await self.db.execute(
            select(CreditFreeze).where(CreditFreeze.id == freeze_id).with_for_update()
        )
        freeze = result.scalar_one_or_none()
        if freeze is None:
            raise FreezeNotFoundError("冻结记录不存在")
        return freeze

    async def grant_recharge_credits(
        self,
        user_id: int,
        amount: int,
        remark: str | None = None,
    ) -> CreditLedger:
        """充值到账：直接增加用户余额并插入一条 type="recharge" 的正式流水.

        用于会员购买 / 积分包充值等"一次性直接入账"场景，与 freeze_credits 的"预扣 -> 结算/释放"
        两阶段路径不同——这里没有预扣，一步到位增加余额。

        幂等性边界说明：本方法本身只负责"原子地加余额 + 写流水"（user 行锁 + Redis 分布式锁，
        与 freeze_credits / release_credits 完全一致的并发安全写法），不在这里做业务层去重判断。
        调用方（例如 app/services/payment_service.py 的支付回调处理）需要自己负责幂等保护——
        典型做法是像 CreditFreeze.status 的状态机一样，在调用本方法前，先在行锁下检查关联业务
        实体（例如订单）的状态是否已经处理过，避免微信支付回调重试导致重复调用本方法入账。
        """
        if amount <= 0:
            raise ValueError("充值积分必须大于0")

        lock = self.redis.lock(
            f"{self.LOCK_PREFIX}{user_id}",
            timeout=self.LOCK_TIMEOUT_SECONDS,
            blocking_timeout=5,
        )
        acquired = await lock.acquire()
        if not acquired:
            raise RuntimeError("获取积分锁超时，请稍后重试")
        try:
            user_result = await self.db.execute(
                select(User).where(User.id == user_id).with_for_update()
            )
            user = user_result.scalar_one_or_none()
            if user is None:
                raise ValueError("用户不存在")
            user.credit_balance += amount
            ledger = CreditLedger(
                user_id=user_id,
                amount=amount,
                type="recharge",
                freeze_id=None,
                remark=remark or "充值到账",
                balance_after=user.credit_balance,
            )
            self.db.add(ledger)
            await self.db.commit()
            await self.db.refresh(ledger)
            return ledger
        except Exception:
            await self.db.rollback()
            raise
        finally:
            await lock.release()

    async def scan_and_release_timeout_freezes(self) -> int:
        """扫描超时未结算的冻结记录并自动释放，供后台定时任务调用.

        返回本次释放的记录数量。
        """
        timeout_at = datetime.utcnow() - timedelta(seconds=settings.credit_freeze_timeout_seconds)
        result = await self.db.execute(
            select(CreditFreeze).where(
                CreditFreeze.status == "frozen", CreditFreeze.created_at < timeout_at
            )
        )
        freezes = result.scalars().all()
        count = 0
        for freeze in freezes:
            try:
                await self.release_credits(freeze.id, remark="超时自动释放")
                count += 1
            except FreezeStateError:
                continue
        return count
