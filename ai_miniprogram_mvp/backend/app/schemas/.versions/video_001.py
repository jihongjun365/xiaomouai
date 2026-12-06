"""营销视频生成任务（VideoGenerationTask）相关 Pydantic 模型。"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class VideoGenerateRequest(BaseModel):
    """提交营销视频生成任务的请求体。"""

    source_type: str  # url / image / text
    source_ref: str  # 关联的URL / 图片地址 / 文案内容
    user_input: str  # 用户本次的创作需求描述
    style: str | None = None  # 可选的风格要求


class VideoTaskOut(BaseModel):
    """视频生成任务输出模型，供提交/查询/历史列表接口复用。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source_type: str
    source_ref: str
    prompt: str
    status: str
    video_url: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
