"""预览模式种子数据：技能广场演示数据。

仅在 PREVIEW_MODE=true 时由 `app/db/init_db.py` 的 `init_preview_db()` 自动调用
（该函数又在 `app/main.py` 的 lifespan 中、以及可独立运行的
`python -m app.db.init_db` 脚本中被调用），保证本地预览时「技能广场」页面
不是空的。PREVIEW_MODE=false（默认）时本模块不会被执行。
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.admin_auth import hash_password
from app.core.config import settings
from app.models.admin import AdminUser
from app.models.skill import Skill

# 6 条覆盖不同分类、标题/描述均为可读中文的演示技能数据。
SKILL_SEED_DATA: list[dict] = [
    {
        "name": "小红书种草文案",
        "author": "JustAI官方",
        "category": "社交种草",
        "output_type": "图文",
        "description": "根据商品卖点与目标人群画像，生成带emoji、口语化、高转化的小红书种草笔记文案。",
        "prompt_template": "你是小红书爆款文案专家，请根据以下商品/体验信息，生成一篇种草笔记（含标题与正文）：{user_input}",
        "popularity": 980,
    },
    {
        "name": "朋友圈海报文案",
        "author": "JustAI官方",
        "category": "营销文案",
        "output_type": "图文",
        "description": "为商家活动、促销海报生成简短有力、适合朋友圈传播与配图使用的营销文案。",
        "prompt_template": "你是朋友圈营销文案专家，请根据以下活动信息，生成一条适合刷屏转发的文案：{user_input}",
        "popularity": 860,
    },
    {
        "name": "短视频口播脚本",
        "author": "JustAI官方",
        "category": "短视频",
        "output_type": "视频",
        "description": "围绕一个选题生成适合15-60秒短视频的口播脚本，包含开头钩子、正文内容与结尾互动引导。",
        "prompt_template": "你是短视频编导，请根据以下选题，生成一段适合口播的短视频脚本：{user_input}",
        "popularity": 790,
    },
    {
        "name": "电商详情页卖点文案",
        "author": "JustAI官方",
        "category": "电商",
        "output_type": "文章",
        "description": "将产品参数、功能点转化为打动消费者的卖点描述，适合电商详情页或主图文案使用。",
        "prompt_template": "你是电商文案专家，请根据以下产品参数，提炼3-5条打动人心的卖点文案：{user_input}",
        "popularity": 710,
    },
    {
        "name": "公众号爆款标题",
        "author": "JustAI官方",
        "category": "新媒体",
        "output_type": "文章",
        "description": "根据文章主题生成多个具有点击欲望的公众号标题候选，覆盖悬念、数字、情绪共鸣等套路。",
        "prompt_template": "你是新媒体标题策划专家，请根据以下文章主题，生成5个候选标题：{user_input}",
        "popularity": 650,
    },
    {
        "name": "求职自我介绍润色",
        "author": "JustAI官方",
        "category": "职场",
        "output_type": "文章",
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


async def seed_super_admin_if_empty(db: AsyncSession) -> bool:
    """若 `admin_users` 表为空，插入一个初始超级管理员账号（用户名固定为 `admin`）。

    密码从 `settings.admin_default_password` 读取，在插入前立即调用 `hash_password`
    做 bcrypt 哈希，数据库里任何时候都不会出现明文密码。

    仅在 `PREVIEW_MODE=true` 时由 `app/db/init_db.py` 的 `init_preview_db()` 调用，与
    技能种子数据走同一条"仅预览模式自动播种"的路径。生产环境首个管理员账号**不应**依赖
    本函数自动创建——否则生产数据库里会出现一个所有人都能在源码里看到的默认密码对应的
    哈希，即使密码本身是哈希存储的，这仍然是不可接受的安全风险。生产环境应该用独立的、
    一次性运维脚本或数据库迁移来创建首个管理员账号，并现场生成一个随机密码。

    返回 True 表示本次确实插入了初始账号，False 表示表中已有数据、未做任何改动。
    """
    existing = await db.execute(select(AdminUser.id).limit(1))
    if existing.first() is not None:
        return False

    admin = AdminUser(
        username="admin",
        password_hash=hash_password(settings.admin_default_password),
        role="super_admin",
        is_active=True,
    )
    db.add(admin)
    await db.commit()
    return True
