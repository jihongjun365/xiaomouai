# AI 内容创作小程序 MVP — 三模块联调自检报告

检查范围：`database/schema.sql`、`backend/app/{models,api,schemas,services,tasks,core,db}`、`frontend/{api,store,pages,components,utils}`。
检查方法：对 schema.sql 全文、backend 全部 `models/*.py`、全部 `api/*.py`、全部 `schemas/*.py`、`services/credit_service.py`、`services/audit_service.py`、`tasks/credit_release_task.py`、`core/{config,deps}.py`、`db/session.py` 逐文件通读；frontend 全部 `api/*.ts`、`store/*.ts`、`utils/{request,sse}.ts` 及 `pages/`、`components/` 下全部页面逐文件通读；并用 `ripgrep -n` 核对具体行号。同时读取 `artifacts/PRD_revised.xlsx`（功能清单 20 项 + 排期表）作为"范围内/范围外"判定依据。

---

## 一、数据库 schema.sql ↔ 后端 SQLAlchemy models 一致性检查结果

**结论先说：后端没有照抄 schema.sql，而是独立设计了一套更简化的表结构（表名、字段名、字段集合均有系统性差异）。下表逐表列出差异，"一致"仅指字段语义等价，不代表字段名/约束完全相同。**

| # | 表（schema.sql → backend 表名） | 一致之处 | 差异点（具体位置） |
|---|---|---|---|
| 1 | `users` → `users` | 主键 `id`，`status` 字段语义一致 | ① 字段名不同：`open_id`/`union_id`（schema.sql:67-68）↔ `openid`/`unionid`（`backend/app/models/user.py:14-15`，无下划线）。所有前后端代码使用的都是 `openid`/`unionid`，内部一致，但与 DB 设计稿不一致。② **`digital_id` 字段（schema.sql:71，`NOT NULL` + `UNIQUE KEY uk_users_digital_id`，专为个人中心"数字ID一键复制"设计）在后端 `User` model 中完全缺失**；前端 `pages/profile/index.vue:7-9` 实际展示并复制的是自增主键 `userInfo.id`，而非设计中的独立展示ID，直接暴露自增主键用作对外可复制ID，与 schema 设计意图不符。③ `tenant_id`（schema.sql:69，多租户预留字段）在 backend 中未保留；因 B 端团队版本次不实现，可接受，但意味着后续要加多租户要改表。④ **`credit_balance` 字段（`user.py:18`）是后端新增的"缓存余额"列，schema.sql 设计说明第 24-26 行明确指出"本设计以 credit_ledger 流水表作为余额来源…不维护余额缓存字段"**——backend 实际做法与 schema.sql 的设计原则相反（见下方"业务逻辑"章节的连带说明）。 |
| 2 | `tenants` / `tenant_members` | — | backend 无对应 model（无 `Tenant`/`TenantMember` 类）。属于团队版（F-18，V2.0），本次范围外，见第四部分。 |
| 3 | `skills` → `skills` | `id`、`name`、`category`、`description`、`prompt_template`、`status`(用 `is_active`) 语义一致 | ① `author`（schema.sql:134）、**`output_type`（schema.sql:136，ENUM 图文/文章/PPT/图片/视频/网页，是技能卡片展示"产出类型标签"的核心字段）**、`cover_image_url`（schema.sql:138）在 `backend/app/models/skill.py:8-19`（`Skill` 类）中均缺失。前端 `frontend/components/SkillCard.vue` 及 `api/skill.ts:8-15` 的 `SkillOut` 接口同样没有这三个字段，即后端和前端就此"同步缺失"，但均偏离 schema.sql 设计，技能广场无法展示"产出内容类型"（PRD F-07 的筛选维度之一）。② `usage_count`（schema.sql:139，BIGINT 累计使用次数）在后端被重命名为 `popularity`（`skill.py:17`，Integer 类型），字段名和类型都变了；`idx_skills_status_usage (status, usage_count)` 复合索引在后端也不存在（`is_active`+`popularity` 无组合索引，排序查询 `skills.py:31` 走的是单列 `Skill.popularity.desc()`，在大数据量下缺少索引支撑）。 |
| 4 | `user_skills` → `user_skills` | `UNIQUE KEY(user_id, skill_id)` ↔ `UniqueConstraint("user_id","skill_id")`（`skill.py:24`）一致；`enabled` 字段一致 | `bound_at`（schema.sql:155）在后端被 `TimestampMixin` 的 `created_at` 替代（字段名不同，语义近似）；schema.sql 的 `idx_user_skills_user_enabled (user_id, enabled)` 复合索引在后端 model 中未定义（只有各自独立的 `index=True`），`skills.py:91-95` 里按 `user_id + enabled` 做 `COUNT(*)` 校验技能上限这一关键查询没有复合索引支撑。 |
| 5 | `skill_packs` / `skill_pack_items` | — | backend 无对应 model。对应 PRD F-09（技能包组合推荐，优先级 P2/V2.0），范围外，见第四部分。 |
| 6 | `templates`（灵感广场模板表） | — | backend 无对应 model，也没有任何 `api/templates.py` 或等价路由。对应 PRD F-10/F-11（灵感广场，P1/V1.1）。前端 `pages/inspiration/index.vue:9-11` 的注释也明确写着"当前后端未提供灵感广场相关接口"，前后端对此点认知一致，范围外，见第四部分。 |
| 7 | `conversations` → `conversations` | `id`、`user_id`、`title`、`skill_id`（nullable）、`created_at`/`updated_at` 一致 | backend 新增了 schema.sql 中不存在的 `status` 字段（`backend/app/models/conversation.py:17`，1=进行中/0=已结束），对应 Pydantic `ConversationOut.status`（`schemas/conversation.py`）及前端 `ConversationOut.status`（`frontend/api/conversation.ts`）三端一致，但这是后端自行扩展，schema.sql 未定义该列，若真的按 schema.sql 建表会缺列报错。 |
| 8 | `messages` → `messages` | `id`、`conversation_id`、`role`（ENUM user/assistant 对应 String） 一致 | ① **`content_type` ENUM('text','image')（schema.sql:248，专为"图文混合输出"PRD F-01/F-02 设计）在后端 `Message` model（`backend/app/models/message.py`）中完全不存在**，即数据库层面设计了多模态内容类型区分，但后端代码层面从未落地，所有消息一律当纯文本存，`content_type` 成为死字段。② 后端新增了 schema.sql 没有的 `user_id`（`message.py:15`）、`skill_id`（`message.py:18`）、`style_params`（JSON，`message.py:19`）、`tokens_used`（`message.py:20`）四个字段。 |
| 9 | `works` → `works` | `id`、`user_id`、`created_at` 一致 | ① **`type` 字段类型冲突：schema.sql:264 定义为 `ENUM('图片','文案','视频')`（中文字面量），而后端 `backend/app/models/work.py:15` 用自由字符串 `String(32)`，注释示例是英文 `# text / image / article ...`，`backend/app/api/works.py:19` 的查询参数示例也写的是 `text / image / article`，前端 `frontend/pages/works/index.vue:16-19` 使用的 tab 取值是 `''/'text'/'image'/'video'`。三端用的字面量集合（英文 text/image/video/article）与 schema.sql 定义的 ENUM 取值集合（中文 图片/文案/视频）完全不重叠。若后续真的按 schema.sql 建表（ENUM 列），后端当前写入的 'text'/'image'/'video' 会直接违反 ENUM 约束报错** —— 这是本次检查中最明确的一处"表结构名义对应、实际类型不兼容"问题。② `content_url`（schema.sql:265，VARCHAR(512)，设计为"文件URL或文本存储地址"）在后端被拆成了 `content`（Text，直存文本）+ 没有单独的 URL 字段，语义收窄为纯文本作品，图片/视频类作品实际无处存URL。③ `source_conversation_id`（schema.sql:266）在后端被重命名为 `conversation_id`（`work.py:18`），字段名不同。 |
| 10 | `credit_ledger` → `credit_ledgers` | `user_id`、`balance_after`、`created_at` 一致；表名从单数变复数 | ① **`idempotency_key`（schema.sql:290，`UNIQUE KEY uk_credit_ledger_idempotency_key`，schema.sql 设计说明第 44-45 行明确将其列为"任何资金/积分变动写操作都必须有唯一键兜底"的核心原则之一）在后端 `CreditLedger` model（`backend/app/models/credit.py:24-34`）中完全不存在**，即正式流水表没有幂等约束列。实际是否存在重复入账风险见第三部分业务逻辑分析（结论：有 freeze 状态机兜底，风险可控但偏离了 schema.sql 规定的硬约束方式）。② `status` ENUM('pending','settled','refunded')（schema.sql:291）在后端 `CreditLedger` 中不存在（状态信息改放在 `CreditFreeze.status` 上，`CreditLedger` 本身只增不改，没有自己的状态）。③ `tenant_id`（schema.sql:285）、`related_order_id`（schema.sql:289，及其二次 ALTER TABLE 外键）在后端均不存在，与团队版/支付功能范围外一致。④ `type` 字段取值集合不同：schema.sql:288 定义中文 ENUM `('预扣','结算','退款','签到','邀请奖励','购买')`，后端 `credit_service.py` 实际写入的是英文自由字符串 `"settle"`（`credit_service.py:131`）、`"release"`（`credit_service.py:166`），`credit.py` 注释里还提到 `recharge`——命名体系（中文枚举 vs 英文自由文本）完全不同，且后端从未写入"预扣"对应的流水（预扣只建 `CreditFreeze` 记录，不写 `CreditLedger`，而 schema.sql 设计说明第 15 行 ② 明确说预扣阶段"在 credit_freeze 插入一条 status=frozen 的冻结记录"，并未要求同时写 ledger，这点实际是一致的，特此说明不算差异）。 |
| 11 | `credit_freeze` → `credit_freezes` | `user_id`、`amount`、`idempotency_key`（UNIQUE）、`status` 语义一致 | **`expire_at`（schema.sql:314，`NOT NULL`，设计说明第 22 行描述的"由定时任务扫描 credit_freeze.expire_at 已过期的记录"的核心字段）在后端 `CreditFreeze` model（`backend/app/models/credit.py:8-20`）中不存在**。后端改为在扫描任务里用 `created_at + 全局配置 settings.credit_freeze_timeout_seconds` 动态计算超时（`backend/app/services/credit_service.py:187-190`），效果上可用，但是"每条记录各自的过期时间"退化成了"全局固定时长"，一旦运营需要对不同业务场景设置不同冻结时长（例如区分普通对话 vs 复杂生成任务），现有实现做不到，且 schema.sql 预留的 `idx_credit_freeze_status_expire (status, expire_at)` 索引（schema.sql:321）在后端也没有对应物，扫描查询 `credit_service.py:185-190` 是对 `(status, created_at)` 做范围查询，没有该索引支撑。另外后端新增了 `biz_ref` 字段（`credit.py:21`），schema.sql 无此列。 |
| 12 | `orders` | — | backend 无对应 model/路由。对应 PRD F-16（会员订阅支付，P1/V1.2），范围外，`frontend/pages/recharge/index.vue:22-25` 页面注释也明确声明"当前后端 README 未提供相关接口，仅做 UI 占位"，前后端认知一致，见第四部分。 |
| 13 | `invitations` | — | backend 无对应 model/路由。对应 PRD F-17（邀请裂变，P1/V1.2），范围外，见第四部分。 |
| 14 | `checkin_records` | — | backend 无对应 model/路由。对应 PRD F-15（签到/分享任务，P1/V1.1），范围外，见第四部分。 |
| 15 | `content_audit_log` → `content_audit_log`（表名唯一与 schema.sql 完全一致的一张表） | `id`、`user_id`、`content_type`、`content_ref`、`direction`、`reject_reason`、`created_at` 字段名与语义完全一致 | `audit_result` 取值范围不一致：schema.sql:… 定义 `ENUM('pass','reject')`（仅两值），而后端 `backend/app/services/audit_service.py:9` 的 `AuditResult.result` 注释写的是 `# pass / reject / review`（预留三值）。当前 `MockContentAuditService`（`audit_service.py:33-37`）只会返回 `"pass"`，所以暂未触发问题；但这是一处潜在的"接口预留值与 DB 约束不匹配"隐患，一旦接入真实审核服务返回 `review`（人工复核）状态，若按 schema.sql 建表会直接写入失败（ENUM 校验不过）。 |

### 小结（第一部分）
- **严重（高危）**：#9 `works.type` 的字面量集合（中文 ENUM vs 英文自由字符串）前后端一致但与 DB 设计完全不兼容，一旦按 schema.sql 实际建表会导致 100% 写入失败；#8 / #10 / #11 中 `content_type`、`idempotency_key`（ledger 侧）、`expire_at` 等 schema.sql 明确强调的"幂等/多模态关键字段"在后端被跳过或改为隐式逻辑。
- **中危**：#3 技能表 `output_type`/`usage_count`/`author`/`cover_image_url` 缺失导致技能广场缺少"产出类型"等展示维度；#1 `digital_id` 缺失导致个人中心直接暴露自增主键作对外ID；#15 `audit_result` 取值集合不匹配（当前未触发，是隐患）。
- **低危/设计选择，非缺陷**：表名单复数差异、`bound_at`→`created_at`、字段改名（`openid`/`unionid`、`conversation_id`等）等纯命名差异，只要前后端内部统一即不影响功能。

---

## 二、后端 API 响应结构 ↔ 前端 TypeScript 类型/调用一致性检查结果

| 接口 | 后端实际结构（文件:行） | 前端类型/调用（文件:行） | 结论 |
|---|---|---|---|
| `POST /api/auth/wx-login` | `WxLoginResponse{access_token, token_type, user_id, is_new_user}`（`backend/app/schemas/auth.py:12-17`，`backend/app/api/auth.py:29`） | `frontend/api/auth.ts:13-18` 定义的 `WxLoginResponse` 接口字段与后端逐字段一致；文件头注释（`auth.ts:4-9`）明确写出"后端实际返回…而不是 {token, user}"。 | **已核实：前端描述的"登录返回体修正"属实且已正确落地**，字段名、类型完全一致。 |
| `GET /api/users/me` | `UserOut{id, openid, nickname, avatar_url, credit_balance, created_at}`（`backend/app/schemas/user.py:9-17`） | `frontend/api/user.ts:8-15` 的 `UserOut` 接口字段逐一对应（`openid`、`avatar_url`、`credit_balance` 字段名拼写一致）。 | 一致，无问题。 |
| `POST /api/skills/{id}/toggle`（超限） | `HTTPException(400, detail={"code":"SKILL_LIMIT_EXCEEDED","message":...})`（`backend/app/api/skills.py:94-99`） | `frontend/api/skill.ts:40-44` 注释写明该结构，`frontend/utils/request.ts:60-77` 的 `parseErrorMessage` 对 `detail` 为对象的情况做了 `{code, message}` 解析；`frontend/pages/skills/index.vue:198-200` 按 `err.code === 'SKILL_LIMIT_EXCEEDED'` 判断。 | **已核实：前端描述的"技能超限错误体修正"属实且已正确落地**，不是简单的 `{error_code}`，而是统一走 `{detail:{code,message}}` 路径，三处代码互相印证。 |
| `POST /api/skills/{id}/toggle`（正常） | `SkillToggleResponse{skill_id, enabled}`（`backend/app/schemas/skill.py:20-24`） | `frontend/api/skill.ts:17-20` 字段一致。 | 一致。 |
| `GET /api/skills`（分页） | `Page[SkillOut]{items, total, page, page_size}`（`backend/app/schemas/common.py:9-15`） | `frontend/api/types.ts:6-10` 的通用 `Page<T>` 接口字段完全一致（均为 `items/total/page/page_size`，不是 `pageNum/pageSize/totalCount` 等变体）；`frontend/api/skill.ts/conversation.ts/credit.ts/work.ts` 均复用同一 `Page<T>`。 | 分页字段命名口径在前后端 4 个分页接口（skills、conversations、credits/ledger、works）上全部统一，未发现命名分裂。 |
| `GET /api/skills/mine` | 直接返回 `list[SkillOut]`（无分页包装，`backend/app/api/skills.py:44`） | `frontend/api/skill.ts:36` 的 `listMySkills(): Promise<SkillOut[]>` 返回类型为裸数组，未套用 `Page<T>`。 | 一致（接口注释 `skill.ts:35` 也特别注明"后端直接返回数组，非分页结构"），未发现误用。 |
| `POST /api/conversations/{id}/messages`（SSE） | 流式事件：增量 `data: {"delta": "..."}`；正常结束先 `data: {"done": true}` 再 `event: done\ndata: {}`；内容审核拒绝/生成异常：`data: {"error": "CONTENT_REJECTED"	 /	 "GENERATION_FAILED", "message": "..."}` 后跟 `event: done`（`backend/app/api/conversations.py:171-224`） | `frontend/utils/sse.ts` 的 `dispatchEvent`（182-204行附近）按 `evt.event === 'done'` 结束流，按 JSON 字段 `delta`/`error`/`message`/`done` 解析，`onError(code, message)` 回调签名与后端 `error`/`message` 字段一一对应；小程序分片与非分片两条路径（`sse.ts` 内 `#ifdef MP-WEIXIN` / `#ifndef`）都复用同一套 `parseSseBuffer`+`dispatchEvent` 逻辑。 | 字段命名（`delta`/`done`/`error`/`message`，以及 `event: done` 这个显式事件名）前后端完全对齐，是本次检查中实现质量较高的一处。**但发现一个未被该修正覆盖的小问题**：后端在生成成功时会连续发出两条终止信号——`data: {"done": true}`（`conversations.py:220`）和 `event: done`（`conversations.py:221`）；前端 `dispatchEvent` 对 `payload.done` 字段的处理是空操作（`sse.ts` 注释"这里不强制结束，真正的结束以 event: done 为准"），逻辑上没问题，但 `done:true` 这个字段事实上是后端的冗余/未被消费字段，建议后端移除或前端据此也触发一次 `onDone` 去重判断，避免维护者误以为它承载了额外信息。 |
| `POST /api/conversations` | `ConversationOut{id,title,skill_id,status,created_at,updated_at}`（`backend/app/schemas/conversation.py:14-24`） | `frontend/api/conversation.ts:16-23` 字段一致，包括后端自行新增、schema.sql 没有的 `status` 字段也被前端正确声明。 | 一致。 |
| `GET /api/credits/balance` | `BalanceOut{user_id, credit_balance}`（`backend/app/schemas/credit.py:8-11`） | `frontend/api/credit.ts:8-11` 一致。 | 一致。 |
| `GET /api/credits/ledger` | `Page[LedgerOut]`，`LedgerOut{id,amount,type,freeze_id,remark,balance_after,created_at}`（`backend/app/schemas/credit.py:14-25`） | `frontend/api/credit.ts:14-22` 字段逐一一致。 | 一致。 |
| `GET/DELETE /api/works` | `Page[WorkOut]` / 204 No Content，`WorkOut{id,type,title,content,created_at}`（`backend/app/schemas/work.py:9-16`） | `frontend/api/work.ts:8-13` 一致；`deleteWork` 返回 `Promise<void>` 对应 204（`work.ts:30`）。 | 一致。但注意：`WorkOut.type` 前端/后端都是自由字符串，取值集合依赖 `works.type` 的写入方（目前尚无任何接口会真正写入 `works` 表——见第四部分"疑似遗漏"，`WorkOut` 当前是"有读无写"的空壳接口）。 |

### 小结（第二部分）
- **已验证前端声明的两处主动修正（登录返回体、技能超限错误体）均真实存在且正确生效**，不是文档和代码不同步的"虚假声明"。
- **未发现额外的、前端未察觉的字段命名型不一致**：分页字段（`items/total/page/page_size`）、SSE 事件字段（`delta/done/error/message`+`event:done`）、所有 Pydantic↔TS 接口在 8 个接口上逐字段核对均吻合。
- 唯一需要关注的是 SSE 流程里 `done:true` 字段冗余（低危，不影响现状功能，建议后续清理），以及 `WorkOut`/works 接口目前缺少对应的"写入"入口（见第四部分，这是功能缺口而非前后端类型不一致）。

---

## 三、核心业务逻辑链路检查结果

### 3.1 积分 预扣(freeze) → 结算(settle) / 释放(release) 链路

检查对象：`backend/app/api/conversations.py` 的 `send_message`（第 92-224 行）与 `backend/app/services/credit_service.py`。

- **预扣（freeze）**：`conversations.py:135-146`，在用户消息入库（`conversations.py:128-133`）之后、调用 LLM 之前，调用 `credit_service.freeze_credits(...)`；若余额不足捕获 `InsufficientCreditsError` 返回 402（`conversations.py:142-146`）。✅ 时序正确：发送前冻结。
- **结算（settle）**：`conversations.py:206-207`，在 `event_stream()` 内，LLM 流式生成完成、拼出 `full_text`、且输出侧审核通过后，先 `db.add(assistant_message)` 再 `await credit_service.settle_credits(freeze.id, ...)`，最后统一 `await db.commit()`（`conversations.py:208`）。✅ AI 成功才结算，且助手消息与结算流水在同一次 commit 内一起落地。
- **释放（release）**：两条路径都已覆盖——① 输出审核未通过：`conversations.py:191-192` 调用 `release_credits`；② `try/except Exception`（`conversations.py:210-224`）兜底所有生成期异常（LLM 调用失败、超时等），`conversations.py:213-214` 调用 `release_credits`，并用 `except FreezeStateError: pass`（`conversations.py:215-216`）吞掉"已经被其他路径处理过"的重复释放异常，避免二次释放报错导致请求无法返回。✅
- **超时兜底**：`backend/app/tasks/credit_release_task.py` 常驻循环调用 `CreditService.scan_and_release_timeout_freezes()`（`credit_service.py:181-202`），按 `created_at` + 固定超时扫描仍为 `frozen` 的记录自动释放，与 `send_message` 内的即时释放形成双重保障。✅

**结论：freeze→settle/release 链路在 `send_message` 中确实被正确串联，三种收口路径（成功结算/审核拒绝释放/异常释放）全部覆盖，未发现"扣了没对应结果"的逻辑漏洞。**

**需要指出的一处设计依赖（非逻辑错误，但影响第一部分已提到的"是否该维护 users.credit_balance 缓存列"的问题）**：`credit_service.py:81-88` 显示，`freeze_credits` 实际在 freeze 阶段就直接 `user.credit_balance -= amount`（真实扣减），而不是 schema.sql 设计说明里描述的"预扣阶段只插入冻结记录、不动真实余额，结算阶段才真正扣减"（schema.sql 第 17-18 行 ①②③ 的叙述，以及第 19-20 行 b) 的描述）。也就是说：**后端把"预扣"实现成了"立即扣减+冻结记录"，而 `settle_credits`（`credit_service.py:120-141`）实际只做状态迁移和记流水、不再二次扣款**。这与 schema.sql 原始设计的"两阶段扣费"语义有出入，但由于 release 阶段会把金额如实加回（`credit_service.py:148-176`），最终结果一致、无资金损失风险，仅是实现路径与设计文档描述不同，建议在后续文档/schema 注释中同步，避免未来维护者按 schema.sql 的描述去理解代码行为而产生误判。

### 3.2 内容审核双向调用

检查对象：`conversations.py` 的 `send_message`。

- **输入侧**：`conversations.py:109-123`，用户消息入库前调用 `audit_service.check_text(payload.content)`，无论通过与否都写入 `ContentAuditLog(direction="input", ...)`（`conversations.py:111-120`），审核不通过则 `raise HTTPException(400, {"code":"CONTENT_REJECTED",...})`（`conversations.py:124-128`），且在抛错前已 `await db.commit()`（`conversations.py:121`）落地审核日志，保证"拒绝也要留痕"。✅
- **输出侧**：`conversations.py:178-189`，LLM 流式生成的全文拼接完成后调用 `audit_service.check_text(full_text)`，同样无条件写 `ContentAuditLog(direction="output", ...)`；不通过则释放积分、不落地 assistant 消息、仅向前端吐出 `error` 事件（`conversations.py:190-205`）。✅

**结论：两个环节（用户输入 / AI 输出）均调用了审核服务且都落审核日志，双向审核链路完整、符合 PRD F-06 要求。**

**需要指出的真实性局限（中危，不属于"串联逻辑"问题，而是"审核服务本身"的问题）**：`backend/app/services/audit_service.py:33-37` 的 `MockContentAuditService` 是硬编码全部 `passed=True` 的假实现，类文档注释本身也用"!!!"强调"生产环境必须替换为真实实现，否则内容安全完全没有保障"（`audit_service.py:26-27`）。即：**链路串联正确，但目前审核环节在功能上等于不存在**，这是已被代码自曝的已知缺口，不是本次新发现，但在"是否满足 PRD F-06 验收标准（违规内容100%拦截）"的意义上，当前版本是不达标的，建议列入上线前必须替换项。另外，图片侧的 `check_image`（`audit_service.py:22-24`）从未被任何路由调用（因为没有图片上传接口，见第四部分），文本侧之外的"图片审核双向调用"目前无从验证。

### 3.3 技能开关并发安全（上限校验）

检查对象：`backend/app/api/skills.py` 的 `toggle_skill`（第 60-124 行）。

- 并发控制手段：Redis 分布式锁 `redis.lock(f"lock:user_skills:{current_user.id}", timeout=10, blocking_timeout=5)`（`skills.py:79-82`），获取失败直接 429（`skills.py:83-84`）。
- 在锁内部：先查询 `UserSkill` 现有记录（`skills.py:87-89`）；若当前未开启，再查询 `COUNT(*) WHERE user_id=? AND enabled=1`（`skills.py:98-103`）；超限则 `HTTPException(400, {...})`（`skills.py:104-109`）；否则插入/更新 `UserSkill` 并 `commit()`（`skills.py:111-117`）。

**逐字核对任务要求的"查询数量"与"插入/更新绑定记录"两步是否在同一数据库事务内**：由于使用的是 `AsyncSession` 默认隐式事务（第一次 `execute` 开启事务，直到显式 `commit()`/`rollback()` 结束），`skills.py:98-103` 的 `COUNT` 查询与 `skills.py:111-117` 的插入/更新、直至 `skills.py:117` 的 `commit()` 之间，确实处于**同一个 session、同一个未提交事务**内，字面满足"同一数据库事务"。

**但这不等于真正的并发安全**（中危，需要指出）：
1. 这个"同一事务"**没有使用任何行级锁**（既没有对 `UserSkill` 做 `SELECT ... FOR UPDATE`，也没有唯一约束能拦住"超过上限的第 11 条插入"——`uq_user_skill` 只防止同一技能重复绑定，不限制数量）。真正起并发互斥作用的，从头到尾只是应用层的 Redis 单点锁（`skills.py:79`）。
2. 这与 schema.sql 的设计说明完全对应（schema.sql 第 29-33 行原文即写明"最多同时开启10个技能"的数量上限校验由应用层基于 `(user_id, enabled)` 索引做 `SELECT COUNT(*)` 校验，"数据库层面不用触发器强制"）——**即数据库从未打算提供兜底**，所以一旦 Redis 锁失效（网络分区、Redis 主从切换瞬间、多实例使用了配置错误的不同 Redis 实例、`blocking_timeout=5s` 内锁提前过期但业务仍在执行超过 10s 导致锁被别的请求"续"走等边界场景），`COUNT` 检查和插入之间就完全没有数据库层兜底，可能出现超过 10 个技能同时 enabled 的情况。
3. `credit_service.py` 里对应的并发场景（见 3.1）额外叠加了 `SELECT ... FOR UPDATE` 行锁（`credit_service.py:83-85`、`credit_service.py:159-161`）作为"Redis 锁失效时的第二道防线"，但 `skills.py` 的 toggle 逻辑**没有这道第二防线**，是两处并发控制实现力度不一致的地方。

**结论：字面满足"同一事务内完成两步"，但该事务缺乏行级锁/数据库约束兜底，并发安全性完全依赖单一的 Redis 分布式锁，鲁棒性弱于同项目内积分模块的做法，建议至少补充 `SELECT ... FOR UPDATE` 锁定该用户已开启的 `UserSkill` 行集合，或在业务上接受"极端情况下短暂超限、下次 toggle 时收敛"的降级策略并在文档中写明。**

---

## 四、功能遗漏清单

依据 `artifacts/PRD_revised.xlsx`"功能清单"sheet（F-01~F-20，含优先级与阶段列）及"排期与统计"sheet 判定范围。

### 4.1 范围外（PRD 明确排到 V1.1/V1.2/V2.0，本次只做 MVP，不算遗漏）

| PRD编号 | 功能 | 阶段/优先级 | 验证依据 |
|---|---|---|---|
| F-04 | 顶部导航栏抽屉+技能/灵感入口细化 | V1.1/P1 | 实际已有简化版（`frontend/components/AppDrawer.vue`、`pages/index/index.vue` 顶部导航），基础交互具备，仅未做"刘海屏安全区适配"等细节，可忽略 |
| F-09 | 技能包（组合推荐） | V2.0/P2 | DB 有 `skill_packs`/`skill_pack_items` 表，backend/frontend 均无实现，与阶段表一致 |
| F-10/F-11 | 灵感广场分类瀑布流 + 一键同款 | V1.1/P1 | DB 有 `templates` 表，backend 无 `api/templates.py`，frontend `pages/inspiration/index.vue` 为显式占位页（代码注释自述） |
| F-15 | 签到/分享任务体系 | V1.1/P1 | DB 有 `checkin_records` 表，backend/frontend 均无实现，无任何签到入口 |
| F-16 | 会员订阅与支付 | V1.2/P1 | DB 有 `orders` 表，backend 无支付路由，frontend `pages/recharge/index.vue` 为显式占位页（代码注释自述"仅做 UI 占位"） |
| F-17 | 邀请裂变 | V1.2/P1 | DB 有 `invitations` 表，backend/frontend 均无实现，无邀请海报/邀请链路入口 |
| F-18 | B端团队版与内容监控 | V2.0/P2 | DB 有 `tenants`/`tenant_members` 表及 `credit_ledger.tenant_id` 预留字段，backend 无 `Tenant`/`TenantMember` model、无团队管理/监控路由，frontend 无团队相关页面 |
| F-19 | 埋点与成本看板 | V1.1/P1 | 无埋点 SDK 接入、无看板页面/接口，符合阶段表 |

以上 8 项共对应 PRD 全部 P1(7项中的6项)+P2(2项全部)+部分V1.1范围，与"排期与统计"sheet 中 MVP 阶段"仅含 11 项"的范围声明一致，**判定为用户选择范围内本就不做，不计入遗漏**。

### 4.2 范围内（PRD 标注为 MVP / P0）但疑似遗漏或实现不完整

| PRD编号 | 功能 | 现状 | 判定 |
|---|---|---|---|
| F-02 | 多模态输入栏（语音转文字、商品图上传作参考图） | backend 无任何图片上传/ASR 接口（`backend/app/api/` 下 6 个路由文件均不含 upload/asr 相关路由，`services/` 下无 COS/OSS 上传服务、无 ASR 服务）；frontend `pages/index/index.vue` 输入区（第 38-52 行）只有纯文本 `<input>`，没有录音按钮、没有图片选择/预览组件；`MessageCreate`（`schemas/message.py`、`frontend/api/conversation.ts`）也只有 `content/skill_id/style_params`，没有图片/语音字段。 | **疑似遗漏**。F-02 在 PRD 中标注 P0/MVP，且 schema.sql 的 `messages.content_type` ENUM('text','image') 字段专门为此设计，但本次代码框架从数据库到前端均未覆盖该能力，三层都停在"预留了结构，没有实现"的状态。 |
| F-05 | AI内容标识（"内容由AI生成，仅供参考"）与举报入口 | `frontend/components/ChatBubble.vue`（AI 消息气泡组件，第 1-93 行）通篇检查未见任何免责声明文案，也没有举报按钮/长按菜单；backend 无 `report`/`举报` 相关表或接口（schema.sql 本身也没有设计举报记录表）。 | **疑似遗漏**，且是 DB 设计阶段就没覆盖的（schema.sql 未建"举报记录表"），属于三层共同遗漏，优先级 P0。 |
| F-20 | 用户协议与隐私政策（首次进入弹出授权，不同意不可用核心功能） | `frontend/App.vue` 的 `onLaunch`（第 6-10 行）直接调用静默登录，没有任何协议弹窗/授权拦截逻辑；backend 无"授权记录"表或接口。 | **疑似遗漏**，P0/MVP 标注的合规类必做项，当前完全未实现，且会影响小程序过审（PRD"合规与非功能"sheet 第 6 行明确把它列为提审前必须项）。 |
| F-14（部分） | 积分账本"新用户免费额度"+"每日用户上限" | 新用户赠送积分已实现（`backend/app/api/auth.py:25`，硬编码赠送 100 积分，代码注释也承认"具体额度需按产品需求调整"）；但 PRD 要求的"每日用户上限"（合规与非功能 sheet 第 10 行"接口防刷：限流、每日上限"）在 `credit_service.py`/`conversations.py` 中未见任何每日调用次数/每日消耗上限的校验逻辑。 | **疑似遗漏（部分）**，免费额度的"给"已做，"每日上限"的"限"未做。 |
| F-13（部分） | 我的作品"支持下载" | `frontend/api/work.ts`/`pages/works/index.vue` 只有列表与删除（`handleOpen` 仅弹窗展示文本，`works/index.vue:120-126`），没有下载到本地相册/文件的实现；且更根本的问题是——**全项目搜索未发现任何接口会真正创建 `Work` 记录**（`backend/app/api/works.py` 只有 `GET`/`DELETE`，没有 `POST`；`conversations.py` 的 `send_message` 生成完 `assistant_message` 后也没有同步写入 `works` 表）。 | **疑似遗漏**，`works` 模块目前是一个"只能读取和删除、永远不会有数据"的空壳功能，AI 生成结果没有任何路径"保存为作品"，这比"下载"缺失更严重。 |

### 4.3 结论
MVP(P0) 11 项功能中，F-01（多轮流式对话）、F-03（技能/风格透传）、F-06（审核调用链路，但审核服务为 Mock）、F-07/F-08（技能广场检索与开关）、F-12（登录）、F-14（积分账本主干）基本做到位；F-02（多模态输入）、F-05（AI标识与举报）、F-20（协议授权）三项基本为空，F-13（作品归档的"写入"环节）和 F-14（每日上限）存在明显缺口。**MVP 范围内的遗漏共 5 处（F-02、F-05、F-20 完全未做；F-13、F-14 部分未做），均不在"用户选择范围外"之列，属于疑似遗漏。**

---

## 五、总体结论与建议修复优先级

**问题数量与分布（去重后的独立问题点统计）：**
- 高危：3 个 —— `works.type` 字面量与 schema.sql ENUM 完全不兼容（第一部分 #9）；内容安全审核为全通过的 Mock 实现（第三部分 3.2）；AI 生成内容从未写入 `works` 表、作品库功能空转（第四部分 4.2 F-13）。
- 中危：6 个 —— `messages.content_type`/多模态在三层均未落地（第一部分 #8、第四部分 F-02）；`credit_ledger.idempotency_key`/`credit_freeze.expire_at` 等 schema.sql 规定的幂等/过期关键列缺失（第一部分 #10、#11）；技能表 `output_type`/`usage_count` 等展示字段缺失（第一部分 #3）；`digital_id` 缺失导致自增主键被当作对外ID暴露（第一部分 #1）；技能开关并发校验仅靠单点 Redis 锁、无数据库行锁兜底（第三部分 3.3）；F-05/F-20（AI标识举报、用户协议）两项合规必做项完全未实现（第四部分 4.2）。
- 低危：5 个 —— 表名/字段名纯命名差异（单复数、`openid`/`unionid`等）；`audit_result` 预留值与 DB ENUM 不匹配的潜在隐患；SSE `done:true` 冗余字段；积分"预扣即扣减"实现路径与 schema.sql 文档描述不一致（结果无误，仅文档/代码不同步）；F-14"每日上限"未做。

**建议修复优先级（按严重度+上线必要性排序）：**
1. **P0（上线前必须）**：接入真实内容安全审核服务替换 Mock（否则 F-06 验收标准不达标，有合规风险）；补齐用户协议/隐私授权弹窗（F-20，影响小程序过审）；补齐 AI 内容标识与举报入口（F-05）。
2. **P0（功能性阻断）**：补上"生成结果写入 `works` 表"的接口/逻辑，否则个人中心"我的作品"模块名存实亡。
3. **P1**：修正 `works.type`、`messages.content_type` 等字段在 DB 设计与后端实现之间的落差，明确是"改 schema.sql 适配当前简化实现"还是"补齐后端实现向 schema.sql 对齐"，二者选一并文档化，避免后续真正执行 schema.sql 建表时直接报错或数据错配；为技能开关 toggle 补充数据库行锁或唯一约束兜底。
4. **P2**：补 `digital_id`、技能表展示字段、积分流水幂等键等 schema.sql 规定但当前缺失的列；补每日消费上限校验；清理 SSE 冗余字段；同步"预扣即扣减"的设计文档描述。

以上所有问题点在正文中均已给出具体文件路径与行号依据，均为代码通读与行号核对后的结论，非推测性表述。
