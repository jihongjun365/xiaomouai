"""AI对话创作台路由：创建会话、发送消息（流式SSE）、历史会话列表."""
import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.redis_client import get_redis
from app.db.session import get_db
from app.models.work import Work
from app.models.audit import ContentAuditLog
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.user import User
from app.schemas.common import Page
from app.schemas.conversation import ConversationCreate, ConversationOut
from app.schemas.message import MessageCreate
from app.services.audit_service import get_audit_service
from app.services.credit_service import CreditService, FreezeStateError, InsufficientCreditsError
from app.services.llm_service import get_llm_service

router = APIRouter(prefix="/api/conversations", tags=["AI对话创作台"])

# 每次AI消息生成消耗的积分数。生产环境可按技能/模型/字数差异化配置，这里简化为固定值。
MESSAGE_CREDIT_COST = 10


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED, summary="创建新对话")
async def create_conversation(
    payload: ConversationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Conversation:
    """创建一个新的AI对话创作台会话."""
    conversation = Conversation(user_id=current_user.id, title=payload.title, skill_id=payload.skill_id)
    db.add(conversation)
    await db.commit()
    await db.refresh(conversation)
    return conversation


@router.get("", response_model=Page[ConversationOut], summary="历史会话列表")
async def list_conversations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Page[ConversationOut]:
    """分页获取当前用户的历史会话列表."""
    total_result = await db.execute(
        select(func.count()).select_from(Conversation).where(Conversation.user_id == current_user.id)
    )
    total = total_result.scalar_one()

    result = await db.execute(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = result.scalars().all()
    return Page[ConversationOut](items=list(items), total=total, page=page, page_size=page_size)


def _build_prompt(content: str, skill_id: int | None, style_params: dict | None) -> str:
    """将用户输入、技能模板与风格参数组装成最终发给LLM的Prompt.

    生产环境应根据 skill_id 从数据库加载 Skill.prompt_template 并做变量替换
    （例如 "{user_input}"、"{tone}" 等占位符），这里为保持骨架简洁，直接拼接说明信息。
    """
    parts = [content]
    if skill_id:
        parts.append(f"[使用技能ID: {skill_id}]")
    if style_params:
        parts.append(f"[风格参数: {json.dumps(style_params, ensure_ascii=False)}]")
    return "\n".join(parts)


@router.post("/{conversation_id}/messages", summary="发送消息（流式返回AI生成内容）")
async def send_message(
    conversation_id: int,
    payload: MessageCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
) -> StreamingResponse:
    """发送一条消息并以 SSE 流式返回AI生成结果.

    流程：内容安全审核（输入侧） -> 积分预扣(freeze) -> 调用LLM流式生成
    -> 内容安全审核（输出侧） -> 成功则结算积分(settle)，失败/异常则释放积分(release)。
    """
    conv_result = await db.execute(
        select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == current_user.id)
    )
    conversation = conv_result.scalar_one_or_none()
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="会话不存在")

    audit_service = get_audit_service()

    # --- 输入侧内容安全审核 ---
    input_audit = await audit_service.check_text(payload.content)
    db.add(
        ContentAuditLog(
            user_id=current_user.id,
            content_type="text",
            content_ref=f"conversation:{conversation_id}:input",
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

    user_message = Message(
        conversation_id=conversation_id,
        user_id=current_user.id,
        role="user",
        content=payload.content,
        skill_id=payload.skill_id,
        style_params=payload.style_params,
    )
    db.add(user_message)
    await db.commit()
    await db.refresh(user_message)

    # --- 积分预扣（冻结） ---
    credit_service = CreditService(db, redis)
    idempotency_key = f"msg:{conversation_id}:{user_message.id}:{uuid.uuid4().hex}"
    try:
        freeze = await credit_service.freeze_credits(
            user_id=current_user.id,
            amount=MESSAGE_CREDIT_COST,
            idempotency_key=idempotency_key,
            biz_ref=f"message:{user_message.id}",
        )
    except InsufficientCreditsError:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={"code": "INSUFFICIENT_CREDITS", "message": "积分余额不足"},
        )

    prompt = _build_prompt(payload.content, payload.skill_id, payload.style_params)
    llm_service = get_llm_service()

    async def event_stream() -> AsyncIterator[str]:
        """生成 SSE 事件流；生成完成后结算积分，异常或审核未通过则释放积分."""
        collected: list[str] = []
        try:
            async for chunk in llm_service.stream_chat(prompt=prompt, style_params=payload.style_params):
                collected.append(chunk)
                yield f"data: {json.dumps({'delta': chunk}, ensure_ascii=False)}\n\n"

            full_text = "".join(collected)

            # --- 输出侧内容安全审核 ---
            output_audit = await audit_service.check_text(full_text)
            db.add(
                ContentAuditLog(
                    user_id=current_user.id,
                    content_type="text",
                    content_ref=f"conversation:{conversation_id}:output",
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

            assistant_message = Message(
                conversation_id=conversation_id,
                user_id=current_user.id,
                role="assistant",
                content=full_text,
                skill_id=payload.skill_id,
            )
            db.add(assistant_message)
            await credit_service.settle_credits(freeze.id, remark="AI消息生成结算")
            await db.commit()
            await db.refresh(assistant_message)

            # --- 将本次AI生成结果写入作品库，供"我的作品"页面展示 ---
            # type 固定为 "text"：当前MVP仅支持文本生成，多模态（图片/视频）产出
            # 落地时需要在此根据 llm_service 返回的实际内容类型区分写入。
            work = Work(
                user_id=current_user.id,
                type="text",
                title=(full_text[:30] + "...") if len(full_text) > 30 else full_text,
                content=full_text,
                conversation_id=conversation_id,
            )
            db.add(work)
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
