"""LLM 服务抽象与 Mock 实现，用于 AI 对话创作台的流式生成.

生产环境替换说明：
- 真实接入 DeepSeek / 通义千问时，请实现 LLMService 的子类（可参考下方 DeepSeekLLMService 示例），
  并在 app/core/config.py 的 llm_provider / llm_api_key / llm_api_base / llm_model 中配置真实参数，
  llm_api_key 必须通过密钥管理系统注入，不能硬编码。
- 流式解析逻辑请以官方文档为准：DeepSeek 兼容 OpenAI 的 SSE 格式（`data: {...}\\n\\n`，结束标记
  `data: [DONE]`）；通义千问可以使用 DashScope SDK 或 HTTP 流式接口，返回字段名可能是
  `output.text`/`output.choices[0].message.content` 等，需要按文档调整解析逻辑。
"""
import asyncio
import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

from app.core.config import settings


class LLMService(ABC):
    """大模型服务抽象基类."""

    @abstractmethod
    async def stream_chat(
        self,
        prompt: str,
        history: list[dict[str, str]] | None = None,
        style_params: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]:
        """以流式方式逐段返回生成的文本内容."""
        ...


class MockLLMService(LLMService):
    """本地开发用的 Mock 实现：不调用任何真实外部API，按字符输出一段占位文本.

    注意：本实现仅用于本地开发跑通流程，严禁直接用于生产环境。
    """

    async def stream_chat(
        self,
        prompt: str,
        history: list[dict[str, str]] | None = None,
        style_params: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]:
        mock_reply = (
            f"【Mock AI回复】收到你的创作需求：{prompt[:50]}。"
            "这里是本地占位生成内容，生产环境请替换为真实大模型调用（见 DeepSeekLLMService 示例）。"
        )
        for ch in mock_reply:
            await asyncio.sleep(0.02)
            yield ch


class DeepSeekLLMService(LLMService):
    """生产环境示例：调用 DeepSeek Chat Completions 的流式接口.

    !!! 生产环境必须替换为真实密钥 !!!
    llm_api_key 必须从安全的密钥管理系统（如 AWS Secrets Manager / Vault）注入，
    不要写入代码或 .env 并提交到版本库。
    """

    async def stream_chat(
        self,
        prompt: str,
        history: list[dict[str, str]] | None = None,
        style_params: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]:
        import httpx  # 局部import，避免 Mock 场景下的强依赖

        messages = (history or []) + [{"role": "user", "content": prompt}]
        payload = {
            "model": settings.llm_model,
            "messages": messages,
            "stream": True,
            # style_params 可映射为 temperature / top_p 等采样参数，视具体API文档调整。
            **(style_params or {}),
        }
        headers = {
            "Authorization": f"Bearer {settings.llm_api_key}",  # 生产环境请替换为真实Key
            "Content-Type": "application/json",
        }
        url = f"{settings.llm_api_base}/chat/completions"

        async with httpx.AsyncClient(timeout=60) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as resp:
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line.removeprefix("data:").strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        delta = chunk["choices"][0]["delta"].get("content", "")
                    except (KeyError, IndexError, json.JSONDecodeError):
                        continue
                    if delta:
                        yield delta


def get_llm_service() -> LLMService:
    """根据配置返回当前启用的 LLM 服务实现."""
    if settings.llm_provider == "deepseek":
        return DeepSeekLLMService()
    # 默认使用 Mock 实现，方便本地无密钥跑通；生产环境请在配置中切换 llm_provider。
    return MockLLMService()
