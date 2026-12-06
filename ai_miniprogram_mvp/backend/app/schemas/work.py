"""作品（Work）相关 Pydantic 模型."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class WorkOut(BaseModel):
    """作品输出模型."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str | None
    content: str | None
    created_at: datetime
