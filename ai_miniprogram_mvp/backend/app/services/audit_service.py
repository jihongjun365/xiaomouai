"""内容安全审核服务抽象与实现。

默认返回 MockContentAuditService（本地开发用），生产环境需要通过
settings.audit_provider="wx" 切换为 WxContentAuditService（真实微信接口）。
"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class AuditResult:
    """内容审核结果。"""

    passed: bool
    result: str  # pass / reject / review
    reason: str | None = None


class ContentAuditService(ABC):
    """内容安全审核抽象基类。"""

    @abstractmethod
    async def check_text(self, content: str) -> AuditResult:
        """文本内容安全审核。"""
        ...

    @abstractmethod
    async def check_image(self, media_url: str) -> AuditResult:
        """图片内容安全审核（生产环境通常是异步接口，需要回调或轮询获取结果）。"""
        ...


class MockContentAuditService(ContentAuditService):
    """本地开发 Mock 实现：默认全部通过，不做任何真实审核。

    !!! 生产环境必须切换为 WxContentAuditService，否则违规内容不会被拦截 !!!
    仅用于本地开发联调流程，不接入任何真实网络请求。
    """

    async def check_text(self, content: str) -> AuditResult:
        return AuditResult(passed=True, result="pass")

    async def check_image(self, media_url: str) -> AuditResult:
        return AuditResult(passed=True, result="pass")


class WxContentAuditService(ContentAuditService):
    """生产环境实现：接入微信官方内容安全接口。

    - 文本审核：security.msgSecCheck
      https://developers.weixin.qq.com/miniprogram/dev/OpenApiDoc/sec-center/sec-check/msgSecCheck.html
    - 图片审核：security.mediaCheckAsync（异步接口，需配置 wxa_media_check 事件回调接收审核结果，
      本骨架实现仅发起检测请求，回调接收逻辑需要额外补充一个事件回调路由）
      https://developers.weixin.qq.com/miniprogram/dev/OpenApiDoc/sec-center/sec-check/mediaCheckAsync.html

    !!! 需要先在 app/services/wx_service.py 中补全 get_access_token() 的真实实现
    （调用 wx_access_token_url，用 wx_app_id + wx_app_secret 换取并缓存 access_token，
    token 有效期约7200秒，需要在到期前刷新，不能每次请求都重新换取）!!!
    """

    def __init__(self) -> None:
        self._settings = get_settings()

    async def _get_access_token(self) -> str:
        """获取微信接口调用凑数 access_token。

        !!! 这里是必须替换的占位实现 !!! 当前直接抛出异常，防止在未配置真实
        AppID/AppSecret 的情况下被误当作"已经能用"而悄悄跳过审核。
        生产环境接入步骤：
        1. 在 app/services/wx_service.py 实现 get_cached_access_token()，
           内部调用 self._settings.wx_access_token_url 换取 token 并用 Redis 缓存
           （缓存时间建议比官方 7200 秒有效期略短，例如 7000 秒）。
        2. 将下面这行替换为对该函数的调用。
        """
        raise NotImplementedError(
            "WxContentAuditService 需要先实现 access_token 获取逻辑（见本方法 docstring），"
            "请勿在未完成接入前将 audit_provider 配置为 'wx' 用于生产流量。"
        )

    async def check_text(self, content: str) -> AuditResult:
        access_token = await self._get_access_token()
        url = "https://api.weixin.qq.com/wxa/msg_sec_check"
        payload = {
            "version": 2,
            "scene": 2,  # 2 = 评论场景，可按实际使用场景调整（1资料/2评论/3论坛/4社交日志）
            "content": content,
            # openid 字段生产环境应传入当前发起请求的真实用户 openid，便于微信侧风控追溯
            "openid": "",
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(url, params={"access_token": access_token}, json=payload)
                data = resp.json()
        except httpx.HTTPError as exc:
            logger.exception("调用微信内容安全文本审核接口失败: %s", exc)
            # 审核服务不可用时的降级策略需要业务侧明确：这里选择"审核失败则拒绝"（更保守），
            # 而不是"审核失败则放行"，避免因为网络抖动导致违规内容被放过。
            return AuditResult(passed=False, result="reject", reason="内容安全审核服务暂时不可用，请稍后重试")

        # errcode=0 表示内容未命中风控规则；87014 等错误码表示命中违规，具体结果在 result.suggest 中
        # （suggest: risky-建议拒绝 / review-建议人工复核 / pass-建议通过）
        if data.get("errcode") == 0:
            suggest = data.get("result", {}).get("suggest", "pass")
            if suggest == "pass":
                return AuditResult(passed=True, result="pass")
            if suggest == "review":
                return AuditResult(passed=False, result="review", reason="内容命中风控规则，需人工复核")
            return AuditResult(passed=False, result="reject", reason="内容未通过安全审核")

        logger.warning("微信内容安全接口返回异常: %s", data)
        return AuditResult(passed=False, result="reject", reason="内容安全审核异常，已拦截")

    async def check_image(self, media_url: str) -> AuditResult:
        # 图片异步审核：发起检测后微信会通过 wxa_media_check 事件回调异步推送结果，
        # 这里仅做请求发起的骨架，真实的回调接收与结果匹配逻辑需要额外实现。
        raise NotImplementedError(
            "图片内容安全审核为异步接口，需要额外实现 wxa_media_check 事件回调路由后才能使用，"
            "当前仅提供文本审核(check_text)的完整骨架实现。"
        )


def get_audit_service() -> ContentAuditService:
    """按配置返回当前启用的内容审核服务实现。

    settings.audit_provider == "wx" 时返回真实微信审核实现（需先完成 access_token 接入），
    否则返回本地开发用的 Mock 实现。
    """
    settings = get_settings()
    if settings.audit_provider == "wx":
        return WxContentAuditService()
    return MockContentAuditService()
