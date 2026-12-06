"""运营管理后台管理员账号表 ORM 模型.

与 `app/models/user.py` 里的小程序用户是完全独立的一套账号体系：管理员通过网页表单登录
运营后台（见 `app/admin/`），走会话Cookie鉴权（见 `app/core/admin_auth.py`），不与小程序
用户的微信登录/JWT体系混用——任何一方的凭证都无法被当作另一方使用，详见
`app/core/admin_auth.py` 模块文档。
"""
from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin
from app.models.types import BigIntPK


class AdminUser(Base, TimestampMixin):
    """运营管理后台的管理员账号.

    role 取值：
    - super_admin：超级管理员，当前实现未做比 operator 更强的页面级限制，预留此字段供
      后续扩展（例如限制 operator 不能新增/删除管理员账号、不能修改他人密码）。
    - operator：普通运营人员。

    密码只存 `password_hash`（bcrypt 哈希，见 `app/core/admin_auth.hash_password`），
    数据库中任何时候都不会出现明文密码。
    """

    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="operator", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
