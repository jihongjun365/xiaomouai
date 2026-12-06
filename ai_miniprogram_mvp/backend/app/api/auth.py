"""认证相关路由：微信小程序登录 + 预览模式的"模拟微信一键登录"。

真实的小程序登录链路（`POST /api/auth/wx-login`）需要前端 `wx.login()` 拿到 code，
而 `wx.login()` 只存在于微信小程序运行时里：微信开发者工具、真机、或者 HBuilderX 的
小程序模拟器。在普通浏览器（本项目 `npm run dev:h5` 的预览方式）里根本没有微信环境，
拿不到 code，因此预览时登录会失败——这是技术形态限制，不是代码 bug。

为了在没有微信环境时也能完整体验"一键登录 -> 个人中心 -> 积分/作品"的整条链路，
这里额外提供一个**仅预览模式存在**的模拟登录接口，行为刻意和真实登录保持同构：

    POST /api/auth/preview-login            （PREVIEW_MODE=true 才有；否则 404）
    GET  /api/auth/preview-accounts         （同上）

设计要点：
- 不引入任何"跳过鉴权"的捷径：拿到 account 后仍用确定性哈希生成 openid，然后走与真实
  登录**完全同一套**「查找或创建用户 -> 签发 JWT」逻辑，下游所有接口的鉴权路径不变。
- 确定性 openid：同一个演示账号反复登录始终是同一个用户，积分、作品、订单都能延续。
- PREVIEW_MODE=false（默认/生产）时这两个路由根本不会注册，也不需要额外的运行时判断。
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import create_access_token
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    PreviewAccountListOut,
    PreviewAccountOut,
    PreviewLoginRequest,
    WxLoginRequest,
    WxLoginResponse,
)
from app.services.id_generator import generate_digital_id
from app.services.wx_service import wx_service

router = APIRouter(prefix="/api/auth", tags=["认证"])


async def _login_by_openid(
    *,
    openid: str,
    unionid: str | None,
    db: AsyncSession,
    nickname: str | None = None,
    avatar_url: str | None = None,
) -> WxLoginResponse:
    """按 openid 查找或创建用户并签发 JWT。

    真实微信登录与预览模式模拟登录共用这一段，保证两条链路的用户创建规则（初始积分、
    digital_id 生成等）完全一致，不会出现"模拟登录的用户和真实登录的用户行为不同"。
    """
    result = await db.execute(select(User).where(User.openid == openid))
    user = result.scalar_one_or_none()
    is_new_user = False
    if user is None:
        # 新用户赠送初始积分，具体额度及活动规则按产品需求调整。
        # digital_id 全局唯一，极小概率随机生成冲突时重试，最多尝试5次。
        for _ in range(5):
            try:
                user = User(
                    openid=openid,
                    unionid=unionid,
                    nickname=nickname,
                    avatar_url=avatar_url,
                    credit_balance=100,
                    digital_id=generate_digital_id(),
                )
                db.add(user)
                await db.commit()
                await db.refresh(user)
                break
            except Exception:  # noqa: BLE001 - 主键/唯一键冲突后重试
                await db.rollback()
        is_new_user = True
    elif nickname is not None or avatar_url is not None:
        # 模拟登录时允许把昵称/头像写回，方便演示"个人中心"的展示效果。
        if nickname is not None:
            user.nickname = nickname
        if avatar_url is not None:
            user.avatar_url = avatar_url
        await db.commit()
        await db.refresh(user)

    token = create_access_token(subject=str(user.id))
    return WxLoginResponse(access_token=token, user_id=user.id, is_new_user=is_new_user)


@router.post("/wx-login", response_model=WxLoginResponse, summary="微信小程序登录")
async def wx_login(payload: WxLoginRequest, db: AsyncSession = Depends(get_db)) -> WxLoginResponse:
    """用前端 wx.login 获取的 code 换取 openid，创建或查找用户并签发 JWT token."""
    session_info = await wx_service.code2session(payload.code)
    return await _login_by_openid(
        openid=session_info["openid"],
        unionid=session_info.get("unionid"),
        db=db,
    )


# --- 预览模式专用：模拟微信一键登录 -------------------------------------------------
# 演示账号清单：account 会进入确定性 openid 的计算，改这里等于"换一个人"。
PREVIEW_ACCOUNTS: list[dict] = [
    {
        "account": "preview-demo-a",
        "nickname": "小橙同学",
        "avatar_emoji": "🍊",
        "description": "新用户视角，带 100 初始积分",
    },
    {
        "account": "preview-demo-b",
        "nickname": "阿蓝",
        "avatar_emoji": "🫐",
        "description": "另一个独立账号，用于验证数据隔离",
    },
]


def _preview_openid(account: str) -> str:
    """与 wx_service._preview_code2session 同一套规则，保证 code2session 与模拟登录一致。"""
    return wx_service._preview_code2session(account)["openid"]


@router.get(
    "/preview-accounts",
    response_model=PreviewAccountListOut,
    summary="【仅预览模式】演示账号列表",
)
async def preview_accounts(db: AsyncSession = Depends(get_db)) -> PreviewAccountListOut:
    """列出可直接一键登录的演示账号，并标注该账号是否已经创建过（是否已有数据）。"""
    if not settings.preview_mode:
        # 非预览模式下路由不应存在；即便被注册也统一按"不存在"处理，避免暴露演示能力。
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    accounts: list[PreviewAccountOut] = []
    for item in PREVIEW_ACCOUNTS:
        openid = _preview_openid(item["account"])
        exists = (
            await db.execute(select(User.id).where(User.openid == openid))
        ).first() is not None
        accounts.append(
            PreviewAccountOut(
                account=item["account"],
                nickname=item["nickname"],
                avatar_emoji=item["avatar_emoji"],
                description=item["description"],
                openid=openid,
                exists=exists,
            )
        )
    return PreviewAccountListOut(
        accounts=accounts,
        hint="当前为本地预览模式：浏览器里没有微信环境，这里用演示账号模拟微信一键登录，"
        "登录后的用户体系、JWT 鉴权、积分与作品逻辑与真实小程序登录完全一致。",
    )


@router.post(
    "/preview-login",
    response_model=WxLoginResponse,
    summary="【仅预览模式】模拟微信一键登录",
)
async def preview_login(
    payload: PreviewLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> WxLoginResponse:
    """模拟"微信一键登录"：不需要真实 code，也不调用任何微信接口。

    - 仅 PREVIEW_MODE=true 时可用；生产环境该路由根本不会注册（见 app/main.py）。
    - 内部用 account 生成确定性 openid，再走与真实登录相同的用户创建 + JWT 签发逻辑，
      下游接口（/api/users/me、积分、作品、订单等）的鉴权与业务代码都不需要任何特殊处理。
    """
    if not settings.preview_mode:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")

    account = (payload.account or "").strip()
    if not account:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="account 不能为空")

    return await _login_by_openid(
        openid=_preview_openid(account),
        unionid=None,
        db=db,
        nickname=payload.nickname or f"微信用户_{account[-4:]}",
        avatar_url=payload.avatar_url,
    )
