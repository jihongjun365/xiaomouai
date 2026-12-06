# AI内容创作微信小程序 · 前端（Uni-app + Vue3 + TypeScript）

本项目是「AI内容创作微信小程序」的前端代码框架，编译目标为**微信小程序**（mp-weixin），
基于 **Uni-app + Vue3 `<script setup>` + TypeScript** 搭建，对接项目同级目录
`../backend` 下的 FastAPI 后端服务。

## 目录结构

```
frontend/
├── App.vue                 # 应用入口组件，onLaunch 时触发静默登录
├── main.ts                 # createApp 入口，注册 Pinia / uView Plus
├── manifest.json           # 小程序 appid 等运行时配置（⚠️ 需替换 appid）
├── pages.json              # 路由与导航栏配置
├── uni.scss                # 全局 SCSS 变量（主题色、气泡色等）
├── env.d.ts                # TS 全局类型声明（*.vue 模块声明等）
├── package.json / tsconfig.json / vite.config.ts
├── pages/
│   ├── index/index.vue     # 首页：AI对话创作台（气泡流 + 流式打字机 + 技能面板）
│   ├── login/index.vue     # 登录页（微信一键登录兜底页）
│   ├── skills/index.vue    # 技能广场（搜索/分类/排序/开关/我的）
│   ├── works/index.vue     # 我的作品（分类 Tab + 下拉刷新 + 分页加载 + 删除）
│   ├── profile/index.vue   # 个人中心（头像昵称、积分余额、作品入口）
│   ├── credits/ledger.vue  # 积分流水明细
│   ├── recharge/index.vue  # 积分充值（占位页，未对接真实支付）
│   └── inspiration/index.vue # 灵感广场（占位页，后端暂无对应接口）
├── components/
│   ├── ChatBubble.vue      # 聊天气泡（用户/AI，支持打字机光标）
│   ├── SkillPanel.vue      # 输入框闪电图标弹出的技能快捷面板
│   ├── SkillCard.vue       # 技能广场卡片
│   ├── WorkCard.vue        # 作品卡片
│   └── AppDrawer.vue       # 首页左侧抽屉菜单
├── store/
│   ├── user.ts             # Pinia：token / 用户信息 / 积分余额
│   └── index.ts
├── api/                    # 按后端模块拆分的接口封装，类型与后端 schemas 字段对齐
│   ├── auth.ts              -> app/api/auth.py + schemas/auth.py
│   ├── user.ts               -> app/api/users.py + schemas/user.py
│   ├── conversation.ts       -> app/api/conversations.py + schemas/conversation.py/message.py
│   ├── skill.ts               -> app/api/skills.py + schemas/skill.py
│   ├── credit.ts              -> app/api/credits.py + schemas/credit.py
│   ├── work.ts                -> app/api/works.py + schemas/work.py
│   └── types.ts               -> schemas/common.py (Page / ErrorResponse)
├── utils/
│   ├── config.ts            # 后端域名等全局配置（⚠️ 需替换 BASE_URL）
│   ├── request.ts           # 统一请求封装：注入 token / 401 跳转 / 错误提示
│   ├── sse.ts                # SSE 流式对话封装（见下文「流式渲染技术方案」）
│   └── format.ts             # 日期/类型文案格式化
└── static/                   # 占位图片资源（logo / 头像）
```

## UI 组件库选择：uView Plus

本项目选择 **uView Plus (`uview-plus`)** 作为 UI 组件库，而非 Vant Weapp，理由如下：

1. **框架契合度**：uView Plus 是专为 **Uni-app + Vue3** 设计的组件库，组件以 Vue
   单文件组件（`.vue`）形式提供，可以直接在 `<script setup>` 工程里通过
   `easycom` 自动按需引入；而 Vant Weapp 是面向**原生微信小程序**（WXML/WXSS）
   设计的组件库，在 Uni-app 工程中要使用需要走“原生小程序组件”接入方式，
   跨端能力、Vue 响应式数据绑定的兼容成本明显更高。
2. **跨端能力**：本项目当前目标是微信小程序，但 Uni-app 的价值之一是多端复用；
   uView Plus 同样支持 H5、App、各家小程序平台，一套代码可平滑迁移，Vant Weapp
   则天然绑死在微信生态。
3. **生态与维护**：uView Plus 是社区活跃维护的 uView 2.x 的 Vue3 重构版本，
   对 Vue3 `<script setup>` + TS 的类型支持更完善。

> 如需切换为 Vant Weapp，可在 `main.ts` 移除 `uviewPlus` 注册，并改为在
> `pages.json` 的 `usingComponents` 中以原生小程序组件方式引入 `@vant/weapp`，
> 同时各页面模板中的 `<u-xxx>` 标签需要替换为对应的 `<van-xxx>` 写法。

## 流式渲染（打字机效果）技术方案

后端 `POST /api/conversations/{id}/messages` 返回 `Content-Type: text/event-stream`
的 SSE 流（事件形如 `data: {"delta": "..."}\n\n`，结束时发送
`event: done\ndata: {}\n\n`）。完整实现与详细限制说明见 `utils/sse.ts` 顶部注释，
摘要如下：

- 微信小程序**没有** `EventSource`，`wx.request` 默认也是等整包响应完成才回调，
  无法原生做到“边收边渲染”。
- 微信基础库 **2.32.3+** 为 `wx.request` 增加了 `enableChunked: true` 参数，
  配合返回的 `RequestTask.onChunkReceived(callback)` 可以拿到分片 `ArrayBuffer`，
  这是官方推荐的小程序流式/AI对话实现方式，本项目在 `utils/sse.ts` 中通过
  `#ifdef MP-WEIXIN` 条件编译直接调用全局 `wx.request`（绕开 `uni.request` 跨端
  抽象层，避免不同 HBuilderX/uni-app 版本对 `enableChunked` 支持不稳定的问题）。
- 分片是二进制 `ArrayBuffer`，而微信小程序 JSCore 不保证提供 `TextDecoder`，
  且一个多字节 UTF-8 字符可能被分片边界切断；因此手写了一个**增量 UTF-8 解码器**
  （`createUtf8Decoder`），将未解码完整的尾部字节缓存到下一次 chunk 继续拼接，
  避免中文/emoji 出现乱码。
- 解码出的文本再按 SSE 协议 `\n\n` 切分事件块，解析 `event:` / `data:` 字段，
  分发 `onDelta` / `onDone` / `onError` 回调，页面侧（`pages/index/index.vue`）
  把每次 `onDelta` 的增量文本拼接到最后一条 AI 消息上，从而呈现出"打字机"效果。
- **兼容降级**：当基础库版本过低、不支持 `onChunkReceived`，或编译到非微信小程序
  平台（H5/App）时，会退化为"等待完整响应 -> 本地用定时器模拟逐字输出"的方案，
  保证视觉效果一致，但不是真正意义上的网络流式（见 `replayFullText` 函数）。
- 发送消息前会先调用 `GET /api/credits/balance` 做一次积分余额预检，不足时弹窗
  引导用户前往充值页（`pages/recharge/index.vue`，占位实现）；真正扣费仍以后端
  在流结束时的 `settle_credits` / 中途失败 `release_credits` 为准，前端预检只是
  提升体验、减少无效请求。

## 与后端接口对齐时发现的字段差异说明

在实现前已完整阅读 `../backend/app/api/*.py` 与 `../backend/app/schemas/*.py`，
发现与题面描述存在以下几点差异，前端已按**后端真实实现**对齐（而非题面描述）：

| 项目 | 题面描述 | 后端真实实现 | 前端处理 |
|---|---|---|---|
| 登录返回体 | `{token, user}` | `{access_token, token_type, user_id, is_new_user}` | 登录后再调用 `GET /api/users/me` 补全用户信息，详见 `store/user.ts` |
| 发消息请求体 | 含 `content_type` 字段 | `MessageCreate` 仅有 `content / skill_id / style_params` | 前端未传 `content_type`，若后端后续新增，在 `api/conversation.ts` 的 `MessageCreate` 接口同步补充即可 |
| 技能开关超限错误 | `{error_code: "SKILL_LIMIT_EXCEEDED"}` | HTTP 400，`{detail: {code: "SKILL_LIMIT_EXCEEDED", message: "..."}}` | `utils/request.ts` 统一解析为 `ApiError{code, message}`，页面按 `err.code === 'SKILL_LIMIT_EXCEEDED'` 判断 |
| 删除作品 | - | 返回 `204 No Content` | `api/work.ts` 的 `deleteWork` 返回值类型为 `void` |

## 运行方式

### 方式一：HBuilderX（推荐，最简单）

1. 下载安装 [HBuilderX](https://www.dcloud.io/hbuilderx.html)（标准版或 App 开发版均可）。
2. 打开 HBuilderX -> 文件 -> 导入 -> 从本地目录导入，选择本 `frontend` 目录。
3. 顶部菜单「工具 -> 插件安装」可选安装微信小程序开发工具依赖（HBuilderX 一般已内置）。
4. 在 `manifest.json` 可视化界面或源码视图中，将 `mp-weixin.appid` 替换为你自己的
   微信小程序 AppID（没有的话可以先用测试号，或在微信开发者工具里勾选"不校验合法域名"）。
5. 顶部菜单「运行 -> 运行到小程序模拟器 -> 微信开发者工具」，首次运行会提示
   选择本机安装的「微信开发者工具」路径并自动打开预览。

### 方式二：命令行 CLI（Vite 方案）

```bash
cd artifacts/ai_miniprogram_mvp/frontend
npm install        # 或 pnpm install / yarn
npm run dev:mp-weixin      # 开发模式，产物输出到 dist/dev/mp-weixin
# 用微信开发者工具 -> 导入项目 -> 选择 dist/dev/mp-weixin 目录

npm run build:mp-weixin    # 生产构建，产物输出到 dist/build/mp-weixin
```

> 命令行方式依赖 `@dcloudio/vite-plugin-uni` 等官方 CLI 插件，版本需与本机
> HBuilderX / uni-app 生态保持大致一致，若 `npm install` 遇到版本冲突，
> 可参考 [uni-app 官方 CLI 文档](https://uniapp.dcloud.net.cn/quickstart-cli.html)
> 调整 `package.json` 中的版本号。

### 配置后端地址

打开 `utils/config.ts`，将 `BASE_URL` 替换为你 FastAPI 后端服务的真实访问地址：

```ts
export const BASE_URL = 'https://your-backend-domain.example.com' // TODO: 替换为真实后端域名
```

- **本地开发**：可先填 `http://127.0.0.1:8000`（后端默认 `uvicorn app.main:app` 启动端口），
  并在微信开发者工具「详情 -> 本地设置」中勾选"不校验合法域名、web-view（业务域名）、
  TLS 版本以及 HTTPS 证书"，否则本地 HTTP 请求会被小程序环境拦截。
- **正式发布前**：必须使用 **HTTPS** 域名，并在微信公众平台「开发管理 -> 开发设置 ->
  服务器域名」的 `request合法域名` 列表中添加该域名，同时需在后端启动前将
  `manifest.json -> mp-weixin.appid` 替换为正式 AppID。

## 代码中所有需要替换的位置一览

| 文件 | 字段 | 说明 |
|---|---|---|
| `manifest.json` | `app-plus.appid` | App 端发布用的 Uni-app 应用 ID，占位符 `__UNI__REPLACE_WITH_YOUR_APPID` |
| `manifest.json` | `mp-weixin.appid` | 微信小程序真实 AppID，占位符 `PLEASE_REPLACE_WITH_YOUR_WEIXIN_APPID` |
| `utils/config.ts` | `BASE_URL` | 后端 FastAPI 服务域名 |
| `static/logo.png` 等 | - | 当前为 1x1 占位透明图，建议替换为真实品牌素材 |

## TypeScript 语法检查

已使用 Node.js 对 `api/`、`utils/`、`store/` 下的全部 `.ts` 文件以及各 `.vue`
文件的 `<script>` 块做了括号配对、引号闭合、import/export 语句的静态检查
（脚本见会话记录），确认均无明显语法错误。由于当前环境未联网安装
`node_modules`，无法直接运行 `vue-tsc --noEmit` 做完整类型检查；建议在
`npm install` 完成后本地执行：

```bash
npm run type-check
```
