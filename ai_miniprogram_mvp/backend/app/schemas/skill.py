"""技能广场相关 Pydantic 模型."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SkillOut(BaseModel):
    """技能输出模型."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    author: str | None = None
    category: str
    output_type: str | None = None
    cover_image_url: str | None = None
    description: str | None
    popularity: int
    is_active: bool
    created_at: datetime


class SkillToggleResponse(BaseModel):
    """技能开关操作结果."""

    skill_id: int
    enabled: bool
