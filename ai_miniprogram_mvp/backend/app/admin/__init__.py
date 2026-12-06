"""运营管理后台（网页端）.

用 FastAPI + Jinja2 模板服务端渲染网页，不引入 Vue/React 等前端框架；与现有小程序用户端
API 服务跑在同一个项目、同一个进程里，共享同一套 SQLAlchemy 数据库模型（`app/models/`），
但鉴权体系完全独立——详见 `app/core/admin_auth.py` 模块文档。

本包按业务域拆分路由文件（风格对齐 `app/api/` 下一个文件一个业务域的组织方式）：
- `auth.py`        登录 / 登出
- `dashboard.py`   概览仪表盘
- `users.py`       用户列表 / 详情（含积分流水）
- `skills.py`      技能管理（列表 / 新建 / 上下架）
- `orders.py`      订单列表 / 详情
- `audit_logs.py`  内容审核日志列表（重点展示拒绝记录，供人工复核）

所有页面路由都通过 `require_admin`（见 `app/core/admin_auth.py`）依赖保护；未登录访问会被
`AdminAuthRequiredError` 异常处理器（注册在 `app/main.py`）重定向到 `/admin/login`。
"""
from app.admin import audit_logs, auth, dashboard, orders, skills, users

routers = [
    auth.router,
    dashboard.router,
    users.router,
    skills.router,
    orders.router,
    audit_logs.router,
]

__all__ = ["routers"]
