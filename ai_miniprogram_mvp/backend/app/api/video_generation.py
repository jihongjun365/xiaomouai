"""营销视频生成任务路由：提交生成任务、查询任务状态、我的视频生成历史。

视频生成接入的是真实的闭源商用API（可灵 / 即梦AI视频版 / Vidu 等），当前阶段无法真实调用，
这里先打通完整的"预扣积分 -> 创建任务 -> 提交第三方(Mock) -> 轮询同步状态 -> 结算/释放积分"
链路，等真实密钥到位后，只需切换 app/core/config.py 的 video_generation_provider 即可，
本文件不需要改动。
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.redis_client import get_redis
from app.db.session import get_db
from app.models.user import User
from app.models.video_task import VideoGenerationTask
from app.schemas.common import Page
from app.schemas.video import VideoGenerateRequest, VideoTaskOut
from app.services.credit_service import InsufficientCreditsError
from app.services.credit_service import CreditService
from app.services.marketing_prompt_builder import build_video_prompt
from app.services.video_service import get_video_generation_service
from app.services.video_task_service import VideoTaskService

router = APIRouter(prefix="/api/videos", tags=["营销视频生成"])

# 视频生成成本显著高于文本生成（对比 app/api/conversations.py 的 MESSAGE_CREDIT_COST=10）：
# 视频生成调用的是真实的闭源商用API（可灵/即梦AI视频版/Vidu等），单次调用成本远高于一次LLM
# 文本对话。这里先给一个示例性常量，生产环境必须按真实视频API的计费单价（通常按秒数/分辨率/
# 清晰度档位计费）重新核算，不能直接沿用这个占位值上线。
VIDEO_GENERATION_CREDIT_COST = 100

_VALID_SOURCE_TYPES = ("url", "image", "text")


@router.post(
    "/generate",
    response_model=VideoTaskOut,
    status_code=status.HTTP_201_CREATED,
    summary="提交营销视频生成任务",
)
async def generate_video(
    payload: VideoGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> VideoGenerationTask:
    """提交一次营销视频生成任务：预扣积分 -> 创建任务记录 -> 提交给视频生成服务.

    返回的任务记录里的 `id` 即供前端轮询 `GET /api/videos/{task_id}` 使用的任务ID。
    """
    if payload.source_type not in _VALID_SOURCE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"source_type 必须是 {_VALID_SOURCE_TYPES} 之一",
        )

    prompt = build_video_prompt(
        user_input=payload.user_input,
        source_type=payload.source_type,
        source_ref=payload.source_ref,
        style=payload.style,
    )

    # --- 积分预扣（冻结） ---
    credit_service = CreditService(db, redis)
    idempotency_key = f"video:{current_user.id}:{uuid.uuid4().hex}"
    try:
        freeze = await credit_service.freeze_credits(
            user_id=current_user.id,
            amount=VIDEO_GENERATION_CREDIT_COST,
            idempotency_key=idempotency_key,
            biz_ref="video_generation",
        )
    except InsufficientCreditsError:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "INSUFFICIENT_CREDITS", "message": "积分余额不足"},
        )

    # --- 创建任务记录（pending） ---
    task = VideoGenerationTask(
        user_id=current_user.id,
        source_type=payload.source_type,
        source_ref=payload.source_ref,
        prompt=prompt,
        status="pending",
        credit_freeze_id=freeze.id,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    # --- 提交给视频生成服务（Mock / 真实），内部会处理提交失败->释放积分 ---
    video_service = get_video_generation_service()
    task_service = VideoTaskService(db, redis, video_service)
    task = await task_service.submit(task)
    return task


@router.get("/{task_id}", response_model=VideoTaskOut, summary="查询视频生成任务状态")
async def get_video_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> VideoGenerationTask:
    """查询任务状态；若仍是 pending/processing，会先同步调用一次第三方状态查询.

    succeeded 会触发积分结算 + 写入作品库，failed 会触发积分释放，具体状态迁移逻辑统一
    收口在 app/services/video_task_service.py 的 VideoTaskService，这里只负责调用。
    """
    result = await db.execute(
        select(VideoGenerationTask).where(
            VideoGenerationTask.id == task_id, VideoGenerationTask.user_id == current_user.id
        )
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    video_service = get_video_generation_service()
    task_service = VideoTaskService(db, redis, video_service)
    task = await task_service.sync_status(task)
    return task


@router.get("", response_model=Page[VideoTaskOut], summary="我的视频生成历史")
async def list_video_tasks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Page[VideoTaskOut]:
    """分页查询当前用户的视频生成任务历史，按创建时间倒序."""
    total_result = await db.execute(
        select(func.count()).select_from(VideoGenerationTask).where(
            VideoGenerationTask.user_id == current_user.id
        )
    )
    total = total_result.scalar_one()

    result = await db.execute(
        select(VideoGenerationTask)
        .where(VideoGenerationTask.user_id == current_user.id)
        .order_by(VideoGenerationTask.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = result.scalars().all()
    return Page[VideoTaskOut](items=list(items), total=total, page=page, page_size=page_size)
