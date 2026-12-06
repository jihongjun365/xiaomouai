"""视频生成服务抽象与 Mock 实现，用于营销视频生成任务队列。

生产环境替换说明：
视频生成调用的是真实的闭源商用API（可灵 / 即梦AI视频版 / Vidu 等），当前阶段无法真实接入，
这里先按这些服务商共同的"提交任务 -> 返回任务ID -> 轮询任务结果"异步范式搭建完整骨架：
- `submit_task`：提交一次生成请求，返回第三方任务ID（或 Mock 场景下的内部任务标识）。
- `poll_task_status`：用上面返回的任务ID去查询当前生成状态，返回统一的 VideoTaskResult。

真实接入时，请参考下方 `KlingVideoGenerationService` 示例骨架实现 LLMService 同款模式
（见 app/services/llm_service.py 的 DeepSeekLLMService）：新增子类，在
app/core/config.py 配置真实的 video_generation_api_key / video_generation_api_base，
并把 settings.video_generation_provider 切换为对应取值，`get_video_generation_service()`
会自动按配置选择实现，调用方（app/services/video_task_service.py）完全不用改动。
"""
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from app.core.config import settings


@dataclass
class VideoTaskResult:
    """视频生成任务的一次轮询结果。"""

    status: str  # processing / succeeded / failed
    video_url: str | None = None
    error_message: str | None = None


class VideoGenerationService(ABC):
    """视频生成服务抽象基类。"""

    @abstractmethod
    async def submit_task(self, prompt: str, source_image_url: str | None = None) -> str:
        """提交一次视频生成请求，返回第三方任务ID（或内部任务标识），供后续轮询使用。"""
        ...

    @abstractmethod
    async def poll_task_status(self, external_task_id: str) -> VideoTaskResult:
        """查询指定任务的当前生成状态。"""
        ...


class MockVideoGenerationService(VideoGenerationService):
    """本地开发/演示用 Mock 实现：不调用任何真实外部视频生成API。

    真实的视频生成（可灵、即梦AI视频版、Vidu等）都是"提交任务后异步生成"，往往需要几十秒到
    几分钟才能出片，绝不是提交后立刻拿到结果。为了让本地开发/联调时"排队中 -> 生成中 ->
    已完成"的前端轮询体验尽量贴近真实情况，这里按固定耗时模拟：
      - 提交后的 PROCESSING_DURATION_SECONDS 秒内，poll_task_status 返回 processing；
      - 超过该时长后返回 succeeded，并给一个真实可访问、不会404的占位视频 URL。

    为了不依赖额外的内存字典/数据库查询去记录"任务何时提交"（poll_task_status 的入参只有
    external_task_id 一个字符串），本实现把提交时间编码进 mock 任务ID本身：
    `mock-{提交时的unix时间戳}-{随机后缀}`。poll_task_status 从ID中解析出提交时间，
    再与当前时间比较即可判断是否"模拟生成完成"，不需要任何额外的状态存储，这也让
    MockVideoGenerationService 本身是无状态、可在多个请求/多个进程间安全共享的单例。
    """

    # 模拟"生成中"持续的秒数：提交后 30 秒内查询都返回 processing，超过后返回 succeeded
    PROCESSING_DURATION_SECONDS = 30

    # 占位视频：Big Buck Bunny 示例片，w3schools 官方长期托管的公开测试视频，不会404，
    # 真实接入后请替换为第三方服务商返回的真实生成视频URL。
    PLACEHOLDER_VIDEO_URL = "https://www.w3schools.com/html/mov_bbb.mp4"

    async def submit_task(self, prompt: str, source_image_url: str | None = None) -> str:
        submitted_at = int(time.time())
        suffix = uuid.uuid4().hex[:8]
        return f"mock-{submitted_at}-{suffix}"

    async def poll_task_status(self, external_task_id: str) -> VideoTaskResult:
        submitted_at = self._parse_submitted_at(external_task_id)
        if submitted_at is None:
            # 任务ID格式不是本Mock实现生成的，视为异常任务，直接判失败，不默默返回假成功
            return VideoTaskResult(
                status="failed",
                video_url=None,
                error_message=f"无法识别的mock任务ID：{external_task_id}",
            )

        elapsed_seconds = time.time() - submitted_at
        if elapsed_seconds < self.PROCESSING_DURATION_SECONDS:
            return VideoTaskResult(status="processing", video_url=None, error_message=None)

        return VideoTaskResult(status="succeeded", video_url=self.PLACEHOLDER_VIDEO_URL, error_message=None)

    @staticmethod
    def _parse_submitted_at(external_task_id: str) -> float | None:
        """从 `mock-{timestamp}-{suffix}` 格式的任务ID中解析出提交时的unix时间戳。"""
        try:
            prefix, timestamp_str, _suffix = external_task_id.split("-", 2)
        except (ValueError, AttributeError):
            return None
        if prefix != "mock":
            return None
        try:
            return float(timestamp_str)
        except ValueError:
            return None


class KlingVideoGenerationService(VideoGenerationService):
    """生产环境占位：接入"可灵"视频生成API的调用骨架。

    !!! 生产环境必须替换为真实密钥，严禁硬编码 !!!
    settings.video_generation_api_key 目前是占位值，部署时必须通过安全的密钥管理系统
    （如 AWS Secrets Manager / Vault）注入真实密钥，并把 settings.video_generation_provider
    切换为 "kling"。

    接口字段以可灵官方文档为准，这里按业界视频生成API通用的"提交任务 -> 返回任务ID ->
    轮询结果"范式搭建骨架（鉴权头部、请求体/响应体结构均为示例占位），接入时请对照官方文档
    调整 URL、字段名与状态取值映射。若改接即梦AI视频版 / Vidu 等其他服务商，可参考本类
    新增一个同构的子类（例如 JimengVideoGenerationService），并在
    `get_video_generation_service()` 中按 settings.video_generation_provider 切换。
    """

    PLACEHOLDER_API_KEY = "YOUR_VIDEO_GENERATION_API_KEY"

    def _ensure_real_credentials(self) -> None:
        """调用任何真实接口前先检查密钥是否仍是占位值，绝不允许默默返回假数据。"""
        if settings.video_generation_api_key == self.PLACEHOLDER_API_KEY:
            raise RuntimeError(
                "video_generation_api_key 仍为占位值，需要配置真实密钥后才能调用可灵视频生成API。"
                "请通过密钥管理系统注入真实密钥到 VIDEO_GENERATION_API_KEY 环境变量，"
                "并确认 settings.video_generation_provider 已切换为生产环境提供方。"
            )

    async def submit_task(self, prompt: str, source_image_url: str | None = None) -> str:
        self._ensure_real_credentials()
        import httpx  # 局部import，避免 Mock 场景下的强依赖

        payload: dict[str, Any] = {"prompt": prompt}
        if source_image_url:
            payload["image_url"] = source_image_url
        headers = {
            "Authorization": f"Bearer {settings.video_generation_api_key}",  # 生产环境请替换为真实Key
            "Content-Type": "application/json",
        }
        url = f"{settings.video_generation_api_base}/v1/videos/generations"

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            # 具体返回字段名需按官方文档调整，例如 data["task_id"] 或 data["data"]["id"]
            return data["task_id"]

    async def poll_task_status(self, external_task_id: str) -> VideoTaskResult:
        self._ensure_real_credentials()
        import httpx  # 局部import，避免 Mock 场景下的强依赖

        headers = {"Authorization": f"Bearer {settings.video_generation_api_key}"}
        url = f"{settings.video_generation_api_base}/v1/videos/generations/{external_task_id}"

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            # 具体状态字段名/取值需按官方文档调整，这里给出常见的三态映射示例
            remote_status = data.get("status")
            status_map = {
                "submitted": "processing",
                "running": "processing",
                "succeed": "succeeded",
                "succeeded": "succeeded",
                "failed": "failed",
            }
            mapped_status = status_map.get(remote_status, "processing")
            return VideoTaskResult(
                status=mapped_status,
                video_url=data.get("video_url"),
                error_message=data.get("fail_reason"),
            )


def get_video_generation_service() -> VideoGenerationService:
    """根据配置返回当前启用的视频生成服务实现。"""
    if settings.video_generation_provider == "kling":
        return KlingVideoGenerationService()
    # 默认使用 Mock 实现，方便本地无密钥跑通；生产环境请切换 video_generation_provider。
    return MockVideoGenerationService()
