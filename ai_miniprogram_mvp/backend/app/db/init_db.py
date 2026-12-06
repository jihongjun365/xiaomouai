"""预览模式数据库初始化：建表 + 插入种子数据。

仅供 PREVIEW_MODE=true 时使用，两种触发方式：
1. `app/main.py` 的 lifespan 会在应用启动时自动调用 `init_preview_db()`；
2. 也可以独立运行建表+播种，不依赖 FastAPI 进程启动：

   ```bash
   PREVIEW_MODE=true DATABASE_URL=sqlite+aiosqlite:///./preview.db python -m app.db.init_db
   ```

该模块只在 PREVIEW_MODE=true 时被调用，PREVIEW_MODE=false（默认/生产）时完全不会
执行，不影响生产环境使用 Alembic 迁移建表的方式。

!!! 严禁在生产环境使用 create_all() 自动建表，生产环境必须使用 Alembic 迁移 !!!
"""
import asyncio
import logging

from app.core.config import settings
from app.db.seed_data import seed_skills_if_empty, seed_super_admin_if_empty
from app.db.session import AsyncSessionLocal, engine
from app.models.base import Base

logger = logging.getLogger(__name__)


async def init_preview_db() -> None:
    """自动 create_all() 建表 + 插入种子数据，仅用于本地预览。

    - 建表使用 `Base.metadata.create_all`，在表已存在时是安全的幂等操作（不会清空数据）。
    - 种子数据通过 `seed_skills_if_empty` 插入，技能表非空时会自动跳过，避免重复插入。
    """
    if not settings.preview_mode:
        # 双重保险：即使被误调用，生产模式下也绝不自动建表/插入数据。
        logger.warning("PREVIEW_MODE 未开启，跳过自动建表与种子数据初始化。")
        return

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        inserted = await seed_skills_if_empty(db)
        if inserted:
            logger.info("[预览模式] 已插入 %d 条技能种子数据", inserted)
        else:
            logger.info("[预览模式] 技能表已有数据，跳过种子数据插入")

        admin_created = await seed_super_admin_if_empty(db)
        if admin_created:
            logger.info(
                "[预览模式] 已创建初始管理员账号 username=admin，默认密码见 ADMIN_DEFAULT_PASSWORD "
                "配置项，首次登录后请立即修改密码"
            )
        else:
            logger.info("[预览模式] 管理员账号表已有数据，跳过初始账号创建")


if __name__ == "__main__":
    asyncio.run(init_preview_db())
