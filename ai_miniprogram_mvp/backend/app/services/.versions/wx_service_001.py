"""微信小程序相关服务封装（code2session 等）."""
import httpx

from app.core.config import settings


class WxService:
    """封装微信 code2session 等接口调用.

    生产环境注意事项：
    - wx_app_id / wx_app_secret 必须从安全的密钥管理服务读取，禁止硬编码或提交到代码库。
    - 需要处理微信返回的 errcode（如 40029 code无效，45011 频率限制等），并做好重试/报警。
    """

    async def code2session(self, code: str) -> dict:
        """调用微信 code2session 接口，用小程序端 wx.login 返回的 code 换取 openid/session_key.

        当 wx_app_id 仍是默认占位值时，走本地 Mock 分支，方便不配置真实微信凭据也能跑通整个项目。
        """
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


wx_service = WxService()
