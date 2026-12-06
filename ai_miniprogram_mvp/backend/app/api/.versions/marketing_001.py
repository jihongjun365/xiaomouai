"""营销文案生成路由：URL品牌信息抓取、商品图片理解、营销文案流式生成（SSE）。

/generate-copy 的积分预扣/结算/审核链路与 app/api/conversations.py 的 send_message
保持一致，复用 app/services/credit_service.py（CreditService冻结/结算/释放）与
app/services/audit_service.py（内容安全审核），以保证与现有AI对话创作台相同的计费与
审核规范，不单独搭一套"轻量版"流程。
"""
import json
import logging
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.redis_client import get_redis
from app.db.session import get_db
from app.models.audit import ContentAuditLog
from app.models.user import User
from app.models.work import Work
from app.schemas.marketing import (
    BrandInfoOut,
    GenerateCopyRequest,
    ImageAnalyzeRequest,
    ProductImageInfoOut,
    UrlAnalyzeRequest,
)
from app.services.audit_service import get_audit_service
from app.services.credit_service import CreditService, FreezeStateError, InsufficientCreditsError
from app.services.image_understanding_service import ProductImageInfo, get_image_understanding_service
from app.services.llm_service import get_llm_service
from app.services.marketing_prompt_builder import build_marketing_copy_prompt
from app.services.url_fetch_service import BrandInfo, UrlFetchError, get_url_content_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/marketing", tags=["营销文案生成"])

# 每次营销文案生成消耗的积分数。与AI对话创作台（conversations.MESSAGE_CREDIT_COST）
# 保持同一量级，生产环境可按模型/字数差异化配置。
MARKETING_COPY_CREDIT_COST = 10


@router.post("/analyze-url", response_model=BrandInfoOut, summary="抓取URL页面并提取品牌/商品信息")
async def analyze_url(
    payload: UrlAnalyzeRequest,
    current_user: User = Depends(get_current_user),
) -> BrandInfo:
    """抓取品牌活动页/商品详情页URL，提取标题、描述、主图、品类等信息。"""
    service = get_url_content_service()
    try:
        return await service.fetch_brand_info(payload.url)
    except UrlFetchError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/analyze-image", response_model=ProductImageInfoOut, summary="分析商品图片，提取卖点建议")
async def analyze_image(
    payload: ImageAnalyzeRequest,
    current_user: User = Depends(get_current_user),
) -> ProductImageInfo:
    """调用图片理解服务分析商品图片（图片需先通过 POST /api/uploads/image 上传得到URL）。"""
    service = get_image_understanding_service()
    try:
        return await service.analyze_product_image(payload.image_url)
    except Exception:
        logger.exception("图片理解调用失败")
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="图片理解服务调用失败，请稍后重试")


@router.post("/generate-copy", summary="生成营销文案（流式SSE返回），可结合URL品牌信息与图片理解结果")
async def generate_copy(
    payload: GenerateCopyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> StreamingResponse:
    """营销文案生成接口。

    流程（与 conversations.send_message 一致）：
    内容安全审核（输入） -> 积分预扣(freeze) -> 可选抓取URL品牌信息/分析商品图片
    -> 组装营销文案Prompt -> 调用LLM流式生成 -> 内容安全审核（输出）
    -> 成功则结算积分(settle)并写入作品库(Work)，失败/异常则释放积分(release)。
    """
    audit_service = get_audit_service()

    # --- 输入侧内容安全审核 ---
    input_audit = await audit_service.check_text(payload.user_input)
    db.add(
        ContentAuditLog(
            user_id=current_user.id,
            content_type="text",
            content_ref=f"marketing:generate_copy:input:{uuid.uuid4().hex}",
            direction="input",
            audit_result=input_audit.result,
            reject_reason=input_audit.reason,
        )
    )
    await db.commit()
    if not input_audit.passed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "CONTENT_REJECTED", "message": input_audit.reason or "内容未通过安全审核"},
        )

    # --- 积分预扣（冻结） ---
    credit_service = CreditService(db, redis)
    idempotency_key = f"marketing:generate_copy:{current_user.id}:{uuid.uuid4().hex}"
    try:
        freeze = await credit_service.freeze_credits(
            user_id=current_user.id,
            amount=MARKETING_COPY_CREDIT_COST,
            idempotency_key=idempotency_key,
            biz_ref=f"marketing_copy:{current_user.id}",
        )
    except InsufficientCreditsError:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "INSUFFICIENT_CREDITS", "message": "积分余额不足"},
        )

    # --- 可选：抓取URL品牌信息 / 分析商品图片 ---
    # 这两步会调用外部资源（目标网页 / 多模态模型接口），一旦失败不应让用户白白损失已冻结
    # 的积分，因此这里失败时也走release_credits退回积分，再把错误返回给前端。
    brand_info: BrandInfo | None = None
    product_image_info: ProductImageInfo | None = None
    try:
        if payload.url:
            url_service = get_url_content_service()
            brand_info = await url_service.fetch_brand_info(payload.url)
        if payload.image_url:
            image_service = get_image_understanding_service()
            product_image_info = await image_service.analyze_product_image(payload.image_url)
    except UrlFetchError as exc:
        await credit_service.release_credits(freeze.id, remark="URL抓取失败，释放积分")
        await db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        logger.exception("前置素材分析（URL抓取/图片理解）失败")
        await credit_service.release_credits(freeze.id, remark="素材分析失败，释放积分")
        await db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="素材分析服务调用失败，请稍后重试")

    prompt = build_marketing_copy_prompt(brand_info, product_image_info, payload.user_input, payload.style)
    llm_service = get_llm_service()

    async def event_stream() -> AsyncIterator[str]:
        """生成 SSE 事件流；生成完成后结算积分，异常或审核未通过则释放积分。"""
        collected: list[str] = []
        try:
            async for chunk in llm_service.stream_chat(prompt=prompt):
                collected.append(chunk)
                yield f"data: {json.dumps({'delta': chunk}, ensure_ascii=False)}\n\n"

            full_text = "".join(collected)

            # --- 输出侧内容安全审核 ---
            output_audit = await audit_service.check_text(full_text)
            db.add(
                ContentAuditLog(
                    user_id=current_user.id,
                    content_type="text",
                    content_ref=f"marketing:generate_copy:output:{uuid.uuid4().hex}",
                    direction="output",
                    audit_result=output_audit.result,
                    reject_reason=output_audit.reason,
                )
            )
            if not output_audit.passed:
                await credit_service.release_credits(freeze.id, remark="输出审核未通过，释放积分")
                await db.commit()
                yield (
                    "data: "
                    + json.dumps(
                        {
                            "error": "CONTENT_REJECTED",
                            "message": output_audit.reason or "AI生成内容未通过安全审核",
                        },
                        ensure_ascii=False,
                    )
                    + "\n\n"
                )
                yield "event: done\ndata: {}\n\n"
                return

            # --- 写入作品库，供"我的作品"页面展示 ---
            work = Work(
                user_id=current_user.id,
                type="marketing_copy",
                title=(full_text[:30] + "...") if len(full_text) > 30 else full_text,
                content=full_text,
                conversation_id=None,
            )
            db.add(work)
            await credit_service.settle_credits(freeze.id, remark="营销文案生成结算")
            await db.commit()

            yield f"data: {json.dumps({'done': True}, ensure_ascii=False)}\n\n"
            yield "event: done\ndata: {}\n\n"
        except Exception:
            # 生成过程中任何异常（LLM调用失败、超时等）都释放预扣积分，避免用户被误扣费。
            try:
                await credit_service.release_credits(freeze.id, remark="生成异常，释放积分")
                await db.commit()
            except FreezeStateError:
                pass
            yield (
                "data: "
                + json.dumps(
                    {"error": "GENERATION_FAILED", "message": "AI生成失败，积分已退回"},
                    ensure_ascii=False,
                )
                + "\n\n"
            )
            yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
