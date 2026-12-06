"""支付订单服务：创建订单、组装微信支付统一下单(JSAPI)参数、处理支付回调、超时订单扫描关闭.

密码学实现说明（必须真实可用，不是伪代码）：
- 微信支付 APIv3 要求用商户 API 私钥对请求/支付参数做 RSA-SHA256（PKCS#1 v1.5）签名；
- 微信支付 APIv3 回调报文使用 AES-256-GCM 对称加密，必须用商户在微信支付后台设置的 APIv3 密钥解密；
- 以上两段算法用 `cryptography` 库实现，是本文件里唯一"没有商户真实密钥也必须保证逻辑正确"的部分，
  可以用临时生成的密钥对/随机密钥独立自测（见本仓库 `scripts/` 或单测里对
  `sign_rsa_sha256` / `verify_rsa_sha256` / `aes_256_gcm_encrypt` / `aes_256_gcm_decrypt` 的自测）。

并发安全设计（与 app/services/credit_service.py 保持同样的写法）：
- 支付回调处理使用 Redis 分布式锁（按 order_id 粒度）+ 数据库行锁（`with_for_update()`）+
  订单状态机（pending -> paid 单向迁移）三重保护，防止微信支付的重试通知造成重复加积分。
  这与 credit_service.py 用 CreditFreeze.status 做状态机防重的思路完全一致：
  由"业务实体自身的状态"作为幂等判断依据，而不是在 CreditLedger 上另开一套去重键。
- 真正执行"加余额 + 写流水"的动作委托给 `CreditService.grant_recharge_credits`
  （见 credit_service.py 新增方法），复用其 user 行锁 + Redis 锁的并发安全写法。
"""
import base64
import json
import logging
import os
import secrets
import time
from datetime import datetime, timedelta

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509 import load_pem_x509_certificate
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.plans import get_plan
from app.models.order import Order
from app.services.credit_service import CreditService

logger = logging.getLogger(__name__)


class PlanNotFoundError(Exception):
    """套餐不存在."""


class OrderNotFoundError(Exception):
    """订单不存在."""


class OrderStateError(Exception):
    """订单当前状态不允许执行该操作."""


class InvalidWxPayNotifySignatureError(Exception):
    """微信支付回调签名校验失败，可能是伪造请求."""


# ============================================================================
# 独立、可自测的密码学算法实现：RSA-SHA256 签名/验签、AES-256-GCM 加密/解密。
# 这些函数不依赖 settings 里的具体商户密钥，方便单独编写自测用例验证算法本身没有bug。
# ============================================================================


def sign_rsa_sha256(private_key_pem: bytes, message: str) -> str:
    """用商户 API 私钥对 message 做 RSA-SHA256（PKCS#1 v1.5）签名，返回 base64 编码后的签名串.

    这是微信支付 APIv3 签名算法的核心步骤：无论是构造请求头 Authorization，还是构造小程序
    wx.requestPayment 所需的 paySign，底层签名算法完全相同，只是待签名字符串（message）的
    拼接规则不同（见 `_build_api_sign_message` / `_build_miniprogram_sign_message`）。
    """
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    signature = private_key.sign(message.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
    return base64.b64encode(signature).decode("utf-8")


def verify_rsa_sha256(public_key_pem: bytes, message: str, signature_b64: str) -> bool:
    """用公钥（或微信支付平台证书中的公钥）校验 RSA-SHA256 签名，验证通过返回 True."""
    public_key = serialization.load_pem_public_key(public_key_pem)
    signature = base64.b64decode(signature_b64)
    try:
        public_key.verify(signature, message.encode("utf-8"), padding.PKCS1v15(), hashes.SHA256())
        return True
    except InvalidSignature:
        return False


def aes_256_gcm_encrypt(api_v3_key: str, nonce: str, plaintext: str, associated_data: str = "") -> str:
    """AES-256-GCM 加密，返回 base64 编码的密文（末尾包含16字节GCM认证标签）.

    业务代码不会调用这个函数（微信支付只会给我们发加密后的回调，不需要我们自己加密），
    这里提供它纯粹是为了能独立写自测：加密一段明文再用 `aes_256_gcm_decrypt` 解密回来，
    验证解密算法实现本身没有bug。
    """
    aesgcm = AESGCM(api_v3_key.encode("utf-8"))
    ciphertext = aesgcm.encrypt(nonce.encode("utf-8"), plaintext.encode("utf-8"), associated_data.encode("utf-8"))
    return base64.b64encode(ciphertext).decode("utf-8")


def aes_256_gcm_decrypt(api_v3_key: str, nonce: str, ciphertext_b64: str, associated_data: str = "") -> str:
    """AES-256-GCM 解密微信支付回调报文中 resource.ciphertext，返回解密后的 JSON 字符串明文.

    微信支付 v3 回调报文规则：
    - key: APIv3 密钥，32字节 UTF-8 字符串（settings.wx_pay_api_v3_key）；
    - nonce: resource.nonce（初始化向量/随机串）；
    - associated_data: resource.associated_data（关联数据，参与AEAD完整性校验但不加密）；
    - ciphertext: resource.ciphertext，base64编码；解码后的字节串**末尾16字节就是GCM认证标签
      (tag)**，`cryptography` 的 AESGCM.decrypt 要求 ciphertext 参数本身包含这个尾部tag，
      不需要业务代码手动拆分 tag 和真正的密文。
    """
    aesgcm = AESGCM(api_v3_key.encode("utf-8"))
    ciphertext = base64.b64decode(ciphertext_b64)
    plaintext = aesgcm.decrypt(nonce.encode("utf-8"), ciphertext, associated_data.encode("utf-8"))
    return plaintext.decode("utf-8")


class PaymentService:
    """订单创建 / 微信支付下单参数组装 / 支付回调处理 / 超时订单关闭核心服务."""

    LOCK_PREFIX = "lock:order:pay:"
    LOCK_TIMEOUT_SECONDS = 10

    def __init__(self, db: AsyncSession, redis: Redis):
        self.db = db
        self.redis = redis

    # ------------------------------------------------------------------
    # 1. 创建订单
    # ------------------------------------------------------------------

    async def create_order(self, user_id: int, plan_id: int) -> Order:
        """创建一个状态为 pending 的订单记录."""
        plan = get_plan(plan_id)
        if plan is None:
            raise PlanNotFoundError(f"套餐不存在: plan_id={plan_id}")

        order = Order(
            user_id=user_id,
            product_type="会员",
            product_id=plan.plan_id,
            amount=plan.amount,
            pay_channel="wechat",
            status="pending",
        )
        self.db.add(order)
        await self.db.commit()
        await self.db.refresh(order)
        return order

    # ------------------------------------------------------------------
    # 2. 组装微信支付统一下单(JSAPI)参数
    # ------------------------------------------------------------------

    async def build_wx_pay_params(self, order: Order, openid: str) -> dict:
        """调用微信支付APIv3统一下单(JSAPI)接口，返回小程序 wx.requestPayment 所需的五个参数.

        PREVIEW_MODE=true 时走占位路径（没有真实商户号/私钥，不会也不应该调用真实微信接口）；
        非预览模式下走完整真实流程：构造请求 -> RSA-SHA256 签名 -> 调用统一下单接口拿 prepay_id
        -> 再对小程序支付参数做一次 RSA-SHA256 签名得到 paySign。
        """
        if settings.preview_mode:
            return self._build_preview_pay_params(order)

        private_key_pem = self._load_private_key_bytes()

        body = {
            "appid": settings.wx_app_id,
            "mchid": settings.wx_pay_mch_id,
            "description": self._order_description(order),
            "out_trade_no": str(order.id),
            "notify_url": settings.wx_pay_notify_url,
            "amount": {"total": order.amount, "currency": "CNY"},
            "payer": {"openid": openid},
        }
        body_json = json.dumps(body, ensure_ascii=False, separators=(",", ":"))

        timestamp = str(int(time.time()))
        nonce_str = secrets.token_hex(16)
        url_path = "/v3/pay/transactions/jsapi"
        sign_message = self._build_api_sign_message("POST", url_path, timestamp, nonce_str, body_json)
        signature = sign_rsa_sha256(private_key_pem, sign_message)

        authorization = (
            f'WECHATPAY2-SHA256-RSA2048 mchid="{settings.wx_pay_mch_id}",'
            f'nonce_str="{nonce_str}",signature="{signature}",timestamp="{timestamp}",'
            f'serial_no="{settings.wx_pay_mch_cert_serial_no}"'
        )
        headers = {
            "Authorization": authorization,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(settings.wx_pay_jsapi_order_url, headers=headers, content=body_json)
            data = resp.json()

        if resp.status_code != 200 or "prepay_id" not in data:
            raise RuntimeError(f"微信支付统一下单失败: status={resp.status_code}, body={data}")
        prepay_id = data["prepay_id"]

        pay_timestamp = str(int(time.time()))
        pay_nonce_str = secrets.token_hex(16)
        package = f"prepay_id={prepay_id}"
        pay_sign_message = self._build_miniprogram_sign_message(
            settings.wx_app_id, pay_timestamp, pay_nonce_str, package
        )
        pay_sign = sign_rsa_sha256(private_key_pem, pay_sign_message)

        return {
            "timeStamp": pay_timestamp,
            "nonceStr": pay_nonce_str,
            "package": package,
            "signType": "RSA",
            "paySign": pay_sign,
        }

    @staticmethod
    def _build_api_sign_message(method: str, url_path: str, timestamp: str, nonce_str: str, body: str) -> str:
        """构造调用微信支付API请求时 Authorization 头所需的待签名字符串.

        规则（微信支付APIv3官方规则）：
            {HTTP方法}\n{URL路径(含query，此处JSAPI下单接口无query)}\n{时间戳}\n{随机串}\n{请求体}\n
        """
        return f"{method}\n{url_path}\n{timestamp}\n{nonce_str}\n{body}\n"

    @staticmethod
    def _build_miniprogram_sign_message(app_id: str, timestamp: str, nonce_str: str, package: str) -> str:
        """构造小程序端调起支付(wx.requestPayment)所需 paySign 的待签名字符串.

        规则（微信支付APIv3官方规则）：
            {小程序appid}\n{时间戳}\n{随机串}\n{package}\n
        """
        return f"{app_id}\n{timestamp}\n{nonce_str}\n{package}\n"

    @staticmethod
    def _order_description(order: Order) -> str:
        plan = get_plan(order.product_id)
        return plan.name if plan else f"订单{order.id}"

    @staticmethod
    def _load_private_key_bytes() -> bytes:
        path = settings.wx_pay_mch_private_key_path
        if not path or not os.path.exists(path):
            raise RuntimeError(
                "未配置真实的微信支付商户API私钥文件(wx_pay_mch_private_key_path)，"
                "生产环境必须替换为真实路径，详见 backend/README.md 「支付订单模块」小节。"
            )
        with open(path, "rb") as f:
            return f.read()

    def _build_preview_pay_params(self, order: Order) -> dict:
        """PREVIEW_MODE 下的占位支付参数.

        不会调用真实微信支付统一下单接口（本地预览没有真实商户号/私钥，调用也必定失败）。
        返回字段的形状（五个字段名）与真实接口完全一致，方便前端联调展示支付弹窗之前的UI流程，
        但这里的值都是明显不可用的占位字符串，**不能**真的用来调起 uni.requestPayment。
        预览模式下请改用 `POST /api/orders/{id}/mock-pay` 完整走通
        "创建订单 -> 模拟支付成功 -> 积分到账"链路，而不要依赖这里的占位参数去调用真实支付API。
        """
        return {
            "timeStamp": str(int(time.time())),
            "nonceStr": secrets.token_hex(8),
            "package": f"prepay_id=PREVIEW_FAKE_PREPAY_{order.id}",
            "signType": "RSA",
            "paySign": "PREVIEW_MODE_FAKE_SIGNATURE_NOT_FOR_REAL_PAYMENT",
        }

    # ------------------------------------------------------------------
    # 3. 处理微信支付回调通知
    # ------------------------------------------------------------------

    async def handle_pay_notify(self, raw_body: bytes, headers: dict) -> dict:
        """处理微信支付回调通知：验签 -> AES-256-GCM解密 -> 更新订单 -> 积分到账.

        返回值是要原样序列化返回给微信服务器的JSON（{"code": "SUCCESS", "message": "成功"}），
        微信支付服务器只认返回 HTTP 200 + 这个结构才算通知接收成功，否则会按退避策略重试通知
        （最多持续约24小时），这也是为什么这里的入账逻辑必须做幂等保护。
        """
        self._verify_notify_signature(raw_body, headers)

        notify_body = json.loads(raw_body.decode("utf-8"))
        resource = notify_body.get("resource", {})
        plaintext = aes_256_gcm_decrypt(
            api_v3_key=settings.wx_pay_api_v3_key,
            nonce=resource.get("nonce", ""),
            ciphertext_b64=resource.get("ciphertext", ""),
            associated_data=resource.get("associated_data", ""),
        )
        payload = json.loads(plaintext)

        out_trade_no = payload.get("out_trade_no")
        transaction_id = payload.get("transaction_id")
        trade_state = payload.get("trade_state")

        if trade_state != "SUCCESS" or not out_trade_no:
            logger.info("收到微信支付回调但trade_state非SUCCESS或缺少out_trade_no: %s", payload)
            return {"code": "SUCCESS", "message": "成功"}

        await self._mark_order_paid_and_grant_credits(int(out_trade_no), transaction_id)
        return {"code": "SUCCESS", "message": "成功"}

    def _verify_notify_signature(self, raw_body: bytes, headers: dict) -> None:
        """校验微信支付回调签名，防止伪造回调请求.

        微信支付v3回调签名规则：
            待签名串 = f"{timestamp}\\n{nonce}\\n{body}\\n"
        其中 timestamp / nonce / signature 均来自请求头 Wechatpay-Timestamp / Wechatpay-Nonce /
        Wechatpay-Signature，body 为**原始请求体字节串**（未经任何解析/格式化，必须与微信服务器
        计算签名时使用的字节完全一致，所以调用方必须把路由层读到的原始 bytes 传进来，不能先 json
        解析再 dumps 回去）。签名使用微信支付**平台证书**（不是商户自己的证书）中的公钥校验。

        生产环境必须配置真实的平台证书（wx_pay_platform_cert_path，通过微信支付商户平台的
        "平台证书"下载工具获取，并建立定期轮换机制）；未配置时（包括 PREVIEW_MODE 本地联调，
        此时没有真实证书可用）这里只记录警告日志并放行，不中断流程方便本地测试，但生产部署前
        必须确保该文件存在且有效，否则存在"支付回调被伪造，攻击者可随意触发积分到账"的安全风险。
        """
        cert_path = settings.wx_pay_platform_cert_path
        if settings.preview_mode or not cert_path or not os.path.exists(cert_path):
            logger.warning(
                "未配置微信支付平台证书(wx_pay_platform_cert_path)，跳过回调签名校验，"
                "该分支只应在 PREVIEW_MODE 或本地联调时出现，生产环境必须配置真实证书"
            )
            return

        timestamp = headers.get("wechatpay-timestamp", "")
        nonce = headers.get("wechatpay-nonce", "")
        signature = headers.get("wechatpay-signature", "")
        message = f"{timestamp}\n{nonce}\n{raw_body.decode('utf-8')}\n"

        with open(cert_path, "rb") as f:
            cert = load_pem_x509_certificate(f.read())
        public_key_pem = cert.public_key().public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        if not verify_rsa_sha256(public_key_pem, message, signature):
            raise InvalidWxPayNotifySignatureError("微信支付回调签名校验失败，可能是伪造请求")

    async def _mark_order_paid_and_grant_credits(self, order_id: int, transaction_id: str | None) -> None:
        """在 Redis 锁 + 数据库行锁下，把订单置为 paid 并发放对应套餐的赠送积分.

        幂等保护（应对微信支付回调重试，同一笔支付可能通知多次）：
        - Redis 分布式锁按 order_id 粒度串行化同一订单的并发回调处理；
        - 拿到锁后用 `with_for_update()` 行锁重新读一次订单，若已经是 paid 状态，直接返回，
          不会重复发放积分——这与 credit_service.py 里 `settle_credits` / `release_credits`
          检查 `freeze.status` 阻止重复结算/释放的做法是同一套思路：拿业务实体自身的状态机
          当作幂等判断依据，而不是另开一个专门的去重表。
        """
        lock = self.redis.lock(
            f"{self.LOCK_PREFIX}{order_id}",
            timeout=self.LOCK_TIMEOUT_SECONDS,
            blocking_timeout=5,
        )
        acquired = await lock.acquire()
        if not acquired:
            raise RuntimeError("获取订单锁超时，等待微信支付下一次重试回调")

        order_user_id: int | None = None
        bonus_credits = 0
        plan_name = ""
        order_pk = order_id
        try:
            result = await self.db.execute(select(Order).where(Order.id == order_id).with_for_update())
            order = result.scalar_one_or_none()
            if order is None:
                logger.warning("支付回调对应的订单不存在: order_id=%s", order_id)
                return
            if order.status == "paid":
                # 幂等：微信支付回调有重试机制，同一笔支付可能通知多次，这里直接返回，不重复加积分。
                logger.info("订单已是paid状态，忽略重复的支付回调: order_id=%s", order_id)
                return

            plan = get_plan(order.product_id)
            bonus_credits = plan.bonus_credits if plan else 0
            plan_name = plan.name if plan else "会员套餐"
            order_user_id = order.user_id
            order_pk = order.id

            order.status = "paid"
            order.wx_transaction_id = transaction_id
            order.paid_at = datetime.utcnow()
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            raise
        finally:
            await lock.release()

        if order_user_id is not None and bonus_credits > 0:
            credit_service = CreditService(self.db, self.redis)
            await credit_service.grant_recharge_credits(
                user_id=order_user_id,
                amount=bonus_credits,
                remark=f"购买{plan_name}赠送积分，订单号{order_pk}",
            )

    # ------------------------------------------------------------------
    # 4. PREVIEW_MODE 专用：模拟支付成功（跳过真实微信支付）
    # ------------------------------------------------------------------

    async def mock_pay(self, order_id: int) -> Order:
        """PREVIEW_MODE 专用：直接把订单置为 paid 并触发积分到账，不经过真实微信支付.

        !!! 仅 PREVIEW_MODE=true 时可调用（由 app/api/orders.py 路由层拦截，生产环境该接口
        必须被禁用或彻底删除，绝不能出现在生产部署中，否则等于任何人都能免费"充值成功"）。
        """
        if not settings.preview_mode:
            raise RuntimeError("mock_pay 仅能在 PREVIEW_MODE=true 时调用")

        fake_transaction_id = f"PREVIEW_MOCK_{order_id}_{int(time.time())}"
        await self._mark_order_paid_and_grant_credits(order_id, fake_transaction_id)

        result = await self.db.execute(select(Order).where(Order.id == order_id))
        order = result.scalar_one_or_none()
        if order is None:
            raise OrderNotFoundError(f"订单不存在: order_id={order_id}")
        return order

    # ------------------------------------------------------------------
    # 5. 超时未支付订单自动关闭（供后台定时任务调用）
    # ------------------------------------------------------------------

    async def scan_and_close_timeout_orders(self) -> int:
        """扫描超过 order_timeout_seconds（默认30分钟）仍为 pending 状态的订单，标记为 closed.

        写法参考 credit_service.py 里 `scan_and_release_timeout_freezes` 的后台扫描任务思路，
        但这里用一条带 WHERE 条件的原子 UPDATE 语句（而不是先 SELECT 再逐条改字段再 commit），
        好处是 "只有在 UPDATE 执行的那一刻，数据库里该行状态仍是 pending" 才会被真正改成 closed；
        如果支付回调恰好在扫描任务读到这批订单之后、UPDATE之前已经把某一行改成了 paid 并提交，
        UPDATE 的 WHERE status='pending' 条件就不会再匹配到那一行，不会把一个已支付的订单误关闭。

        返回本次关闭的订单数量。
        """
        timeout_at = datetime.utcnow() - timedelta(seconds=settings.order_timeout_seconds)
        stmt = (
            update(Order)
            .where(Order.status == "pending", Order.created_at < timeout_at)
            .values(status="closed")
        )
        result = await self.db.execute(stmt)
        await self.db.commit()
        return result.rowcount or 0
