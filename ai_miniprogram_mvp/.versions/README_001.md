# xiaoxiaole

AI 内容创作微信小程序 MVP 项目。

## 项目结构

```
.
├── database/          # MySQL 8.0 建表 SQL（18 张表）
│   └── schema.sql
├── backend/            # FastAPI 后端服务
│   ├── app/
│   ├── requirements.txt
│   ├── docker-compose.yml
│   ├── .env.example
│   └── README.md       # 后端详细说明（接口列表、本地启动步骤）
├── frontend/           # Uni-app (Vue3 + TypeScript) 小程序前端
│   ├── pages/
│   ├── components/
│   ├── api/
│   └── README.md       # 前端详细说明（如何用微信开发者工具运行）
└── docs/
    ├── 操作清单.md       # 本地启动、Docker、功能完成度清单
    └── 访谈速查清单.md    # 种子用户验证访谈问题清单
```

## 快速开始

详见 `docs/操作清单.md`，或分别查看 `backend/README.md` 和 `frontend/README.md`。

## 功能完成度

本项目覆盖了：用户登录、AI 对话创作台（流式生成）、积分账本（预扣/结算/释放）、
技能广场、个人中心与作品库、会员订阅与微信支付、运营管理后台、营销文案与
视频生成（图片/URL 输入）等模块。

**重要提示**：本仓库是开发阶段的 MVP 代码，尚未在真实生产环境验证，上线前
需要完成企业资质注册、算法备案、微信支付商户签约等审批流程（详见
`docs/操作清单.md` 最后一节）。涉及密钥配置的位置均在代码注释中标注，
请勿将真实密钥提交到本仓库。
