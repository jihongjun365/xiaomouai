"""后台定时任务：扫描超时未结算的积分冻结记录并自动释放."""
import asyncio
import logging

from app.core.config import settings
from app.core.redis_client import redis_client
from app.db.session import AsyncSessionLocal
from app.services.credit_service import CreditService

logger = logging.getLogger(__name__)


async def run_credit_release_loop() -> None:
    """常驻循环任务：每隔 credit_freeze_scan_interval_seconds 秒扫描一次超时冻结记录.

    生产环境建议改用 APScheduler / Celery beat 等更健壮的调度方案，并加上进程级分布式锁
    （可复用 Redis 锁，例如 lock:task:credit_release），避免多实例部署时重复扫描。
    这里用一个简单的 asyncio 常驻循环作为示例，在 app/main.py 的 lifespan 中启动。
    """
    while True:
        try:
            async with AsyncSessionLocal() as db:
                service = CreditService(db, redis_client)
                released = await service.scan_and_release_timeout_freezes()
                if released:
                    logger.info("自动释放了 %d 条超时积分冻结记录", released)
        except Exception:  # noqa: BLE001 - 后台任务需要吞掉异常以保证循环不中断
            logger.exception("积分冻结扫描任务执行异常")
        await asyncio.sleep(settings.credit_freeze_scan_interval_seconds)
