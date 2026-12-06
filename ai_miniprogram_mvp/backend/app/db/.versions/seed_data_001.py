"""预览模式种子数据：技能广场演示数据。

仅在 PREVIEW_MODE=true 时由 `app/db/init_db.py` 的 `init_preview_db()` 自动调用
（该函数又在 `app/main.py` 的 lifespan 中、以及可独立运行的
`python -m app.db.init_db` 脚本中被调用），保证本地预览时「技能广场」页面
不是空的。PREVIEW_MODE=false（默认）时本模块不会被执行。
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.skill import Skill

# 6 条覆盖不同分类、标题/描述均为可读中文的演示技能数据。
SKILL_SEED_DATA: list[dict] = [
    {
        "name": "小红书种草文案",
        "category": "社交种草",
        "description": "根据商品卖点与目标人群画像，生成带emoji、口语化、高转化的小红书种草笔记文案。",
        "prompt_template": "你是小红书爆款文案专家，请根据以下商品/体验信息，生成一篇种草笔记（含标题与正文）：{user_input}",
        "popularity": 980,
    },
    {
        "name": "朋友圈海报文案",
        "category": "营销文案",
        "description": "为商家活动、促销海报生成简短有力、适合朋友圈传播与配图使用的营销文案。",
        "prompt_template": "你是朋友圈营销文案专家，请根据以下活动信息，生成一条适合刷屏转发的文案：{user_input}",
        "popularity": 860,
    },
    {
        "name": "短视频口播脚本",
        "category": "短视频",
        "description": "围绕一个选题生成适合15-60秒短视频的口播脚本，包含开头钩子、正文内容与结尾互动引导。",
        "prompt_template": "你是短视频编导，请根据以下选题，生成一段适合口播的短视频脚本：{user_input}",
        "popularity": 790,
    },
    {
        "name": "电商详情页卖点文案",
        "category": "电商",
        "description": "将产品参数、功能点转化为打动消费者的卖点描述，适合电商详情页或主图文案使用。",
        "prompt_template": "你是电商文案专家，请根据以下产品参数，提炼3-5条打动人心的卖点文案：{user_input}",
        "popularity": 710,
    },
    {
        "name": "公众号爆款标题",
        "category": "新媒体",
        "description": "根据文章主题生成多个具有点击欲望的公众号标题候选，覆盖悬念、数字、情绪共鸣等套路。",
        "prompt_template": "你是新媒体标题策划专家，请根据以下文章主题，生成5个候选标题：{user_input}",
        "popularity": 650,
    },
    {
        "name": "求职自我介绍润色",
        "category": "职场",
        "description": "将用户的自我介绍草稿润色为简洁、突出亮点、适合面试场景使用的表达。",
        "prompt_template": "你是职业生涯顾问，请帮我润色以下自我介绍草稿，使其更简洁、更有亮点：{user_input}",
        "popularity": 430,
    },
]


async def seed_skills_if_empty(db: AsyncSession) -> int:
    """若 skills 表当前为空，则插入演示种子数据；已有数据时跳过，避免重复插入。

    返回本次实际插入的条数（0 表示表中已有数据，未做任何改动）。
    """
    existing = await db.execute(select(Skill.id).limit(1))
    if existing.first() is not None:
        return 0

    db.add_all(Skill(**item) for item in SKILL_SEED_DATA)
    await db.commit()
    return len(SKILL_SEED_DATA)
