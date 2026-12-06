"""后台定时任务：批量扫描状态为 pending/processing 的视频生成任务并同步最新状态.

兜底场景：用户提交视频生成任务后可能直接关闭小程序、不再主动轮询
`GET /api/videos/{task_id}`。如果没有这个后台任务兜底，这些任务的 status 会永远停留在
processing，用户被预扣的积分也永远不会被结算或释放。

写法参考 app/tasks/credit_release_task.py 的常驻 asyncio 循环，生产环境同样建议改用
APScheduler / Celery beat 等更健壮的调度方案，并加上进程级分布式锁（例如
lock:task:video_poll）避免多实例部署时重复扫描。
"""
import asyncio
import logging

from sqlalchemy import select

from app.core.config import settings
from app.core.redis_client import redis_client
from app.db.session import AsyncSessionLocal
from app.models.video_task import VideoGenerationTask
from app.services.video_service import get_video_generation_service
from app.services.video_task_service import VideoTaskService

logger = logging.getLogger(__name__)


async def run_video_task_poll_loop() -> None:
    """常驻循环：每隔 video_task_poll_interval_seconds 秒扫描一次未完成的视频生成任务."""
    while True:
        try:
            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(VideoGenerationTask).where(
                        VideoGenerationTask.status.in_(["pending", "processing"])
                    )
                )
                tasks = result.scalars().all()

                video_service = get_video_generation_service()
                task_service = VideoTaskService(db, redis_client, video_service)

                synced = 0
                for task in tasks:
                    if not task.external_task_id:
                        # 还没来得及提交给第三方（极端时序：刚插入pending就被扫到），跳过本轮
                        continue
                    before_status = task.status
                    try:
                        await task_service.sync_status(task)
                    except Exception:  # noqa: BLE001 - 单个任务同步失败不应影响其它任务的轮询
                        logger.exception("同步视频生成任务状态失败 task_id=%s", task.id)
                        continue
                    if task.status != before_status:
                        synced += 1

                if synced:
                    logger.info("后台兜底同步了 %d 个视频生成任务的状态", synced)
        except Exception:  # noqa: BLE001 - 后台任务需要吞掉异常以保证循环不中断
            logger.exception("视频生成任务轮询执行异常")
        await asyncio.sleep(settings.video_task_poll_interval_seconds)
