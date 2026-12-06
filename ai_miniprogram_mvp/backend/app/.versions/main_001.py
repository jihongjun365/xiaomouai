"""FastAPI 应用入口，通过 `uvicorn app.main:app` 启动."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, conversations, credits, skills, users, works
from app.core.config import settings
from app.tasks.credit_release_task import run_credit_release_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时拉起积分冻结释放后台任务，关闭时取消."""
    task = asyncio.create_task(run_credit_release_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境请替换为小程序实际允许访问的域名列表
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(credits.router)
app.include_router(skills.router)
app.include_router(users.router)
app.include_router(works.router)


@app.get("/healthz", tags=["系统"], summary="健康检查")
async def healthz() -> dict:
    """简单健康检查接口，供容器探活使用."""
    return {"status": "ok"}
