"""管理后台鉴权：密码哈希与管理员会话Cookie的签发/校验.

## 与小程序用户端鉴权的隔离关系

与 `app/core/security.py`（JWT签发/校验）、`app/core/deps.py`（`get_current_user`，从
`Authorization: Bearer <JWT>` 头解析普通用户）完全独立、互不可用：

- 小程序用户走 `Authorization: Bearer <JWT>`，面向小程序原生客户端调用，`sub` 是用户ID。
- 管理员走网页表单登录 + 服务端签发的会话Cookie，面向浏览器访问的运营后台页面。

两套凭证使用不同的签名密钥（`settings.jwt_secret_key` vs `settings.admin_session_secret_key`）、
不同的载荷结构、不同的传输方式（Header vs Cookie）、不同的校验函数（`decode_access_token`
vs `verify_session_cookie_value`）。即使拿到一个合法的管理员会话Cookie塞进 Authorization
头，`get_current_user` 也无法把它解析成有效JWT；反过来把JWT塞进Cookie，`get_current_admin`
一样会在HMAC签名校验这一步直接拒绝。二者在代码路径上没有任何共享的"万能令牌"。

## 会话机制选型说明（为什么不用 SessionMiddleware + itsdangerous）

本模块没有使用 `starlette.middleware.sessions.SessionMiddleware`（它依赖 itsdangerous 库），
而是用标准库 `hmac` + `hashlib.sha256` 自行实现了一个"HMAC签名Cookie"：

- Cookie取值 = base64url(JSON载荷) + "." + base64url(HMAC-SHA256签名)，载荷里带 `exp`
  过期时间戳；
- 校验时用 `hmac.compare_digest` 做常量时间比较防时序攻击，这与 itsdangerous 内部原理一致，
  同样是业界标准的"签名Cookie"做法，不是自造加密算法；
- 选择自实现而不是引入 itsdangerous 的原因：(1) 少一个运行依赖；(2) 签发/校验逻辑是纯函数，
  不依赖 Starlette 的 SessionMiddleware 应用上下文，可以被单独拎出来做单元测试（本次交付已
  对这两个函数做了独立自测，见交付说明）；(3) 载荷结构完全由本模块定义和控制，排查问题时
  "cookie里到底装了什么"一目了然。
- 代价：这是无状态签名Cookie，不能在到期前"服务端主动强制下线某个会话"——退出登录只是让
  浏览器删除Cookie，服务端并不维护一张"当前有效会话"的清单。如果未来需要"随时强制踢人下线/
  封禁后立刻失效"的能力，应该切换成会话表或 Redis 会话存储（按 session_id 查状态），而不是
  继续在这个无状态方案上打补丁。对运营后台这种内部低并发场景，当前方案的简单性是合理的权衡。

## 密码哈希说明

使用 `passlib` 的 `CryptContext(schemes=["bcrypt"])`：bcrypt 自带随机盐值，是专门设计用来
抵抗密码库泄露后离线暴力破解的慢哈希算法。管理员密码任何时候都只以 `password_hash` 的形式
存库，绝不会以明文形式出现在数据库、日志或代码里。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from fastapi import Depends, Request
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db
from app.models.admin import AdminUser

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """对明文密码做bcrypt哈希，返回可安全存库的哈希串（内含随机盐值，每次调用结果不同）."""
    return _pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """校验明文密码是否与库中哈希串匹配，匹配返回True，否则False（包括哈希格式损坏的情况）."""
    try:
        return _pwd_context.verify(password, password_hash)
    except ValueError:
        # passlib 对无法识别的哈希格式会抛 ValueError，这里按"校验不通过"处理，不让异常冒泡。
        return False


class AdminAuthRequiredError(Exception):
    """管理员未登录 / 会话失效 / 会话过期时抛出.

    由 `app/main.py` 注册的异常处理器统一捕获，转换成跳转到 `/admin/login` 的 303 重定向，
    这样所有受 `require_admin` 保护的页面都不需要各自写重定向逻辑。
    """


def _b64url_encode(raw: bytes) -> str:
    """url-safe base64 编码，并去掉末尾的 '=' 填充（Cookie里不需要它，减少无意义字符）."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    """`_b64url_encode` 的逆操作，先补齐被去掉的 '=' 填充再解码。"""
    padded = text + "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _sign(payload_b64: str) -> str:
    """对 base64 编码后的载荷做 HMAC-SHA256 签名，返回签名的 base64url 文本。"""
    digest = hmac.new(
        settings.admin_session_secret_key.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return _b64url_encode(digest)


def create_session_cookie_value(admin_id: int, username: str, role: str) -> str:
    """为登录成功的管理员签发一个带HMAC签名、带过期时间的会话Cookie取值。

    载荷里不放密码或密码哈希，只放用于识别身份与展示的最小信息；真正的权限判断仍以
    `admin_id` 查库得到的 `AdminUser.is_active` / `role` 为准（见 `get_current_admin`），
    即使载荷里的 `role` 被篡改也会在签名校验阶段直接失败，不影响实际权限判定。
    """
    payload = {
        "admin_id": admin_id,
        "username": username,
        "role": role,
        "exp": int(time.time()) + settings.admin_session_expire_minutes * 60,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{payload_b64}.{_sign(payload_b64)}"


def verify_session_cookie_value(value: str) -> dict | None:
    """校验并解析会话Cookie取值；签名不合法、载荷损坏、字段异常或已过期，统一返回 None。"""
    try:
        payload_b64, signature = value.split(".", 1)
    except ValueError:
        return None

    expected_signature = _sign(payload_b64)
    if not hmac.compare_digest(expected_signature, signature):
        return None

    try:
        payload = json.loads(_b64url_decode(payload_b64))
    except (ValueError, UnicodeDecodeError):
        return None

    if not isinstance(payload, dict):
        return None
    if not isinstance(payload.get("exp"), int) or payload["exp"] < int(time.time()):
        return None
    return payload


async def get_current_admin(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> AdminUser:
    """从请求Cookie中解析管理员会话，返回对应的 AdminUser；未登录/失效则抛出 AdminAuthRequiredError。

    注意：这里只读取 `settings.admin_session_cookie_name` 这个Cookie，完全不读取
    `Authorization` 头，因此普通用户的JWT不可能被这个依赖当作管理员凭证接受。
    """
    token = request.cookies.get(settings.admin_session_cookie_name)
    if not token:
        raise AdminAuthRequiredError()

    payload = verify_session_cookie_value(token)
    if payload is None:
        raise AdminAuthRequiredError()

    admin_id = payload.get("admin_id")
    result = await db.execute(select(AdminUser).where(AdminUser.id == admin_id))
    admin = result.scalar_one_or_none()
    if admin is None or not admin.is_active:
        raise AdminAuthRequiredError()
    return admin


# 对外统一叫 require_admin：语义上更贴近"保护这个页面必须要有管理员身份"，
# 与 `app/core/deps.py` 里 `get_current_user` 的FastAPI依赖命名风格保持一致。
require_admin = get_current_admin
