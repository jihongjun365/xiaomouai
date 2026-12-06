"""图片理解服务抽象与实现，用于从商品图片中识别物体、提取营销卖点建议，
作为营销文案生成的前置数据准备层之一。

生产环境替换说明：
- 默认（settings.image_understanding_provider == "mock"）返回 MockImageUnderstandingService
  的固定示例结果，仅用于本地开发联调。
- 生产环境需要将 settings.image_understanding_provider 切换为 "vlm"，启用
  VlmImageUnderstandingService，接入支持图片理解的多模态大模型（例如通义千问VL、
  或其他兼容OpenAI多模态协议的VLM服务）。image_understanding_api_key 必须通过密钥
  管理系统（如 AWS Secrets Manager / Vault）注入，不能硬编码或提交到版本库。
- 不同VLM服务商的请求/响应字段差异较大，下方实现仅给出一个通用占位调用骨架
  （参考 llm_service.py 中 DeepSeekLLMService 对 OpenAI兼容协议的处理方式），
  接入具体服务商前需要按官方文档调整 payload 结构与返回值解析逻辑。
"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class ProductImageInfo:
    """图片理解结果，供营销文案生成Prompt使用。"""

    detected_objects: list[str] = field(default_factory=list)
    suggested_selling_points: list[str] = field(default_factory=list)
    description: str = ""


class ImageUnderstandingService(ABC):
    """图片理解服务抽象基类。"""

    @abstractmethod
    async def analyze_product_image(self, image_url: str) -> ProductImageInfo:
        """分析商品图片，返回识别到的物体、建议卖点与整体描述。"""
        ...


class MockImageUnderstandingService(ImageUnderstandingService):
    """本地开发用：返回固定的示例分析结果，不调用任何真实多模态模型接口。

    !!! 本实现仅用于本地开发联调，严禁直接用于生产环境 !!!
    """

    async def analyze_product_image(self, image_url: str) -> ProductImageInfo:
        return ProductImageInfo(
            detected_objects=["商品主体", "包装", "背景陈设"],
            suggested_selling_points=[
                "外观设计精致，适合拍照分享传播",
                "包装完整规整，送礼体验感更佳",
                "细节工艺用料考究，品质感强",
            ],
            description=(
                f"【Mock图片理解】针对图片 {image_url} 的本地占位分析结果，"
                "生产环境请将 image_understanding_provider 切换为 'vlm' 并接入真实多模态模型。"
            ),
        )


class VlmImageUnderstandingService(ImageUnderstandingService):
    """生产环境骨架：调用多模态大模型（如通义千问VL）分析商品图片。

    !!! 生产环境接入前必须替换为真实密钥与真实接口地址 !!!
    image_understanding_api_key 必须从密钥管理系统注入，settings.image_understanding_api_base /
    image_understanding_model 请按实际接入的服务商文档配置（通义千问VL 可参考 DashScope /
    百炼平台的多模态模型文档，接口通常兼容 OpenAI 的 chat.completions 协议，
    图片以 image_url 内容块的形式传入）。
    """

    async def analyze_product_image(self, image_url: str) -> ProductImageInfo:
        import httpx  # 局部import，保持与 llm_service.py 一致的风格，避免Mock场景下的强依赖
        import json

        instruction = (
            "你是电商图片分析助手，请分析图片中的商品，并严格以JSON格式返回，"
            "字段为 detected_objects（字符串数组，图片中识别到的物体/元素）、"
            "suggested_selling_points（字符串数组，适合写入营销文案的卖点建议）、"
            "description（字符串，一句话整体描述）。不要输出JSON之外的任何内容。"
        )
        payload = {
            "model": settings.image_understanding_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": instruction},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                }
            ],
        }
        headers = {
            "Authorization": f"Bearer {settings.image_understanding_api_key}",  # 生产环境请替换为真实Key
            "Content-Type": "application/json",
        }
        url = f"{settings.image_understanding_api_base}/chat/completions"

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                data = resp.json()
        except httpx.HTTPError as exc:
            logger.exception("调用图片理解(VLM)接口失败: %s", exc)
            raise

        # 不同VLM服务商返回结构差异较大，这里假设兼容OpenAI格式：
        # choices[0].message.content 是一段按instruction要求输出的JSON文本，
        # 接入具体服务商时请按其真实返回结构调整下面的取值路径。
        try:
            content = data["choices"][0]["message"]["content"]
            parsed = json.loads(content)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            logger.exception("解析图片理解(VLM)接口返回结果失败: %s, raw=%s", exc, data)
            raise

        return ProductImageInfo(
            detected_objects=list(parsed.get("detected_objects", [])),
            suggested_selling_points=list(parsed.get("suggested_selling_points", [])),
            description=str(parsed.get("description", "")),
        )


def get_image_understanding_service() -> ImageUnderstandingService:
    """根据配置返回当前启用的图片理解服务实现，调用方式参照 audit_service.get_audit_service()。"""
    if settings.image_understanding_provider == "vlm":
        return VlmImageUnderstandingService()
    # 默认使用 Mock 实现，方便本地无密钥跑通流程；生产环境请将配置切换为 "vlm"。
    return MockImageUnderstandingService()
