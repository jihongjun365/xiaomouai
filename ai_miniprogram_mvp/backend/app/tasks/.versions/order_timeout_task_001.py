"""后台定时任务：扫描超时未支付的订单并自动关闭.

写法参考 app/tasks/credit_release_task.py 的常驻 asyncio 循环，生产环境同样建议改用
APScheduler / Celery beat 等更健壮的调度方案，并加上分布式锁防止多实例部署时重复扫描。
"""
import asyncio
import logging

from app.core.config import settings
from app.core.redis_client import redis_client
from app.db.session import AsyncSessionLocal
from app.services.payment_service import PaymentService

logger = logging.getLogger(__name__)


async def run_order_timeout_loop() -> None:
    """常驻循环任务：每隔 order_timeout_scan_interval_seconds 秒扫描一次超时未支付订单.

    超过 order_timeout_seconds（默认30分钟）仍为 pending 状态的订单会被标记为 closed，
    对应 app/services/payment_service.py 的 `scan_and_close_timeout_orders`。
    """
    while True:
        try:
            async with AsyncSessionLocal() as db:
                service = PaymentService(db, redis_client)
                closed = await service.scan_and_close_timeout_orders()
                if closed:
                    logger.info("自动关闭了 %d 条超时未支付订单", closed)
        except Exception:  # noqa: BLE001 - 后台任务需要吞掉异常以保证循环不中断
            logger.exception("订单超时扫描任务执行异常")
        await asyncio.sleep(settings.order_timeout_scan_interval_seconds)
