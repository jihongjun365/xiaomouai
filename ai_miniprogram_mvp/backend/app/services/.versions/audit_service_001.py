"""内容安全审核服务抽象与 Mock 实现."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class AuditResult:
    """内容审核结果."""

    passed: bool
    result: str  # pass / reject / review
    reason: str | None = None


class ContentAuditService(ABC):
    """内容安全审核抽象基类."""

    @abstractmethod
    async def check_text(self, content: str) -> AuditResult:
        """文本内容安全审核."""
        ...

    @abstractmethod
    async def check_image(self, media_url: str) -> AuditResult:
        """图片内容安全审核（生产环境通常是异步接口，需要回调或轮询获取结果）."""
        ...


class MockContentAuditService(ContentAuditService):
    """本地开发 Mock 实现：默认全部通过，不做任何真实审核.

    !!! 生产环境必须替换为真实实现，否则内容安全完全没有保障 !!!
    - 文本审核请接入微信 `security.msgSecCheck` 接口：
      https://developers.weixin.qq.com/miniprogram/dev/OpenApiDoc/sec-center/sec-check/msgSecCheck.html
    - 图片审核请接入微信 `security.mediaCheckAsync` 接口（异步接口，需要配置
      `wxa_media_check` 事件回调接收审核结果）：
      https://developers.weixin.qq.com/miniprogram/dev/OpenApiDoc/sec-center/sec-check/mediaCheckAsync.html
    - 调用这些接口都需要通过 access_token，access_token 的获取与缓存刷新也需要额外实现。
    """

    async def check_text(self, content: str) -> AuditResult:
        return AuditResult(passed=True, result="pass")

    async def check_image(self, media_url: str) -> AuditResult:
        return AuditResult(passed=True, result="pass")


def get_audit_service() -> ContentAuditService:
    """返回当前启用的内容审核服务实现.

    生产环境可通过配置或依赖注入切换为真实的 WxContentAuditService 实现。
    """
    return MockContentAuditService()
