"""营销视频生成任务表 ORM 模型，对齐 database/schema.sql 中的 video_generation_tasks 表。

视频生成接入的是真实的闭源商用视频生成API（可灵 / 即梦AI视频版 / Vidu 等），当前阶段无法真实
调用，先搭建完整的任务队列脚手架 + Mock 实现（见 app/services/video_service.py），等用户申请到
真实密钥后，只需切换 settings.video_generation_provider 并补齐密钥即可切换到真实服务，不需要
改动本模型与状态机代码。
"""
from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK, BigIntType


class VideoGenerationTask(Base, TimestampMixin):
    """营销视频生成任务（异步任务队列的任务记录）。

    source_type 取值：url（素材链接）/ image（图片地址）/ text（纯文案）。
    status 状态机（参考 app/services/credit_service.py 中 CreditFreeze 的状态机设计思路，
    核心迁移逻辑统一收口在 app/services/video_task_service.py 的 VideoTaskService 里，
    路由层与后台任务都只调用该服务，不直接摆弄本模型的 status 字段）：
      pending    -> 任务已创建，尚未提交给第三方（或提交尚未返回）
      processing -> 已提交给第三方视频生成服务，对方正在生成中
      succeeded  -> 生成成功，video_url 已回填
      failed     -> 生成失败或提交异常，error_message 已回填

    credit_freeze_id 字段说明：
    关联 app/models/credit.py 中 CreditFreeze.id（积分预扣冻结记录），但这里故意只用普通
    BigInteger 字段表达"概念关联"，不在 ORM/数据库层面加真正的外键约束——积分模块与视频生成
    模块分属不同业务域，现在就加硬外键约束会让两个模块在表结构层面过早强耦合（例如积分模块的
    表迁移/分库/重命名都会牵连到视频任务表）。应用层通过这个ID去调用 CreditService 完成
    settle_credits / release_credits，保持两个模块可以独立演进。
    """

    __tablename__ = "video_generation_tasks"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigIntType, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)  # url / image / text
    source_ref: Mapped[str] = mapped_column(Text, nullable=False)  # 关联的URL / 图片地址 / 文案内容
    prompt: Mapped[str] = mapped_column(Text, nullable=False)  # 最终用于调用视频生成API的提示词
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False, index=True)
    video_url: Mapped[str | None] = mapped_column(String(512), nullable=True)  # 生成结果，初始为空

    # 第三方（或Mock）视频生成服务返回的任务ID，poll_task_status 轮询时依赖它。
    # 不在最初的字段清单里，但提交后必须保存下来才能后续轮询，因此作为任务状态机的必要补充字段。
    external_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    # 关联积分预扣冻结记录ID，不加数据库外键约束，详见类 docstring 的说明
    credit_freeze_id: Mapped[int | None] = mapped_column(BigIntType, nullable=True, index=True)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
