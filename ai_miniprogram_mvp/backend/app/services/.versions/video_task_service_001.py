"""营销视频生成任务状态机服务。

设计思路参考 app/services/credit_service.py：核心的状态迁移全部封装在本服务内部
（pending -> processing -> succeeded/failed），路由层（app/api/video_generation.py）与
后台兜底任务（app/tasks/video_task_poller.py）都只调用本服务的方法，不直接摆弄
VideoGenerationTask.status / video_url / error_message 等字段，避免状态迁移逻辑散落在
多处导致不一致。

本服务串联两个下游依赖：
- VideoGenerationService（app/services/video_service.py）：负责和第三方/Mock视频生成
  服务打交道，只关心"提交任务 / 查询状态"。
- CreditService（app/services/credit_service.py）：负责积分的结算（succeeded）与释放
  （failed），复用其已经验证过的并发安全写法（Redis分布式锁 + 行锁 + 幂等）。
"""
from datetime import datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.video_task import VideoGenerationTask
from app.models.work import Work
from app.services.credit_service import CreditService, FreezeStateError
from app.services.video_service import VideoGenerationService


class VideoTaskService:
    """视频生成任务状态机：提交任务 + 轮询同步状态，并驱动积分结算/释放。"""

    def __init__(self, db: AsyncSession, redis: Redis, video_service: VideoGenerationService):
        self.db = db
        self.redis = redis
        self.video_service = video_service
        self.credit_service = CreditService(db, redis)

    async def submit(self, task: VideoGenerationTask) -> VideoGenerationTask:
        """向视频生成服务提交任务。

        成功：回填 external_task_id，置为 processing。
        失败（提交请求本身抛异常，例如密钥未配置/网络异常）：直接判定为 failed 并释放积分，
        不让异常冒泡到路由层——用户已经被预扣了积分，提交失败必须要有明确的终态和退款，
        不能让请求裸抛500导致积分悬空。
        """
        source_image_url = task.source_ref if task.source_type == "image" else None
        try:
            external_task_id = await self.video_service.submit_task(
                prompt=task.prompt, source_image_url=source_image_url
            )
        except Exception as exc:  # noqa: BLE001 - 第三方调用的各类异常都要转化为任务失败态
            await self._mark_failed(task, error_message=f"提交视频生成任务失败：{exc}")
            return task

        task.external_task_id = external_task_id
        task.status = "processing"
        await self.db.commit()
        await self.db.refresh(task)
        return task

    async def sync_status(self, task: VideoGenerationTask) -> VideoGenerationTask:
        """调用一次 poll_task_status 同步任务状态。

        - 仍是 pending/processing 且已有 external_task_id 才会真正发起查询；
        - succeeded：结算积分（settle_credits）+ 写入作品库（Work）；
        - failed：释放积分（release_credits）。

        被 `GET /api/videos/{task_id}`（用户主动查询触发一次同步）与
        `app/tasks/video_task_poller.py`（后台定时批量兜底同步）两处共同复用，
        保证状态流转逻辑只有一份实现，不会出现两处判断不一致的问题。
        """
        if task.status not in ("pending", "processing") or not task.external_task_id:
            return task

        result = await self.video_service.poll_task_status(task.external_task_id)

        if result.status == "processing":
            return task
        if result.status == "succeeded":
            await self._mark_succeeded(task, video_url=result.video_url)
        elif result.status == "failed":
            await self._mark_failed(task, error_message=result.error_message or "视频生成失败")
        return task

    async def _mark_succeeded(self, task: VideoGenerationTask, video_url: str | None) -> None:
        task.status = "succeeded"
        task.video_url = video_url
        task.completed_at = datetime.utcnow()
        if task.credit_freeze_id is not None:
            try:
                await self.credit_service.settle_credits(task.credit_freeze_id, remark="营销视频生成结算")
            except FreezeStateError:
                # 冻结记录已不是 frozen 状态（例如重复同步触发两次），幂等跳过即可
                pass
        self.db.add(
            Work(
                user_id=task.user_id,
                type="video",
                title=(task.prompt[:30] + "...") if len(task.prompt) > 30 else task.prompt,
                content=video_url,
            )
        )
        await self.db.commit()
        await self.db.refresh(task)

    async def _mark_failed(self, task: VideoGenerationTask, error_message: str) -> None:
        task.status = "failed"
        task.error_message = error_message
        task.completed_at = datetime.utcnow()
        if task.credit_freeze_id is not None:
            try:
                await self.credit_service.release_credits(task.credit_freeze_id, remark="营销视频生成失败，释放积分")
            except FreezeStateError:
                pass
        await self.db.commit()
        await self.db.refresh(task)
