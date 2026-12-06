"""应用配置，使用 pydantic-settings 从环境变量 / .env 文件读取."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局应用配置.

    所有字段均可通过环境变量或 .env 文件覆盖，参见 .env.example。
    """

    app_name: str = "AI内容创作小程序后端"
    env: str = "development"

    # --- 预览模式（本地快速预览，无需 Docker/MySQL/Redis/微信账号） ---
    # PREVIEW_MODE=true 时会联动以下行为（均通过本开关统一控制，彼此可独立阅读相应模块）：
    #   1. app/main.py 的 lifespan 会自动 create_all() 建表 + 插入技能种子数据
    #      （见 app/db/init_db.py / app/db/seed_data.py）。
    #   2. app/core/redis_client.py 会把 Redis 客户端替换为进程内内存实现
    #      （app/core/fake_redis.py），无需真实 Redis 即可运行分布式锁逻辑。
    #   3. app/services/wx_service.py 的 code2session 会跳过真实微信接口调用，
    #      用传入的 code 生成确定性假 openid，方便反复测试登录态。
    # 该开关仅用于本地快速预览交互效果和界面效果，默认 false；为 false/未设置时，
    # 以上新增逻辑完全不生效，生产环境的行为与代码路径不受任何影响。
    # !!! 严禁在生产环境设置为 true !!!
    preview_mode: bool = False

    # --- Database ---
    # 生产环境请使用真实的 MySQL 连接串，并通过安全的密钥管理服务注入，不要写入代码库。
    # 示例：mysql+aiomysql://user:password@host:3306/dbname
    # 预览模式（PREVIEW_MODE=true）下可替换为本地 SQLite 文件，不需要启动真实 MySQL，例如：
    # sqlite+aiosqlite:///./preview.db
    database_url: str = "mysql+aiomysql://root:root@localhost:3306/ai_content_mvp"

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- JWT ---
    # 生产环境必须替换为随机生成的高强度密钥（例如 openssl rand -hex 32），并通过密钥管理系统注入。
    jwt_secret_key: str = "CHANGE_ME_IN_PRODUCTION"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    # --- WeChat Mini Program ---
    # 生产环境需要在微信公众平台申请真实的 AppID / AppSecret，并通过密钥管理系统注入，
    # 严禁硬编码在代码或提交到版本库。
    wx_app_id: str = "YOUR_WX_APPID"
    wx_app_secret: str = "YOUR_WX_APPSECRET"
    wx_code2session_url: str = "https://api.weixin.qq.com/sns/jscode2session"

    # --- LLM ---
    # llm_provider: "mock"（默认，本地开发用）/ "deepseek" / "qwen"（生产环境按需实现）
    # 生产环境 llm_api_key 必须替换为真实的 DeepSeek / 通义千问 API Key，并通过密钥管理系统注入。
    llm_provider: str = "mock"
    llm_api_key: str = "YOUR_LLM_API_KEY"
    llm_api_base: str = "https://api.deepseek.com"
    llm_model: str = "deepseek-chat"

    # --- Content Audit (内容安全审核) ---
    # audit_provider: "mock"（默认，本地开发用，不做任何真实审核，全部放行）/ "wx"（生产环境，
    # 接入微信 security.msgSecCheck / security.mediaCheckAsync 真实接口）。
    # 生产环境上线前必须改为 "wx"，否则违规内容不会被拦截，属于微信小程序审核的强制要求。
    audit_provider: str = "mock"
    # 调用微信内容安全接口所需的 access_token 获取凑数：复用 wx_app_id / wx_app_secret 换取，
    # 具体换取与缓存刷新逻辑见 services/wx_service.py 中 get_access_token 的实现说明。
    wx_access_token_url: str = "https://api.weixin.qq.com/cgi-bin/token"

    # --- \u56fe\u7247\u7406\u89e3\uff08Image Understanding\uff0c\u7528\u4e8e\u8425\u9500\u6587\u6848\u751f\u6210\u7684\u524d\u7f6e\u6570\u636e\u51c6\u5907\u5c42\uff09 ---
    # image_understanding_provider: "mock"\uff08\u9ed8\u8ba4\uff0c\u672c\u5730\u5f00\u53d1\u7528\uff0c\u8fd4\u56de\u56fa\u5b9a\u793a\u4f8b\u7ed3\u679c\uff09/
    # "vlm"\uff08\u751f\u4ea7\u73af\u5883\uff0c\u63a5\u5165\u652f\u6301\u56fe\u7247\u7406\u89e3\u7684\u591a\u6a21\u6001\u5927\u6a21\u578b\uff0c\u4f8b\u5982\u901a\u4e49\u5343\u95ee VL\uff09\u3002
    image_understanding_provider: str = "mock"
    # \u751f\u4ea7\u73af\u5883 image_understanding_api_key \u5fc5\u987b\u66ff\u6362\u4e3a\u771f\u5b9eKey\uff0c\u5e76\u901a\u8fc7\u5bc6\u94a5\u7ba1\u7406\u7cfb\u7edf\u6ce8\u5165\uff0c
    # \u4e25\u7981\u786c\u7f16\u7801\u6216\u63d0\u4ea4\u5230\u7248\u672c\u5e93\u3002
    image_understanding_api_key: str = "YOUR_IMAGE_UNDERSTANDING_API_KEY"
    # \u793a\u4f8b\u4e3a\u517c\u5bb9OpenAI\u534f\u8bae\u7684\u63a5\u53e3\u5730\u5740\u5360\u4f4d\uff0c\u5b9e\u9645\u63a5\u5165\u65f6\u8bf7\u6539\u4e3a\u771f\u5b9e\u670d\u52a1\u5546\u7684API Base\u3002
    image_understanding_api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    image_understanding_model: str = "qwen-vl-plus"

    # --- \u6587\u4ef6\u5b58\u50a8\uff08\u5c0f\u7a0b\u5e8f\u56fe\u7247\u4e0a\u4f20\u7684\u843d\u5730\u5b58\u50a8\uff09 ---
    # file_storage_provider: "local"\uff08\u9ed8\u8ba4\uff0c\u672c\u5730\u5f00\u53d1\u7528\uff0c\u5b58\u5165 backend/uploads/ \u76ee\u5f55\uff09/
    # "oss"\uff08\u963f\u91cc\u4e91OSS\uff0c\u9700\u989d\u5916\u5b9e\u73b0\uff09/ "cos"\uff08\u817e\u8baf\u4e91COS\uff0c\u9700\u989d\u5916\u5b9e\u73b0\uff09\u3002
    # !!! \u751f\u4ea7\u73af\u5883\u5fc5\u987b\u5207\u6362\u4e3a "oss"/"cos"\uff0c\u5426\u5219\u5355\u673a\u672c\u5730\u78c1\u76d8\u5728\u591a\u5b9e\u4f8b/\u5bb9\u5668\u5316\u90e8\u7f72\u4e0b\u4e0d\u662f\u6301\u4e45\u5b58\u50a8 !!!
    file_storage_provider: str = "local"
    # \u4e0a\u4f20\u56fe\u7247\u5927\u5c0f\u9650\u5236\uff08MB\uff09\uff0c\u8d85\u8fc7\u5219\u62d2\u7edd\u3002
    upload_max_size_mb: int = 10

    # --- Credits ---
    credit_freeze_timeout_seconds: int = 300
    credit_freeze_scan_interval_seconds: int = 60
    max_enabled_skills_per_user: int = 10

    # --- WeChat Pay（微信支付 v3，会员订阅/积分充值下单与支付回调） ---
    # 生产环境必须替换为真实商户号，在微信支付商户平台「账户中心」获取，并通过密钥管理系统注入，
    # 严禁硬编码在代码或提交到版本库。
    wx_pay_mch_id: str = "YOUR_WX_PAY_MCH_ID"
    # 生产环境必须替换为真实商户 API 私钥文件（apiclient_key.pem）的部署路径，在微信支付商户平台
    # 「API安全」里申请/下载 API 证书后获得；私钥文件本身绝不能提交到代码库，建议通过密钥管理系统
    # 或部署时挂载的只读卷注入。
    wx_pay_mch_private_key_path: str = "/path/to/your/apiclient_key.pem"
    # 生产环境必须替换为真实商户API证书序列号，在微信支付商户平台「API安全」中查看。
    wx_pay_mch_cert_serial_no: str = "YOUR_WX_PAY_MCH_CERT_SERIAL_NO"
    # 生产环境必须替换为真实的 APIv3 密钥（32字节字符串），在微信支付商户平台「API安全 -> 设置APIv3
    # 密钥」中设置；用于解密支付回调报文（AES-256-GCM），同样不要硬编码，通过密钥管理系统注入。
    wx_pay_api_v3_key: str = "YOUR_WX_PAY_API_V3_KEY_32BYTES_PLACEHOLDER"
    # 微信支付平台证书路径，用于校验支付回调通知的签名，通过微信支付商户平台的「平台证书」下载工具
    # 获取（注意平台证书会定期轮换，需要建立证书更新机制）。生产环境必须替换为真实路径。
    wx_pay_platform_cert_path: str = "/path/to/your/wechatpay_platform_cert.pem"
    # 统一下单接口地址（JSAPI下单，小程序支付场景使用），官方固定地址，一般无需修改。
    wx_pay_jsapi_order_url: str = "https://api.mch.weixin.qq.com/v3/pay/transactions/jsapi"
    # 支付回调地址，必须是公网可访问的 HTTPS 地址，生产环境必须替换为真实域名
    # （并在微信支付商户平台的"统一下单"参数里传入，与此处保持一致）。
    wx_pay_notify_url: str = "https://your-backend-domain.example.com/api/pay/notify"

    # --- Orders（订单超时关闭） ---
    order_timeout_seconds: int = 1800  # 订单超时未支付自动关闭时间：默认30分钟
    order_timeout_scan_interval_seconds: int = 60

    # --- Video Generation（营销视频生成，真实的闭源商用API：可灵 / 即梦AI视频版 / Vidu 等） ---
    # video_generation_provider: "mock"（默认，本地开发用，不调用任何真实外部API，见
    # app/services/video_service.py 的 MockVideoGenerationService）/ "kling"（生产环境，接入
    # 可灵视频生成API示例骨架，若改用即梦AI视频版/Vidu等其他厂商，可新增对应子类后切换这个值）。
    video_generation_provider: str = "mock"
    # 生产环境必须替换为真实密钥，并通过安全的密钥管理系统（如 AWS Secrets Manager / Vault）
    # 注入，严禁硬编码在代码或 .env 并提交到版本库。
    video_generation_api_key: str = "YOUR_VIDEO_GENERATION_API_KEY"
    video_generation_api_base: str = "https://api.klingai.com"
    # 后台兜底任务（app/tasks/video_task_poller.py）批量扫描 pending/processing 状态
    # 视频生成任务的间隔秒数，用于覆盖"用户关闭小程序后不再主动轮询"的场景。
    video_task_poll_interval_seconds: int = 20

    # --- 运营管理后台（网页端，Jinja2服务端渲染，与小程序用户端API共用同一进程/同一套DB模型） ---
    # 管理后台会话Cookie的签名密钥，与 jwt_secret_key 是两把完全独立的密钥（故意不复用）：
    # 任何一方泄露都不会影响另一方，管理员会话也不可能被伪造成小程序用户的JWT，反之亦然。
    # 生产环境必须替换为随机生成的高强度密钥（例如 openssl rand -hex 32），并通过密钥管理
    # 系统注入，不要硬编码或提交到代码库。
    admin_session_secret_key: str = "CHANGE_ME_ADMIN_SESSION_SECRET_IN_PRODUCTION"
    # 管理后台会话Cookie的名称。
    admin_session_cookie_name: str = "admin_session"
    # 管理后台会话有效期（分钟），默认12小时，到期后需要重新登录。
    admin_session_expire_minutes: int = 60 * 12
    # 初始超级管理员账号（用户名固定为 admin）的默认密码，仅用于本地预览 / 首次部署初始化
    # 时一次性播种（见 app/db/seed_data.py 的 seed_super_admin_if_empty，密码会先哈希再入库，
    # 库里不会出现明文）。
    # !!! 生产环境部署后必须立即登录并修改该密码，绝不能长期使用这个人人可见的默认值 !!!
    admin_default_password: str = "admin123456"
    # 管理后台Cookie的 Secure 属性是否强制开启（仅HTTPS下才会发送该Cookie）。本地预览用HTTP
    # 访问，需要保持 false 才能登录成功；生产环境必须为 true（本项目在 app/admin/auth.py 里
    # 也会在 env=="production" 时自动打开，这里额外提供一个可显式覆盖的开关）。
    admin_cookie_force_secure: bool = False

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """返回缓存的 Settings 单例."""
    return Settings()


settings = get_settings()
