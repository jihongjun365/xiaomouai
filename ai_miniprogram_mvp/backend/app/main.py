"""FastAPI 应用入口，通过 `uvicorn app.main:app` 启动."""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.admin import routers as admin_routers
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from app.api import auth, conversations, credits, marketing, orders, skills, uploads, users, video_generation, works
from app.core.admin_auth import AdminAuthRequiredError
from app.core.config import settings
from app.tasks.credit_release_task import run_credit_release_loop
from app.tasks.order_timeout_task import run_order_timeout_loop
from app.tasks.video_task_poller import run_video_task_poll_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时拉起积分冻结释放后台任务，关闭时取消.

    PREVIEW_MODE=true 时，会先自动建表 + 插入种子数据（见 app/db/init_db.py），
    再启动后台任务，避免后台任务在表尚未创建时报错；PREVIEW_MODE=false（默认/
    生产）时下面这段 if 分支完全不会执行，行为与原来完全一致。
    """
    if settings.preview_mode:
        from app.db.init_db import init_preview_db

        await init_preview_db()
    credit_task = asyncio.create_task(run_credit_release_loop())
    order_task = asyncio.create_task(run_order_timeout_loop())
    video_poll_task = asyncio.create_task(run_video_task_poll_loop())
    try:
        yield
    finally:
        credit_task.cancel()
        order_task.cancel()
        video_poll_task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境请替换为小程序实际允许访问的域名列表
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 真实登录链路始终可用；预览模式下 auth 路由里另外两个演示账号接口才会实际生效
# （见 app/api/auth.py 顶部说明：非预览模式下它们直接返回 404，生产环境不会暴露）。
app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(credits.router)
app.include_router(marketing.router)
app.include_router(orders.router)
app.include_router(skills.router)
app.include_router(uploads.router)
app.include_router(users.router)
app.include_router(video_generation.router)
app.include_router(works.router)

# --- \u672c\u5730\u6587\u4ef6\u5b58\u50a8\u9759\u6001\u8d44\u6e90\u6302\u8f7d\uff08\u914d\u5408 app/services/file_storage_service.py \u7684 LocalFileStorageService\uff09\uff1a
# \u672c\u5730\u5f00\u53d1\u8054\u8c03\u65f6\uff0c\u4e0a\u4f20\u56fe\u7247\u8fd4\u56de\u7684 /uploads/xxx \u8def\u5f84\u9700\u8981\u901a\u8fc7\u8fd9\u4e2a\u9759\u6001\u8def\u7531\u624d\u80fd\u771f\u6b63\u88abHTTP\u8bbf\u95ee\u5230\u3002
# check_dir=False \u662f\u4e3a\u4e86\u907f\u514d\u5728 backend/uploads/ \u8fd8\u672a\u88ab\u521b\u5efa\u65f6\uff08\u8fdb\u7a0b\u542f\u52a8\u65f6\u8fd8\u6ca1\u4eba\u4e0a\u4f20\u8fc7\u56fe\u7247\uff09\u62a5\u9519\u3002
# \u751f\u4ea7\u73af\u5883\u5207\u6362\u4e3a\u771f\u5b9eOSS/COS\u540e\uff0c\u56fe\u7247\u7531\u5bf9\u8c61\u5b58\u50a8/CDN\u76f4\u63a5\u5bf9\u5916\u670d\u52a1\uff0c\u8fd9\u4e2a\u9759\u6001\u6302\u8f7d\u5c06\u4e0d\u518d\u88ab\u5b9e\u9645\u8bbf\u95ee\uff0c\u4fdd\u7559\u5728\u8fd9\u91cc\u4e0d\u5f71\u54cd\u751f\u4ea7\u884c\u4e3a\u3002
_uploads_dir = Path(__file__).resolve().parent.parent / "uploads"
app.mount("/uploads", StaticFiles(directory=str(_uploads_dir), check_dir=False), name="uploads")

# --- 运营管理后台（网页端，Jinja2渲染，与上面的小程序用户端API共用同一个FastAPI进程/同一套DB模型） ---
# 鉴权体系与上面的JWT完全独立，见 app/core/admin_auth.py 模块文档；路由本身都挂在 /admin 前缀下，
# 与 /api 下的小程序用户端接口在URL空间上也完全隔离，不会互相覆盖或误用。
for admin_router in admin_routers:
    app.include_router(admin_router)


@app.exception_handler(AdminAuthRequiredError)
async def _admin_auth_required_handler(request: Request, exc: AdminAuthRequiredError) -> RedirectResponse:
    """管理员未登录/会话失效时统一跳转到登录页，而不是像普通API那样返回401 JSON。

    这样 `require_admin` 保护的每个页面路由都不需要各自处理"未登录怎么办"，
    直接 `Depends(require_admin)` 即可，异常由这里统一兜底转换成跳转。
    """
    return RedirectResponse(url="/admin/login", status_code=303)


@app.get("/healthz", tags=["系统"], summary="健康检查")
async def healthz() -> dict:
    """简单健康检查接口，供容器探活使用."""
    return {"status": "ok"}
