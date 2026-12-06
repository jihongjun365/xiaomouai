# AI内容创作微信小程序 - 后端服务骨架

基于 **FastAPI + SQLAlchemy 2.0(异步) + Pydantic v2 + Redis(redis.asyncio)** 构建的可运行项目骨架。
第三方依赖（微信接口、大模型接口、内容安全审核）均提供了可替换的 Mock 实现，本地无需任何真实密钥即可启动验证整体链路。

> ⚠️ **再次强调**：代码中所有标注了"MOCK"/"生产环境需替换"的实现，均不能直接上线，
> 上线前必须替换为真实的微信 AppSecret、真实大模型 API Key、真实内容安全审核接口。

## 目录结构

```
backend/
├── app/
│   ├── main.py                # FastAPI 应用入口（uvicorn app.main:app）
│   ├── core/
│   │   ├── config.py           # pydantic-settings 配置
│   │   ├── security.py         # JWT 签发/校验
│   │   ├── redis_client.py     # 共享 Redis 客户端
│   │   └── deps.py             # 通用依赖（当前用户鉴权）
│   ├── db/
│   │   └── session.py          # 异步数据库引擎与会话
│   ├── models/                 # SQLAlchemy 2.0 ORM 模型
│   │   ├── base.py
│   │   ├── user.py
│   │   ├── skill.py            # Skill + UserSkill
│   │   ├── conversation.py
│   │   ├── message.py
│   │   ├── credit.py           # CreditFreeze + CreditLedger
│   │   ├── work.py
│   │   └── audit.py            # ContentAuditLog
│   ├── schemas/                # Pydantic v2 请求/响应模型
│   ├── services/                # 业务服务层
│   │   ├── wx_service.py        # 微信 code2session（Mock + 生产调用示例）
│   │   ├── llm_service.py       # LLM抽象 + MockLLMService + DeepSeekLLMService示例
│   │   ├── audit_service.py     # 内容审核抽象 + MockContentAuditService
│   │   └── credit_service.py    # 积分预扣/结算/释放核心逻辑
│   ├── api/                     # 路由
│   │   ├── auth.py
│   │   ├── conversations.py
│   │   ├── credits.py
│   │   ├── skills.py
│   │   ├── users.py
│   │   └── works.py
│   └── tasks/
│       └── credit_release_task.py  # 后台任务：扫描超时冻结并自动释放
├── requirements.txt
├── .env.example
├── docker-compose.yml           # 本地起 MySQL + Redis
└── README.md
```

## 本地启动步骤

1. **启动依赖服务（MySQL + Redis）**

   ```bash
   docker-compose up -d
   ```

2. **安装依赖**

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **配置环境变量**

   ```bash
   cp .env.example .env
   # 本地开发可以直接使用默认值（wx_app_id / llm_api_key 均保持占位值即走 Mock 分支）
   ```

4. **建表**（骨架未集成 Alembic，本地可用如下方式快速建表，生产环境请使用 Alembic 迁移）：

   ```bash
   python -c "
   import asyncio
   from app.db.session import engine
   from app.models import Base

   async def main():
       async with engine.begin() as conn:
           await conn.run_sync(Base.metadata.create_all)

   asyncio.run(main())
   "
   ```

5. **启动服务**

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

6. 访问 `http://localhost:8000/docs` 查看自动生成的 Swagger 接口文档。

## 接口说明

### 认证模块

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/wx-login` | 用小程序端 `wx.login` 的 code 换取 JWT，默认走 Mock 返回 openid，生产环境替换为真实 code2session 调用 |

其余所有接口均需在请求头携带 `Authorization: Bearer <access_token>`。

### AI对话创作台

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/conversations` | 创建新对话 |
| GET | `/api/conversations` | 分页获取历史会话列表 |
| POST | `/api/conversations/{id}/messages` | 发送消息，SSE 流式返回AI生成内容。请求体支持 `skill_id` / `style_params`。内部流程：输入审核 -> 积分预扣 -> LLM流式生成 -> 输出审核 -> 结算/释放积分 |

`MockLLMService` 默认按字符输出一段占位文本模拟流式效果；生产环境请实现 `LLMService` 子类对接 DeepSeek / 通义千问（`DeepSeekLLMService` 已给出示例，包含 SSE 流式解析逻辑）。

### 积分账本

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/credits/balance` | 查询当前积分余额 |
| GET | `/api/credits/ledger` | 分页查询积分流水 |

核心并发安全设计见 `app/services/credit_service.py`：
- `freeze_credits`：Redis 分布式锁（按 user_id 粒度） + 数据库事务 + `idempotency_key` 幂等，预扣积分。
- `settle_credits`：冻结记录标记为已结算，写入正式扣费流水。
- `release_credits`：冻结记录标记为已释放，返还余额，写入退款流水。
- `scan_and_release_timeout_freezes`：由 `app/tasks/credit_release_task.py` 的后台常驻循环定期调用，自动释放超时未结算的冻结记录（默认5分钟超时，60秒扫描一次，可在 `.env` 调整）。

### 技能广场

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/skills` | 技能检索，支持 `keyword` / `category` / `sort`(popularity\|created_at) / 分页 |
| POST | `/api/skills/{id}/toggle` | 开启/关闭技能。服务端在 Redis 锁 + 事务中校验已开启技能数量不超过10个（`MAX_ENABLED_SKILLS_PER_USER`），超限返回 `SKILL_LIMIT_EXCEEDED` |
| GET | `/api/skills/mine` | 我的已开启技能列表 |

### 内容安全审核

`app/services/audit_service.py` 提供 `ContentAuditService` 抽象与 `MockContentAuditService`（默认全部通过）。
在 `POST /api/conversations/{id}/messages` 中，用户输入与AI生成结果都会分别调用一次审核，结果写入 `content_audit_log` 表。
审核不通过时返回统一错误格式 `{"code": "CONTENT_REJECTED", "message": "..."}`。

生产环境必须接入微信小程序内容安全接口：
- 文本：`security.msgSecCheck`
- 图片：`security.mediaCheckAsync`（异步接口，需要配置 `wxa_media_check` 事件回调）

### 个人中心

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/users/me` | 当前用户信息 |
| GET | `/api/works` | 我的作品列表，分页，支持按 `type` 筛选 |
| DELETE | `/api/works/{id}` | 软删除作品 |

## 生产环境替换清单（重要）

搜索代码中的中文注释 "生产环境" / "MOCK" 可以定位到所有需要替换的位置，主要包括：

1. `app/core/config.py`：`jwt_secret_key` / `wx_app_id` / `wx_app_secret` / `llm_api_key` 等，均需通过密钥管理系统注入，不能硬编码。
2. `app/services/wx_service.py`：`code2session` 的 Mock 分支，生产环境需要配置真实 `wx_app_id`/`wx_app_secret` 使其自动走真实调用分支。
3. `app/services/llm_service.py`：`MockLLMService` 需替换为真实的 `DeepSeekLLMService` / 通义千问实现（已给出 DeepSeek 示例代码与流式解析逻辑）。
4. `app/services/audit_service.py`：`MockContentAuditService` 必须替换为真实接入微信 `msgSecCheck` / `mediaCheckAsync` 的实现。
5. `app/tasks/credit_release_task.py`：简单 asyncio 循环仅作演示，生产环境建议使用 APScheduler / Celery beat，并加分布式锁防止多实例重复扫描。
6. `app/main.py` 中 CORS `allow_origins=["*"]` 需替换为小程序实际域名白名单。
