"""微信小程序相关服务封装（code2session 等）."""
import hashlib

import httpx

from app.core.config import settings


class WxService:
    """封装微信 code2session 等接口调用.

    生产环境注意事项：
    - wx_app_id / wx_app_secret 必须从安全的密钥管理服务读取，严禁硬编码或提交到代码库。
    - 需要处理微信返回的 errcode（如 40029 code无效，45011 频率限制等），并做好重试/报警。
    """

    async def code2session(self, code: str) -> dict:
        """调用微信 code2session 接口，用小程序端 wx.login 返回的 code 换取 openid/session_key.

        PREVIEW_MODE=true 时优先走预览专用分支（`_preview_code2session`），跳过真实微信接口
        调用；否则当 wx_app_id 仍是默认占位值时，走本地 Mock 分支，方便不配置真实微信凭证
        也能跑通整个项目。
        """
        if settings.preview_mode:
            return self._preview_code2session(code)

        if settings.wx_app_id == "YOUR_WX_APPID":
            # ------- MOCK 实现：仅用于本地开发/跑通流程，严禁用于生产环境 -------
            return {
                "openid": f"mock_openid_{code}",
                "session_key": "mock_session_key",
                "unionid": None,
            }

        # ------- 生产环境：真实调用微信 code2session 接口 -------
        # 需要在 .env 中配置真实的 wx_app_id / wx_app_secret（生产环境请从密钥管理系统注入）。
        params = {
            "appid": settings.wx_app_id,
            "secret": settings.wx_app_secret,
            "js_code": code,
            "grant_type": "authorization_code",
        }
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(settings.wx_code2session_url, params=params)
            data = resp.json()
        if "errcode" in data and data["errcode"] != 0:
            raise RuntimeError(f"微信 code2session 调用失败: {data}")
        return data

    @staticmethod
    def _preview_code2session(code: str) -> dict:
        """预览模式专用：用 code 的确定性哈希生成稳定假 openid，不调用任何真实微信接口。

        同一个 code 每次调用都会得到完全相同的 openid，方便本地反复测试登录/鉴权流程；
        换到的 openid 之后仍会走 app/api/auth.py 中完整的「查找或创建用户」真实逻辑，不走
        任何捷径。仅在 settings.preview_mode 为 True 时才会被调用，PREVIEW_MODE=false
        （默认）时该方法完全不会被执行，不影响生产 / 普通本地 Mock 行为。
        """
        digest = hashlib.sha256(f"preview-openid::{code}".encode("utf-8")).hexdigest()[:24]
        return {
            "openid": f"preview_{digest}",
            "session_key": "preview_session_key",
            "unionid": None,
        }


wx_service = WxService()
