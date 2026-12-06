"""通用/共享 Pydantic 模型."""
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """通用分页响应包装."""

    items: list[T]
    total: int
    page: int
    page_size: int


class ErrorResponse(BaseModel):
    """统一错误响应格式."""

    code: str
    message: str
    detail: str | None = None
