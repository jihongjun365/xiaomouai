-- =====================================================================================
-- AI 内容创作微信小程序 - 数据库建表脚本 (MySQL 8.0 / InnoDB / utf8mb4)
-- =====================================================================================
--
-- 【设计说明】
--
-- 1. 防刷 / 防并发机制
--    - 积分相关的所有写操作（预扣、结算、退款、签到、邀请奖励、购买）必须携带业务侧
--      生成的 idempotency_key（幂等键，推荐 = 业务类型 + 业务单号 + 用户ID 的哈希），
--      credit_ledger.idempotency_key 与 credit_freeze.idempotency_key 均建立唯一索引，
--      客户端网络重试 / 用户快速重复点击导致的重复请求会被数据库唯一约束直接拦截，
--      而不是依赖应用层加锁，从根本上防止重复扣费/重复发放奖励。
--    - 采用"预扣费 + 异步结算"两阶段流程，而不是直接扣减余额：
--        a) 用户发起 AI 调用请求时，应用层在同一事务内：
--           ① 校验用户可用余额充足；
--           ② 在 credit_freeze 插入一条 status=frozen 的冻结记录（带 idempotency_key）；
--           ③ 扣减 users 可用余额缓存（若额外维护余额缓存字段，可在 users 表扩展，
--              本设计以 credit_ledger 流水表作为余额来源，balance_after 字段记录
--              每次变动后的余额，当前可用余额 = 最近一条 credit_ledger.balance_after）。
--        b) AI 任务执行成功 → 异步回调/任务队列将该冻结记录置为 settled，同时在
--           credit_ledger 插入一条 type=settled 的流水（真正扣减余额生效）。
--        c) AI 任务失败或超时（由定时任务扫描 credit_freeze.expire_at 已过期且仍为
--           frozen 的记录）→ 将冻结记录置为 released，并在 credit_ledger 插入一条
--           type=refund 的流水把余额退回，保证"扣了就一定有对应结果，否则必退款"，
--           避免因 AI 服务异常导致用户余额被永久锁死或白扣。
--    - checkin_records 使用 UNIQUE KEY (user_id, checkin_date) 防止同一天重复签到刷积分。
--    - invitations 使用 UNIQUE KEY (inviter_user_id, invitee_user_id) 防止同一对邀请关系
--      被重复插入从而重复领取邀请奖励。
--    - user_skills 使用 UNIQUE KEY (user_id, skill_id) 防止重复绑定；"最多同时开启10个
--      技能"的数量上限校验由应用层在写入/启用前对
--      `SELECT COUNT(*) FROM user_skills WHERE user_id=? AND enabled=1` 做校验，
--      数据库层面不用触发器强制（需求明确不使用触发器/存储过程），但保留索引
--      (user_id, enabled) 以支持该校验查询的高效执行。
--
-- 2. 多租户隔离思路
--    - 采用"共享表 + tenant_id 字段"的行级隔离方案，而非物理分库分表，便于个人版/
--      企业版共用同一套表结构。
--    - users.tenant_id 可为 NULL，表示该用户是纯个人用户；非 NULL 表示该用户归属于
--      某个团队租户（tenants），由 tenant_members 维护更细粒度的多对多归属与角色。
--    - credit_ledger.tenant_id 同样可为 NULL：当企业团队内成员消耗的是"团队共享积分池"
--      时，该流水的 tenant_id 非空，并对应扣减 tenants.shared_credit_pool_balance；
--      当消耗的是用户个人积分时 tenant_id 为 NULL。这样同一张流水表即可对账个人积分
--      与团队共享积分池，应用层通过 tenant_id IS NULL / NOT NULL 区分资金池。
--    - 所有租户相关外键（tenant_members.tenant_id 等）在租户被删除时使用 CASCADE，
--      但 users 表不会因租户删除被删除（见下方各表的 ON DELETE 说明），避免误删用户。
--
-- 3. 幂等设计
--    - 核心原则：任何"资金/积分"发生变化的写操作，都必须有唯一键兜底。
--      - credit_ledger.idempotency_key：UNIQUE，防止同一笔结算/退款/扣费被写入两次。
--      - credit_freeze.idempotency_key：UNIQUE，防止同一笔预扣请求被重复冻结。
--      - orders 表的微信支付回调以 wx_transaction_id 作为支付侧幂等凭据（唯一索引），
--        防止支付回调重复通知导致订单被重复发货/重复加积分。
--      - checkin_records / invitations 分别用业务唯一约束实现幂等。
--    - 所有幂等键均为应用层生成并显式写入，数据库只负责"拒绝重复"，不负责生成，
--      这样即使应用重启、消息队列重复投递，也能保证最终一致且不重复入账。
--
-- =====================================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- -------------------------------------------------------------------------------------
-- 1. users 用户表
-- -------------------------------------------------------------------------------------
CREATE TABLE `users` (
  `id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '用户ID，主键',
  `open_id`       VARCHAR(64)     NOT NULL COMMENT '微信 OpenID，小程序内用户唯一标识',
  `union_id`      VARCHAR(64)     DEFAULT NULL COMMENT '微信 UnionID，同一开放平台下跨应用唯一标识，可为空',
  `nickname`      VARCHAR(64)     DEFAULT NULL COMMENT '用户昵称',
  `avatar_url`    VARCHAR(512)    DEFAULT NULL COMMENT '用户头像 URL',
  `digital_id`    VARCHAR(32)     NOT NULL COMMENT '展示用数字ID，用于个人中心一键复制展示，与业务主键无关',
  `tenant_id`     BIGINT UNSIGNED DEFAULT NULL COMMENT '所属团队租户ID，NULL 表示个人用户，预留多租户字段',
  `status`        TINYINT         NOT NULL DEFAULT 1 COMMENT '账号状态：1-正常，0-禁用',
  `created_at`    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at`    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_users_open_id` (`open_id`),
  UNIQUE KEY `uk_users_digital_id` (`digital_id`),
  KEY `idx_users_union_id` (`union_id`),
  KEY `idx_users_tenant_id` (`tenant_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='用户表';

-- -------------------------------------------------------------------------------------
-- 2. tenants 团队/企业租户表
-- -------------------------------------------------------------------------------------
CREATE TABLE `tenants` (
  `id`                          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '租户ID，主键',
  `name`                        VARCHAR(128)    NOT NULL COMMENT '团队/企业名称',
  `owner_user_id`               BIGINT UNSIGNED NOT NULL COMMENT '租户所有者用户ID',
  `shared_credit_pool_balance`  DECIMAL(14,2)   NOT NULL DEFAULT 0.00 COMMENT '团队共享积分池当前余额',
  `status`                      TINYINT         NOT NULL DEFAULT 1 COMMENT '租户状态：1-正常，0-禁用',
  `created_at`                  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at`                  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  PRIMARY KEY (`id`),
  KEY `idx_tenants_owner_user_id` (`owner_user_id`),
  -- fk_tenants_owner_user_id: RESTRICT：所有者用户不能被直接删除，必须先转移租户所有权，避免团队变成无主状态
  CONSTRAINT `fk_tenants_owner_user_id` FOREIGN KEY (`owner_user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='团队/企业租户表（B端多租户）';

-- 补充 users.tenant_id 的外键（需在 tenants 表创建之后添加，避免建表时的循环依赖）
-- fk_users_tenant_id: SET NULL：租户被删除时用户自动降级为个人用户，而不是被删除
ALTER TABLE `users`
  ADD CONSTRAINT `fk_users_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenants` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE;

-- -------------------------------------------------------------------------------------
-- 3. tenant_members 团队成员表
-- -------------------------------------------------------------------------------------
CREATE TABLE `tenant_members` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `tenant_id`   BIGINT UNSIGNED NOT NULL COMMENT '所属租户ID',
  `user_id`     BIGINT UNSIGNED NOT NULL COMMENT '成员用户ID',
  `role`        ENUM('admin','member') NOT NULL DEFAULT 'member' COMMENT '团队内角色：admin-管理员，member-普通成员',
  `joined_at`   DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '加入时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_tenant_members_tenant_user` (`tenant_id`, `user_id`) COMMENT '同一用户在同一租户下只能有一条成员记录',
  KEY `idx_tenant_members_user_id` (`user_id`),
  -- fk_tenant_members_tenant_id: CASCADE：租户删除时成员关系一并清除，成员关系依附于租户存在
  CONSTRAINT `fk_tenant_members_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenants` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  -- fk_tenant_members_user_id: CASCADE：用户注销时自动退出所有团队
  CONSTRAINT `fk_tenant_members_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='团队成员表';

-- -------------------------------------------------------------------------------------
-- 4. skills 技能表（Agent 市场）
-- -------------------------------------------------------------------------------------
CREATE TABLE `skills` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '技能ID，主键',
  `name`            VARCHAR(64)     NOT NULL COMMENT '技能名称',
  `description`     VARCHAR(512)    DEFAULT NULL COMMENT '技能描述',
  `author`          VARCHAR(64)     DEFAULT NULL COMMENT '技能作者/发布方',
  `category`        VARCHAR(32)     DEFAULT NULL COMMENT '技能分类',
  `output_type`     ENUM('图文','文章','PPT','图片','视频','网页') NOT NULL COMMENT '产出内容类型',
  `prompt_template` TEXT            NOT NULL COMMENT '技能对应的 Prompt 模板',
  `cover_image_url` VARCHAR(512)    DEFAULT NULL COMMENT '封面图 URL',
  `usage_count`     BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '累计使用次数，用于排序/热度展示',
  `status`          TINYINT         NOT NULL DEFAULT 1 COMMENT '状态：1-上架，0-下架',
  `created_at`      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_skills_category` (`category`),
  KEY `idx_skills_status_usage` (`status`, `usage_count`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='技能表（技能广场/Agent市场）';

-- -------------------------------------------------------------------------------------
-- 5. user_skills 用户-技能绑定表
-- -------------------------------------------------------------------------------------
CREATE TABLE `user_skills` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `user_id`     BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
  `skill_id`    BIGINT UNSIGNED NOT NULL COMMENT '技能ID',
  `enabled`     TINYINT(1)      NOT NULL DEFAULT 1 COMMENT '是否已开启：1-开启，0-关闭（用户同时开启的技能数不超过10个，由应用层基于该字段校验）',
  `bound_at`    DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '绑定时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_skills_user_skill` (`user_id`, `skill_id`) COMMENT '防止同一用户重复绑定同一技能',
  KEY `idx_user_skills_user_enabled` (`user_id`, `enabled`) COMMENT '支撑"统计用户当前已开启技能数"的校验查询',
  KEY `idx_user_skills_skill_id` (`skill_id`),
  -- fk_user_skills_user_id: CASCADE：用户注销时清除其技能绑定关系
  CONSTRAINT `fk_user_skills_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  -- fk_user_skills_skill_id: CASCADE：技能被彻底删除时清除用户的绑定关系（技能通常仅下架 status=0，而非物理删除）
  CONSTRAINT `fk_user_skills_skill_id` FOREIGN KEY (`skill_id`) REFERENCES `skills` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='用户-技能绑定表';

-- -------------------------------------------------------------------------------------
-- 6. skill_packs 技能包表
-- -------------------------------------------------------------------------------------
CREATE TABLE `skill_packs` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '技能包ID，主键',
  `name`            VARCHAR(64)     NOT NULL COMMENT '技能包名称',
  `description`     VARCHAR(512)    DEFAULT NULL COMMENT '技能包描述',
  `cover_image_url` VARCHAR(512)    DEFAULT NULL COMMENT '封面图 URL',
  `created_at`      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='技能包表，用于技能广场的打包展示/一键订阅';

-- -------------------------------------------------------------------------------------
-- 7. skill_pack_items 技能包与技能多对多关联表
-- -------------------------------------------------------------------------------------
CREATE TABLE `skill_pack_items` (
  `id`        BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `pack_id`   BIGINT UNSIGNED NOT NULL COMMENT '技能包ID',
  `skill_id`  BIGINT UNSIGNED NOT NULL COMMENT '技能ID',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_skill_pack_items_pack_skill` (`pack_id`, `skill_id`) COMMENT '防止同一技能在同一技能包中重复添加',
  KEY `idx_skill_pack_items_skill_id` (`skill_id`),
  -- fk_skill_pack_items_pack_id: CASCADE：技能包删除时其关联项一并清除
  CONSTRAINT `fk_skill_pack_items_pack_id` FOREIGN KEY (`pack_id`) REFERENCES `skill_packs` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  -- fk_skill_pack_items_skill_id: CASCADE：技能被物理删除时从所有技能包中移除
  CONSTRAINT `fk_skill_pack_items_skill_id` FOREIGN KEY (`skill_id`) REFERENCES `skills` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='技能包-技能多对多关联表';

-- -------------------------------------------------------------------------------------
-- 8. templates 灵感广场模板表
-- -------------------------------------------------------------------------------------
CREATE TABLE `templates` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '模板ID，主键',
  `title`           VARCHAR(128)    NOT NULL COMMENT '模板标题',
  `category`        VARCHAR(32)     DEFAULT NULL COMMENT '模板分类',
  `cover_image_url` VARCHAR(512)    DEFAULT NULL COMMENT '封面图 URL',
  `preview_content` TEXT            DEFAULT NULL COMMENT '预览展示内容（示例效果）',
  `bound_skill_id`  BIGINT UNSIGNED DEFAULT NULL COMMENT '绑定的技能ID，使用该模板时跳转到对应技能',
  `preset_prompt`   TEXT            DEFAULT NULL COMMENT '预置 Prompt，用户选用模板后自动填充',
  `weight`          INT             NOT NULL DEFAULT 0 COMMENT '排序权重，数值越大越靠前',
  `status`          TINYINT         NOT NULL DEFAULT 1 COMMENT '状态：1-上架，0-下架',
  `created_at`       DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_templates_category_weight` (`category`, `weight`),
  KEY `idx_templates_bound_skill_id` (`bound_skill_id`),
  -- fk_templates_bound_skill_id: SET NULL：绑定技能被删除时模板仍保留，仅解除技能绑定，避免模板被动删除
  CONSTRAINT `fk_templates_bound_skill_id` FOREIGN KEY (`bound_skill_id`) REFERENCES `skills` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='灵感广场模板表';

-- -------------------------------------------------------------------------------------
-- 9. conversations 对话会话表
-- -------------------------------------------------------------------------------------
CREATE TABLE `conversations` (
  `id`          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '会话ID，主键',
  `user_id`     BIGINT UNSIGNED NOT NULL COMMENT '所属用户ID',
  `title`       VARCHAR(128)    DEFAULT NULL COMMENT '会话标题（可由首条消息自动摘要生成）',
  `skill_id`    BIGINT UNSIGNED DEFAULT NULL COMMENT '本次会话选择的技能ID，可为空表示通用对话',
  `created_at`  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at`  DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '最后一条消息更新时间',
  PRIMARY KEY (`id`),
  KEY `idx_conversations_user_updated` (`user_id`, `updated_at`) COMMENT '支撑个人中心"历史会话"按最近更新排序列表',
  KEY `idx_conversations_skill_id` (`skill_id`),
  -- fk_conversations_user_id: CASCADE：用户注销时清除其历史会话
  CONSTRAINT `fk_conversations_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  -- fk_conversations_skill_id: SET NULL：技能被删除不影响历史会话的可读性，仅解除关联
  CONSTRAINT `fk_conversations_skill_id` FOREIGN KEY (`skill_id`) REFERENCES `skills` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='对话会话表';

-- -------------------------------------------------------------------------------------
-- 10. messages 对话消息表
-- -------------------------------------------------------------------------------------
CREATE TABLE `messages` (
  `id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '消息ID，主键',
  `conversation_id`  BIGINT UNSIGNED NOT NULL COMMENT '所属会话ID',
  `role`             ENUM('user','assistant') NOT NULL COMMENT '消息角色：user-用户，assistant-AI助手',
  `content_type`     ENUM('text','image') NOT NULL DEFAULT 'text' COMMENT '内容类型：text-文本，image-图片（支持多模态输入输出）',
  `content`          MEDIUMTEXT      NOT NULL COMMENT '消息内容，文本为原文，图片为图片URL或富文本JSON',
  `created_at`       DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_messages_conversation_created` (`conversation_id`, `created_at`) COMMENT '支撑按会话拉取消息列表并按时间排序',
  -- fk_messages_conversation_id: CASCADE：会话删除时其消息记录一并清除
  CONSTRAINT `fk_messages_conversation_id` FOREIGN KEY (`conversation_id`) REFERENCES `conversations` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='对话消息表';

-- -------------------------------------------------------------------------------------
-- 11. works 用户作品表
-- -------------------------------------------------------------------------------------
CREATE TABLE `works` (
  `id`                      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '作品ID，主键',
  `user_id`                 BIGINT UNSIGNED NOT NULL COMMENT '所属用户ID',
  `type`                    ENUM('image','text','video','article') NOT NULL COMMENT '作品类型：image-图片，text-文案，video-视频，article-文章（取值与后端 Work 模型/前端 works 页面 tab 保持一致，避免中英文枚举不兼容导致写入失败）',
  `content_url`             VARCHAR(512)    NOT NULL COMMENT '作品内容地址（文件URL或文本存储地址）',
  `source_conversation_id`  BIGINT UNSIGNED DEFAULT NULL COMMENT '作品来源会话ID，可追溯生成过程，可为空（如手动上传）',
  `created_at`              DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_works_user_created` (`user_id`, `created_at`) COMMENT '支撑个人中心"作品库"按时间排序展示',
  KEY `idx_works_source_conversation_id` (`source_conversation_id`),
  -- fk_works_user_id: CASCADE：用户注销时清除其作品记录
  CONSTRAINT `fk_works_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  -- fk_works_source_conversation_id: SET NULL：来源会话被删除时作品仍保留，仅解除溯源关联
  CONSTRAINT `fk_works_source_conversation_id` FOREIGN KEY (`source_conversation_id`) REFERENCES `conversations` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='用户作品表';

-- -------------------------------------------------------------------------------------
-- 12. credit_ledger 积分流水表（核心对账表，只增不改）
-- -------------------------------------------------------------------------------------
CREATE TABLE `credit_ledger` (
  `id`                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '流水ID，主键',
  `user_id`           BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
  `tenant_id`         BIGINT UNSIGNED DEFAULT NULL COMMENT '若本笔流水消耗/充值的是团队共享积分池则记录租户ID，否则为NULL表示个人积分',
  `change_amount`     DECIMAL(14,2)   NOT NULL COMMENT '本次变动金额，正数为增加，负数为减少',
  `balance_after`     DECIMAL(14,2)   NOT NULL COMMENT '变动后余额快照，用于对账与追溯',
  `type`              ENUM('预扣','结算','退款','签到','邀请奖励','购买') NOT NULL COMMENT '流水类型',
  `related_order_id`  BIGINT UNSIGNED DEFAULT NULL COMMENT '关联订单ID（购买/会员充值场景），可为空。外键约束 fk_credit_ledger_related_order_id 在下方 orders 表创建之后通过 ALTER TABLE 补充，避免建表顺序的循环依赖',
  `idempotency_key`    VARCHAR(128)    NOT NULL COMMENT '幂等键，由业务层生成，防止重复入账',
  `status`            ENUM('pending','settled','refunded') NOT NULL DEFAULT 'settled' COMMENT '流水状态：pending-预扣中，settled-已结算，refunded-已退款',
  `created_at`        DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_credit_ledger_idempotency_key` (`idempotency_key`) COMMENT '防止同一笔积分变动被重复提交/重复记账',
  KEY `idx_credit_ledger_user_created` (`user_id`, `created_at`) COMMENT '支撑按用户查询流水历史（账本）',
  KEY `idx_credit_ledger_tenant_id` (`tenant_id`),
  KEY `idx_credit_ledger_related_order_id` (`related_order_id`),
  -- fk_credit_ledger_user_id: RESTRICT：禁止删除仍有积分流水的用户，保证财务对账数据完整不丢失
  CONSTRAINT `fk_credit_ledger_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE,
  -- fk_credit_ledger_tenant_id: RESTRICT：禁止删除仍有共享积分池流水的租户，保证财务对账数据完整不丢失
  CONSTRAINT `fk_credit_ledger_tenant_id` FOREIGN KEY (`tenant_id`) REFERENCES `tenants` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='积分流水表（核心对账表，只增不改，禁止UPDATE/DELETE历史记录）';

-- -------------------------------------------------------------------------------------
-- 13. credit_freeze 积分冻结记录表
-- -------------------------------------------------------------------------------------
CREATE TABLE `credit_freeze` (
  `id`                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '冻结记录ID，主键',
  `user_id`           BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
  `amount`            DECIMAL(14,2)   NOT NULL COMMENT '冻结金额（预扣金额）',
  `idempotency_key`    VARCHAR(128)    NOT NULL COMMENT '幂等键，防止同一次AI调用请求被重复预扣',
  `expire_at`         DATETIME        NOT NULL COMMENT '冻结过期时间，超时未结算则由定时任务自动释放返还余额',
  `status`            ENUM('frozen','released','settled') NOT NULL DEFAULT 'frozen' COMMENT '状态：frozen-冻结中，released-已释放（超时/失败返还），settled-已结算（转为正式扣费）',
  `created_at`        DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at`        DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '状态更新时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_credit_freeze_idempotency_key` (`idempotency_key`) COMMENT '防止同一次预扣请求被重复插入冻结记录',
  KEY `idx_credit_freeze_user_status` (`user_id`, `status`) COMMENT '支撑查询用户当前冻结中金额',
  KEY `idx_credit_freeze_status_expire` (`status`, `expire_at`) COMMENT '支撑定时任务扫描已超时的frozen记录做自动释放',
  -- fk_credit_freeze_user_id: RESTRICT：禁止删除仍有冻结记录的用户，保证资金状态可追溯闭环
  CONSTRAINT `fk_credit_freeze_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='积分冻结记录表（预扣费机制，超时自动释放）';

-- -------------------------------------------------------------------------------------
-- 14. orders 订单表（会员订阅/积分充值）
-- -------------------------------------------------------------------------------------
CREATE TABLE `orders` (
  `id`                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '订单ID，主键',
  `user_id`            BIGINT UNSIGNED NOT NULL COMMENT '下单用户ID',
  `product_type`       ENUM('会员','积分包') NOT NULL COMMENT '商品类型：会员-订阅卡（月/季/年），积分包-充值积分',
  `product_id`         BIGINT UNSIGNED NOT NULL COMMENT '商品ID（对应会员套餐或积分包配置，配置表未在本次范围内）',
  `amount`             DECIMAL(10,2)   NOT NULL COMMENT '订单实付金额（元）',
  `pay_channel`        VARCHAR(32)     NOT NULL DEFAULT 'wechat' COMMENT '支付渠道，默认微信支付',
  `wx_transaction_id`  VARCHAR(64)     DEFAULT NULL COMMENT '微信支付交易号，用于支付回调幂等校验',
  `status`             ENUM('pending','paid','closed','refunded') NOT NULL DEFAULT 'pending' COMMENT '订单状态：pending-待支付，paid-已支付，closed-已关闭，refunded-已退款',
  `created_at`         DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `paid_at`            DATETIME        DEFAULT NULL COMMENT '支付完成时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_orders_wx_transaction_id` (`wx_transaction_id`) COMMENT '防止微信支付回调重复通知导致订单被重复处理',
  KEY `idx_orders_user_created` (`user_id`, `created_at`) COMMENT '支撑按用户查询订单历史',
  KEY `idx_orders_status` (`status`),
  -- fk_orders_user_id: RESTRICT：禁止删除仍有订单记录的用户，保证交易数据完整不丢失
  CONSTRAINT `fk_orders_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='订单表（会员订阅/积分充值）';

-- 补充 credit_ledger.related_order_id 的外键只能在 orders 表创建之后添加（打破建表顺序的循环依赖）
-- 说明：credit_ledger 定义中声明的 fk_credit_ledger_related_order_id 在上面已经引用 orders 表，
-- 为保证脚本自上而下可顺序执行，这里将该约束的真正创建移动到 orders 表之后。
-- 若按本文件顺序执行，请忽略 credit_ledger 中的声明注释，以下为该约束的实际生效语句：
-- fk_credit_ledger_related_order_id: SET NULL：订单被清理不影响流水记录本身，仅解除关联（订单一般不会被物理删除）
ALTER TABLE `credit_ledger`
  ADD CONSTRAINT `fk_credit_ledger_related_order_id` FOREIGN KEY (`related_order_id`) REFERENCES `orders` (`id`)
    ON DELETE SET NULL ON UPDATE CASCADE;

-- -------------------------------------------------------------------------------------
-- 15. invitations 邀请关系表
-- -------------------------------------------------------------------------------------
CREATE TABLE `invitations` (
  `id`                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `inviter_user_id`   BIGINT UNSIGNED NOT NULL COMMENT '邀请人用户ID',
  `invitee_user_id`   BIGINT UNSIGNED NOT NULL COMMENT '被邀请人用户ID',
  `reward_credits`    DECIMAL(10,2)   NOT NULL DEFAULT 0.00 COMMENT '本次邀请奖励积分数',
  `status`            ENUM('pending','rewarded','invalid') NOT NULL DEFAULT 'pending' COMMENT '状态：pending-待奖励（如待被邀请人完成新手任务），rewarded-已发放奖励，invalid-无效（如自我邀请/风控拦截）',
  `created_at`        DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_invitations_inviter_invitee` (`inviter_user_id`, `invitee_user_id`) COMMENT '防止同一邀请人-被邀请人关系重复记录，杜绝重复领取邀请奖励',
  KEY `idx_invitations_invitee_user_id` (`invitee_user_id`),
  -- fk_invitations_inviter_user_id: CASCADE：邀请人注销账号时清除其发起的邀请关系
  CONSTRAINT `fk_invitations_inviter_user_id` FOREIGN KEY (`inviter_user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE,
  -- fk_invitations_invitee_user_id: CASCADE：被邀请人注销账号时清除该条邀请关系
  CONSTRAINT `fk_invitations_invitee_user_id` FOREIGN KEY (`invitee_user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='邀请关系表（邀请裂变）';

-- -------------------------------------------------------------------------------------
-- 16. checkin_records 签到记录表
-- -------------------------------------------------------------------------------------
CREATE TABLE `checkin_records` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `user_id`         BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
  `checkin_date`    DATE            NOT NULL COMMENT '签到日期',
  `reward_credits`  DECIMAL(10,2)   NOT NULL DEFAULT 0.00 COMMENT '本次签到奖励积分数',
  `created_at`      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_checkin_records_user_date` (`user_id`, `checkin_date`) COMMENT '防止同一用户同一天重复签到刷积分',
  -- fk_checkin_records_user_id: CASCADE：用户注销时清除其签到记录
  CONSTRAINT `fk_checkin_records_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='签到记录表';

-- -------------------------------------------------------------------------------------
-- 17. content_audit_log 内容审核日志表
-- -------------------------------------------------------------------------------------
CREATE TABLE `content_audit_log` (
  `id`              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '主键',
  `user_id`         BIGINT UNSIGNED NOT NULL COMMENT '用户ID',
  `content_type`    ENUM('text','image') NOT NULL COMMENT '内容类型：text-文本，image-图片',
  `content_ref`     VARCHAR(512)    NOT NULL COMMENT '被审核内容的引用地址或摘要（文本原文/图片URL）',
  `direction`       ENUM('input','output') NOT NULL COMMENT '审核方向：input-用户输入内容审核，output-AI输出内容审核',
  `audit_result`    ENUM('pass','reject') NOT NULL COMMENT '审核结果：pass-通过，reject-拒绝',
  `reject_reason`   VARCHAR(255)    DEFAULT NULL COMMENT '拒绝原因，audit_result=reject时填写',
  `created_at`      DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  PRIMARY KEY (`id`),
  KEY `idx_content_audit_log_user_created` (`user_id`, `created_at`) COMMENT '支撑按用户查询审核历史',
  KEY `idx_content_audit_log_result` (`audit_result`) COMMENT '支撑风控/合规按审核结果筛选统计',
  -- fk_content_audit_log_user_id: RESTRICT：禁止删除仍有审核日志的用户，保证合规审计数据完整不丢失
  CONSTRAINT `fk_content_audit_log_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='内容审核日志表（合规留痕）';

-- -------------------------------------------------------------------------------------
-- 18. video_generation_tasks 营销视频生成任务表
-- -------------------------------------------------------------------------------------
-- 说明：视频生成接入的是真实的闭源商用API（可灵 / 即梦AI视频版 / Vidu 等），当前阶段应用层
-- 使用 Mock 实现跑通整条异步任务队列（见 app/services/video_service.py），等申请到真实密钥
-- 后替换即可，不影响本表结构。
CREATE TABLE `video_generation_tasks` (
  `id`                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '任务ID，主键',
  `user_id`            BIGINT UNSIGNED NOT NULL COMMENT '发起任务的用户ID',
  `source_type`        ENUM('url','image','text') NOT NULL COMMENT '素材来源类型：url-素材链接，image-图片地址，text-纯文案',
  `source_ref`         TEXT            NOT NULL COMMENT '素材来源内容：对应的URL、图片地址或文案原文',
  `prompt`             TEXT            NOT NULL COMMENT '最终用于调用视频生成API的提示词，由营销Prompt组装工具拼装而成',
  `status`             ENUM('pending','processing','succeeded','failed') NOT NULL DEFAULT 'pending' COMMENT '任务状态：pending-已创建待提交，processing-第三方生成中，succeeded-生成成功，failed-生成失败',
  `video_url`          VARCHAR(512)    DEFAULT NULL COMMENT '生成结果视频URL，生成成功前为空',
  `external_task_id`   VARCHAR(128)    DEFAULT NULL COMMENT '第三方视频生成服务（可灵/即梦AI视频版/Vidu等）返回的任务ID，用于轮询任务状态',
  `credit_freeze_id`   BIGINT UNSIGNED DEFAULT NULL COMMENT '关联的积分预扣冻结记录ID，概念关联 credit_freeze.id，故意不加数据库外键约束：积分模块与视频生成模块分属不同业务域，避免过早的强耦合，应用层通过该ID调用积分服务完成结算/释放',
  `error_message`      TEXT            DEFAULT NULL COMMENT '失败原因，status=failed 时填写',
  `created_at`         DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  `updated_at`         DATETIME        NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  `completed_at`       DATETIME        DEFAULT NULL COMMENT '任务完成时间，成功或失败时回填，未完成为空',
  PRIMARY KEY (`id`),
  KEY `idx_video_generation_tasks_user_created` (`user_id`, `created_at`) COMMENT '支持按用户查询视频生成历史并按时间排序',
  KEY `idx_video_generation_tasks_status` (`status`) COMMENT '支持后台定时任务批量扫描 pending/processing 状态的任务',
  KEY `idx_video_generation_tasks_external_task_id` (`external_task_id`) COMMENT '支持按第三方任务ID反查本地任务',
  -- fk_video_generation_tasks_user_id: RESTRICT：禁止删除仍有视频生成任务的用户，保证任务记录可追溯
  CONSTRAINT `fk_video_generation_tasks_user_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
    ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='营销视频生成任务表（异步任务队列，当前阶段视频生成服务为Mock实现，等待接入真实闭源商用API）';

SET FOREIGN_KEY_CHECKS = 1;

-- =====================================================================================
-- 脚本结束
-- =====================================================================================
