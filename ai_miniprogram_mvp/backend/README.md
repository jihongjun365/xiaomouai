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
│   │   ├── admin.py           # AdminUser（运营管理后台账号，与小程序用户完全独立）
│   │   ├── skill.py            # Skill + UserSkill
│   │   ├── conversation.py
│   │   ├── message.py
│   │   ├── credit.py           # CreditFreeze + CreditLedger
│   │   ├── order.py            # Order（会员订阅/积分充值订单）
│   │   ├── work.py
│   │   └── audit.py            # ContentAuditLog
│   ├── schemas/                # Pydantic v2 请求/响应模型
│   ├── services/                # 业务服务层
│   │   ├── wx_service.py        # 微信 code2session（Mock + 生产调用示例）
│   │   ├── llm_service.py       # LLM抽象 + MockLLMService + DeepSeekLLMService示例
│   │   ├── audit_service.py     # 内容审核抽象 + MockContentAuditService
│   │   ├── credit_service.py    # 积分预扣/结算/释放核心逻辑 + grant_recharge_credits充值到账
│   │   └── payment_service.py   # 订单创建/微信支付统一下单签名/支付回调验签解密/超时关闭
│   ├── api/                     # 路由
│   │   ├── auth.py
│   │   ├── conversations.py
│   │   ├── credits.py
│   │   ├── skills.py
│   │   ├── users.py
│   │   ├── orders.py             # 支付订单：套餐列表/创建订单/查询订单/支付回调/我的订单
│   │   └── works.py
│   └── tasks/
│   ├── admin/                  # 运营管理后台（网页端，Jinja2渲染，与/api共用同一进程/同一套DB模型）
│   │   ├── auth.py            # 登录/登出
│   │   ├── dashboard.py        # 概览仪表盘
│   │   ├── users.py            # 用户列表/详情（含积分流水）
│   │   ├── skills.py           # 技能管理（列表/新建/上下架）
│   │   ├── orders.py           # 订单列表/详情
│   │   ├── audit_logs.py       # 内容审核日志（重点展示拒绝记录）
│   │   ├── templating.py / pagination.py
│   │   └── templates/          # Jinja2 HTML模板
│       └── credit_release_task.py  # 后台任务：扫描超时冻结并自动释放
│       └── order_timeout_task.py   # 后台任务：扫描超时未支付订单并自动关闭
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

### 支付订单模块

会员购买（月卡/季卡/年卡）与微信支付小程序下单的完整接口链路，套餐配置见 `app/core/plans.py`，
核心业务逻辑见 `app/services/payment_service.py`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/plans` | 会员套餐列表（月卡/季卡/年卡：名称、价格、赠送积分），无需登录 |
| POST | `/api/orders` | 创建订单（body: `{"plan_id": 1}`），返回订单信息 + 微信支付参数（`pay_params` 五个字段，供 `uni.requestPayment` 使用） |
| GET | `/api/orders/{id}` | 查询订单状态，前端支付完成后可轮询该接口确认 `status` 是否已变为 `paid` |
| GET | `/api/orders` | 我的订单列表，分页 |
| POST | `/api/pay/notify` | 微信支付回调通知地址，**由微信支付服务器直接调用，不走 JWT 鉴权**，自己做回调签名校验 |
| POST | `/api/orders/{id}/mock-pay` | 【仅 `PREVIEW_MODE=true` 可用】模拟支付成功，跳过真实微信支付，直接让订单变为 `paid` 并发放积分；生产环境该接口返回 404 |

订单状态机：`pending`（待支付）→ `paid`（已支付）/ `closed`（超时未支付自动关闭）；`refunded`
（已退款）预留给后续退款功能，当前范围未实现退款接口。超时关闭由 `app/tasks/order_timeout_task.py`
的后台常驻循环定期调用 `scan_and_close_timeout_orders`（默认30分钟超时，60秒扫描一次，可在 `.env`
调整），写法与 `credit_release_task.py` 一致。

**幂等 / 并发安全设计**（与 `credit_service.py` 的 `freeze_credits`/`settle_credits`/`release_credits`
同一套思路）：支付回调处理使用「Redis 分布式锁（按 order_id 粒度）+ 数据库行锁(`with_for_update()`)
+ 订单状态机（`pending`/`closed` → `paid` 单向迁移）」三重保护；拿到锁后重新读一次订单，如果已经是
`paid` 就直接返回不重复处理——这正是为了应对微信支付回调的重试机制（同一笔支付可能通知多次）。真正
的"加积分 + 写流水"动作委托给 `CreditService.grant_recharge_credits`（新增方法，内部走与
`release_credits` 相同的 user 行锁 + Redis 锁 + 事务提交模式），写入一条 `type="recharge"` 的
`CreditLedger` 流水。

**密码学实现**：微信支付 APIv3 要求的 RSA-SHA256（PKCS#1 v1.5）请求签名/小程序支付参数签名，以及
AES-256-GCM 回调报文解密，均使用 `cryptography` 库在 `payment_service.py` 中真实实现（`sign_rsa_sha256`
/ `verify_rsa_sha256` / `aes_256_gcm_encrypt` / `aes_256_gcm_decrypt`），不是示例/伪代码；这部分算法
逻辑不依赖具体商户密钥，已用临时生成的密钥对/随机密钥做过自测验证（签名后能正确验签、加密后能正确
解密还原原文，篡改/错误密钥会被拒绝）。

#### 微信支付真实接入所需材料清单

生产环境上线前，需要在**微信支付商户平台**完成以下操作并把对应材料通过密钥管理系统（而不是写进代码
或 `.env` 提交到版本库）注入给 `app/core/config.py` 里新增的 `wx_pay_*` 配置项：

1. **申请商户号**：在微信支付官方的「微信支付商户平台」完成商户入驻/注册，获得 `mchid`（对应
   `wx_pay_mch_id`）。入驻前需要已有认证的微信公众平台/小程序账号（对应 `wx_app_id`）。
2. **申请 API 证书**：登录微信支付商户平台，进入「账户中心 -> API安全」，申请 API 证书，下载得到
   商户私钥文件 `apiclient_key.pem`（对应 `wx_pay_mch_private_key_path`，文件本身绝不能入库）以及
   证书序列号（对应 `wx_pay_mch_cert_serial_no`）。
3. **设置 APIv3 密钥**：同样在商户平台「账户中心 -> API安全」里设置 32 字节的 APIv3 密钥（对应
   `wx_pay_api_v3_key`），用于解密支付回调报文；该密钥只在设置时显示一次，遗失需要重新设置。
4. **下载微信支付平台证书**：使用微信支付官方提供的「平台证书下载工具」获取平台证书（对应
   `wx_pay_platform_cert_path`），用于校验支付回调签名的真实性；平台证书会定期轮换，需要建立
   更新机制（下载工具本身支持自动轮换检测）。
5. **配置回调地址**：`wx_pay_notify_url` 必须是公网可访问的 HTTPS 地址（与小程序的合法域名配置
   类似，需要域名备案/证书齐全），在统一下单请求参数里传给微信支付。

以上材料没有一项可以在没有真实商户资质的情况下伪造或绕过，这也是为什么本模块把它们都设计成
`settings` 里的占位配置项——代码逻辑（签名/加解密算法、下单参数组装、回调处理流程）在没有真实材料
时就已经是完整且正确的，只是网络调用本身在没有真实商户号之前必然会被微信支付服务器拒绝。

#### PREVIEW_MODE 下如何测通完整链路（不需要真实微信支付）

`PREVIEW_MODE=true` 时：
- `POST /api/orders` 返回的 `pay_params` 是明显不可用的占位值（`preview_mode: true`），**不会**
  真的调用微信支付统一下单接口（没有真实商户号/私钥，调用也必定失败，所以直接跳过，见
  `PaymentService._build_preview_pay_params`）；
- 前端 `pages/recharge/index.vue` 看到 `preview_mode: true` 后，会跳过 `uni.requestPayment`，
  改为直接调用 `POST /api/orders/{id}/mock-pay`；
- 该接口直接复用与真实支付回调相同的"订单置为paid + 积分到账"内部逻辑（`_mark_order_paid_and_grant_credits`），
  只是用一个假的 `transaction_id` 代替真实微信支付交易号，因此可以在完全没有微信支付账号的情况下，
  完整测通"创建订单 -> 支付成功 -> 积分到账"这条链路，验证业务逻辑而非微信支付本身。

!!! `mock-pay` 接口和 `_build_preview_pay_params` 占位路径仅应在 `PREVIEW_MODE=true` 时存在。
生产部署前必须确认 `PREVIEW_MODE` 为 `false`（默认值），此时 `mock-pay` 接口对任何请求都返回 404，
不会成为资金安全漏洞；但仍建议在正式生产分支/镜像构建时考虑彻底移除该路由，作为纵深防御的一层。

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

## 运营管理后台

`app/admin/` 下是一个给运营/客服用的网页管理后台：**FastAPI + Jinja2 服务端渲染网页**，
不引入 Vue/React 等前端框架；与上面的小程序用户端 API 跑在**同一个项目、同一个进程**里
（`app/main.py` 里用 `app.include_router` 把 `/admin/*` 和 `/api/*` 的路由挂在同一个
`FastAPI()` 实例上），共享同一套 SQLAlchemy 数据库模型（`app/models/`），但使用完全独立
的一套管理员账号体系和鉴权方式——详见下方「鉴权与安全设计」。

### 如何访问（本地预览模式）

按上面「快速预览模式」的步骤启动服务（`PREVIEW_MODE=true` + SQLite）后：

1. 浏览器打开 `http://127.0.0.1:8000/admin/login`；
2. 用默认账号登录：
   - 用户名：`admin`
   - 密码：配置项 `ADMIN_DEFAULT_PASSWORD` 的值，默认是 `admin123456`
     （这个账号由 `app/db/seed_data.py` 的 `seed_super_admin_if_empty` 在
     `PREVIEW_MODE=true` 首次启动、`admin_users` 表为空时自动创建一次，密码落库前已经过
     bcrypt 哈希，数据库里不会出现明文）；
3. 登录成功会跳转到 `http://127.0.0.1:8000/admin/dashboard`。

> ⚠️ **首次登录后必须修改密码**：默认密码写在本README和 `.env.example` 里，任何看到这份
> 代码库的人都知道它，在真正联网可访问的环境下继续用它等于不设防。当前版本还没有"在后台页面
> 里改密码"的界面（这超出本次需求范围），生产环境请通过直接操作数据库 /
> 独立运维脚本调用 `app/core/admin_auth.hash_password` 生成新哈希并更新
> `admin_users.password_hash` 字段来改密码；后续可以补一个"修改密码"页面。

### 页面功能说明

| 页面 | 路径 | 功能 |
|---|---|---|
| 登录 | `GET/POST /admin/login` | 表单登录，用户名密码错误统一提示"用户名或密码错误"（不暴露账号是否存在） |
| 登出 | `POST /admin/logout` | 清除会话Cookie并跳回登录页 |
| 概览仪表盘 | `GET /admin/dashboard` | 核心指标卡片：用户总数、今日新增用户、今日对话数、今日积分消耗总量、待复核的内容审核拒绝记录数、今日订单数与金额 |
| 用户列表 | `GET /admin/users` | 分页，支持按昵称/openid搜索 |
| 用户详情 | `GET /admin/users/{id}` | 展示积分余额 + 最近20条积分流水 |
| 技能管理 | `GET /admin/skills`、`POST /admin/skills/create`、`POST /admin/skills/{id}/toggle-status` | 列表、新建、上下架，复用小程序端同一个 `Skill` 模型，下架后小程序技能广场检索不会再返回它 |
| 订单列表 | `GET /admin/orders` | 分页，按状态（pending/paid/closed/refunded）筛选 |
| 订单详情 | `GET /admin/orders/{id}` | 单条订单完整信息 |
| 审核日志 | `GET /admin/audit-logs` | 分页，按 `direction`(input/output) / `audit_result`(pass/reject/review) 筛选，被拒绝记录在列表里用红色高亮，方便人工复核 |

列表页统一用简单的 query string 分页（`?page=N&...`，保留当前筛选条件），没有引入复杂的分页组件。

### 鉴权与安全设计

- **与小程序用户端鉴权完全隔离**：普通用户走 `Authorization: Bearer <JWT>`（`app/core/security.py`
  + `app/core/deps.py`）；管理员走网页表单登录 + 服务端签发的会话Cookie（`app/core/admin_auth.py`）。
  两套凭证用不同密钥、不同载荷结构、不同传输方式，任何一方的凭证都不可能被当成另一方使用。
- **会话机制选型**：没有用 `SessionMiddleware`+itsdangerous，而是用标准库 `hmac`+`hashlib.sha256`
  自行实现了"HMAC签名Cookie"（选型理由、代价、与itsdangerous的异同，完整写在
  `app/core/admin_auth.py` 模块文档里，这里不重复）。所有受保护页面统一用
  `Depends(require_admin)`，未登录/会话过期会被全局异常处理器重定向到登录页。
- **密码哈希**：`passlib` 的 `CryptContext(schemes=["bcrypt"])`，密码任何时候只以
  `password_hash` 形式存库，绝不会以明文出现在数据库、日志或代码里。
- **Cookie安全属性**：登录成功设置的会话Cookie带 `httponly`（禁止JS读取，防XSS窃取）、
  `samesite=lax`（防CSRF）、`secure`（`ENV=production` 时自动开启，仅HTTPS下才发送；
  也可以用 `ADMIN_COOKIE_FORCE_SECURE=true` 显式强制开启），`path=/admin` 把作用范围
  限制在管理后台路径下。
- **初始管理员账号**：仅在 `PREVIEW_MODE=true`（与技能种子数据同一条路径）时自动创建，
  生产环境**不会**自动创建这个默认账号——详见 `app/db/seed_data.py` 的
  `seed_super_admin_if_empty` 函数注释；生产环境首个管理员账号应该用独立的一次性运维脚本/
  数据库迁移创建，并现场生成随机密码，不要依赖本函数。

> ⚠️ **生产环境部署前必须做的事**：
> 1. `ADMIN_SESSION_SECRET_KEY` 必须替换成随机生成的高强度密钥（例如 `openssl rand -hex 32`），
>    与 `JWT_SECRET_KEY` 是两把不同的密钥，都不能用默认值，都要通过密钥管理系统注入。
> 2. 不要依赖 `seed_super_admin_if_empty` 在生产库里创建管理员账号（它只在 `PREVIEW_MODE=true`
>    时执行），用独立运维脚本创建，并立即用一个强随机密码登录后再视需要修改。
> 3. **管理后台不受小程序审核覆盖，但同样是重要的安全面**：强烈建议给 `/admin` 这个路径/这个
>    域名额外做一层网络层访问限制（例如只在内网/VPN可达、或配置IP白名单、或放在只有运维能访问
>    的反向代理规则后面），不要让它和小程序用户端API一样直接暴露在公网任意IP可访问——哪怕登录
>    本身是安全的，公网上长期暴露一个管理后台登录入口本身就会增加被扫描、被撞库的风险。

## 生产环境替换清单（重要）

搜索代码中的中文注释 "生产环境" / "MOCK" 可以定位到所有需要替换的位置，主要包括：

1. `app/core/config.py`：`jwt_secret_key` / `wx_app_id` / `wx_app_secret` / `llm_api_key` 等，均需通过密钥管理系统注入，不能硬编码。
2. `app/services/wx_service.py`：`code2session` 的 Mock 分支，生产环境需要配置真实 `wx_app_id`/`wx_app_secret` 使其自动走真实调用分支。
3. `app/services/llm_service.py`：`MockLLMService` 需替换为真实的 `DeepSeekLLMService` / 通义千问实现（已给出 DeepSeek 示例代码与流式解析逻辑）。
4. `app/services/audit_service.py`：`MockContentAuditService` 必须替换为真实接入微信 `msgSecCheck` / `mediaCheckAsync` 的实现。
5. `app/tasks/credit_release_task.py`：简单 asyncio 循环仅作演示，生产环境建议使用 APScheduler / Celery beat，并加分布式锁防止多实例重复扫描。
6. `app/main.py` 中 CORS `allow_origins=["*"]` 需替换为小程序实际域名白名单。
7. `app/core/config.py`：`wx_pay_mch_id` / `wx_pay_mch_private_key_path` / `wx_pay_mch_cert_serial_no` /
   `wx_pay_api_v3_key` / `wx_pay_platform_cert_path` / `wx_pay_notify_url` 均需替换为真实微信支付材料，
   获取方式见「支付订单模块 -> 微信支付真实接入所需材料清单」。
8. `app/api/orders.py`：`POST /api/orders/{id}/mock-pay` 仅应在 `PREVIEW_MODE=true` 时存在，生产部署
   前务必确认 `PREVIEW_MODE=false`（默认值），有条件的话建议在生产构建中直接移除该路由代码。
9. `app/tasks/order_timeout_task.py`：与第5点同理，简单 asyncio 循环仅作演示，生产环境建议换成
   APScheduler / Celery beat + 分布式锁。
10. `app/core/config.py`：`admin_session_secret_key` / `admin_default_password` 必须替换
    （前者改成随机高强度密钥，后者在生产环境改用独立运维脚本创建管理员账号并现场生成随机密码，
    不使用这个默认值），详见「运营管理后台 -> 鉴权与安全设计」一节。

## 快速预览模式（无需Docker/MySQL/Redis/微信账号）

> 本节介绍的 `PREVIEW_MODE` 是一个**独立的预览开关**，只用于让你在自己电脑上几十秒内
> 跑起来看界面和基本交互效果（演示/预览用途）。它完全不会改动上面"本地启动步骤"描述的
> 生产向代码路径：`PREVIEW_MODE` 为 `false` 或未设置时（默认），所有新增逻辑都不会执行，
> 行为与改动前完全一致。

### 1. 这个模式做了什么

| 原来需要 | 预览模式下替换为 |
|---|---|
| 真实 MySQL | 本地 SQLite 文件（`aiosqlite` 驱动），启动时自动建表 |
| 真实 Redis（分布式锁） | 进程内内存锁实现（`app/core/fake_redis.py`），业务代码调用方式不变 |
| 真实微信 `code2session` | 用传入的 `code` 做确定性哈希生成假 `openid`（同一个 code 每次都得到同一个 openid） |
| 空的技能广场 | 启动时自动插入 6 条不同分类的演示技能数据（见 `app/db/seed_data.py`） |

建表方式使用 `Base.metadata.create_all()`，**仅在 `PREVIEW_MODE=true` 时才会被调用**
（见 `app/db/init_db.py` / `app/main.py` 的 `lifespan`），生产环境依然必须使用 Alembic 迁移。

### 2. 三步启动

```bash
cd artifacts/ai_miniprogram_mvp/backend
python -m venv .venv && source .venv/bin/activate   # Windows 用 .venv\Scripts\activate
pip install -r requirements.txt                      # 会额外装上 aiosqlite，不影响生产驱动

# 设置预览模式开关 + 本地 SQLite 数据库文件（任选一种方式）：
export PREVIEW_MODE=true
export DATABASE_URL=sqlite+aiosqlite:///./preview.db
# 或者直接写到 .env 文件里：
# echo "PREVIEW_MODE=true" >> .env
# echo "DATABASE_URL=sqlite+aiosqlite:///./preview.db" >> .env

uvicorn app.main:app --reload --port 8000
```

看到类似下面的日志即表示启动成功，并且已经自动建表 + 插入了种子数据：

```
INFO:app.db.init_db:[预览模式] 已插入 6 条技能种子数据
INFO:     Application startup complete.
```

（也可以不启动 uvicorn，单独跑一次建表+播种：`python -m app.db.init_db`。）

### 3. 验证后端确实在正常工作

**方式一：浏览器打开 Swagger UI**：访问 `http://127.0.0.1:8000/docs`，可以直接在页面上展开
`POST /api/auth/wx-login`、`POST /api/conversations`、`GET /api/skills` 等接口点击"Try it out"
发请求，不需要写任何代码。

**方式二：命令行 curl**，完整走一遍"登录 -> 创建对话 -> 发消息"的核心链路：

```bash
# 1) 登录（预览模式下任意字符串都能作为 code，同一个 code 每次都换到同一个 openid/用户）
curl -s -X POST http://127.0.0.1:8000/api/auth/wx-login \
  -H "Content-Type: application/json" \
  -d '{"code": "any_test_code_123"}'
# 返回类似：{"access_token":"eyJ...","token_type":"bearer","user_id":1,"is_new_user":true}

# 2) 用上一步拿到的 access_token 创建一个新对话（把 <TOKEN> 换成真实返回值）
curl -s -X POST http://127.0.0.1:8000/api/conversations \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"title": "我的第一次预览对话", "skill_id": 1}'
# 返回类似：{"id":1,"title":"我的第一次预览对话","skill_id":1,"status":1,"created_at":"...","updated_at":"..."}

# 3) 用上一步拿到的对话 id 发一条消息（SSE 流式返回 Mock AI 的占位文本）
curl -s -N -X POST http://127.0.0.1:8000/api/conversations/1/messages \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"content": "帮我写一条小红书种草文案", "skill_id": 1}'
# 会收到一串 data: {"delta": "..."} 事件，最后以 event: done 结束

# 4) 看看技能广场是不是已经有演示数据了
curl -s http://127.0.0.1:8000/api/skills
```

### 4. 重要限制说明（请务必阅读）

- **仅用于本地快速预览交互逻辑**，不代表真实生产表现：
  - LLM 仍是 `MockLLMService`（按字符输出占位文本），不是真实大模型生成效果。
  - 内容安全审核仍是 `MockContentAuditService`（全部放行），不代表真实审核效果。
  - 微信登录是确定性假 openid，不会也不能对接真实微信用户。
- **数据不持久化保证**：预览用的是本地 SQLite 文件（如 `preview.db`），随时可以直接删除
  该文件重新开始（等价于清空所有数据），不要把它当作可靠的数据存储。
- **绝不能用于生产环境**：`PREVIEW_MODE=true` 只应出现在你自己电脑上的 `.env` 或临时环境变量里，
  严禁在生产部署中设置该变量。
- 积分预扣的分布式锁（`with_for_update()` 行级锁）在 SQLite 下会被静默忽略（SQLite 不支持
  行级锁），这在预览场景（单进程、通常也是单用户点击）下是安全的；生产环境仍然依赖真实
  MySQL + Redis 锁做并发控制，不受此预览分支影响。
