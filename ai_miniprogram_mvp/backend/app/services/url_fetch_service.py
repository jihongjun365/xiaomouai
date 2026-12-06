"""URL内容抓取服务：抓取品牌活动页/商品详情页URL，提取标题、描述、主图、品类等信息，
作为营销文案生成的前置数据准备层之一。

!!! 生产环境网络访问提示 !!!
小程序后端服务器要对任意外部URL发起HTTP请求（即本模块做的事），在很多企业生产环境里
并不是"默认可用"的能力：
  1. 云主机/容器默认可能只允许访问内网或经过审批的出网白名单域名，直接访问任意公网URL
     可能被安全组/NAT网关拦截；
  2. 即使出网策略允许，直接把用户传入的任意URL交给后端发起请求也存在SSRF风险（例如
     用户传入指向内网地址 169.254.x.x / 10.x.x.x / 127.0.0.1 的"URL"，诱导后端访问内部
     服务），生产环境接入前必须补充目标地址的安全校验（禁止私有/内网IP、禁止重定向到
     内网地址等），本模块当前仅做最小可用实现，未包含该层防护；
  3. 如果以上限制存在，生产环境通常的做法是：让后端请求统一经过一个"抓取代理/爬虫网关"
     服务转发（该网关再对接出网白名单/限流/IP轮换策略），这里只需要把 httpx.AsyncClient
     的 base_url 或 proxies 参数指向该网关即可，不需要改动本模块的解析逻辑。

本服务不提供Mock实现：抓取网页本身不依赖任何业务方的密钥，使用 httpx 直接请求即可在
本地联调，必要时可用本地HTML文件或测试用的公开URL验证；HTML解析逻辑（不涉及网络）可以
完全离线用字符串单测覆盖。
"""
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from html.parser import HTMLParser

from app.core.config import settings

logger = logging.getLogger(__name__)

# HTML解析时判定正文摘要长度的上限（字符数）。
RAW_TEXT_SNIPPET_MAX_CHARS = 500

# 一个非常粗糙的品类识别启发式：按标题/描述中出现的关键词匹配候选品类。
# 生产环境应替换为更可靠的方案，例如接入电商类目体系/类目预测模型，或直接让大模型
# 根据标题、描述做零样本分类，这里仅作为无额外依赖的占位实现。
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "美妆个护": ["面霜", "口红", "护肤", "美妆", "精华", "洗面奶", "香水"],
    "服饰鞋包": ["连衣裙", "T恤", "卫衣", "外套", "牛仔裤", "运动鞋", "包包", "箱包"],
    "食品饮料": ["零食", "坚果", "饮料", "茶叶", "咖啡", "生鲜", "美食"],
    "数码电器": ["手机", "耳机", "电脑", "智能", "数码", "家电", "充电"],
    "母婴亲子": ["母婴", "婴儿", "奶粉", "儿童", "玩具"],
    "家居生活": ["家居", "家具", "收纳", "床品", "厨具"],
}


def _guess_category(title: str, description: str) -> str | None:
    """基于标题/描述中的关键词，粗略猜测商品/内容品类，匹配不到时返回None。"""
    haystack = f"{title} {description}"
    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(keyword in haystack for keyword in keywords):
            return category
    return None


@dataclass
class BrandInfo:
    """从URL页面提取出的品牌/商品信息，供营销文案生成Prompt使用。"""

    title: str
    description: str | None
    main_image_urls: list[str] = field(default_factory=list)
    detected_category: str | None = None
    raw_text_snippet: str = ""


class UrlFetchError(Exception):
    """URL抓取或解析失败时抛出，携带对用户/调用方有意义的错误信息。"""


class _BrandInfoHTMLParser(HTMLParser):
    """基于标准库 html.parser 实现的极简HTML解析器。

    只提取营销文案生成所需的最小信息集合：
    - <title> 标签文本
    - <meta name="description"> / <meta property="og:description"> 作为描述
    - <meta property="og:image"> （以及 og:image:url）作为主图候选
    - 正文可见文本的前 RAW_TEXT_SNIPPET_MAX_CHARS 个字符，跳过 <script>/<style> 内容

    不使用BeautifulSoup等第三方库，保持依赖最小化。
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._title_parts: list[str] = []
        self._in_title = False
        self._skip_stack: list[str] = []  # 记录当前嵌套的 script/style，跳过其中的文本
        self._body_text_parts: list[str] = []
        self._body_text_len = 0

        self.description: str | None = None
        self.og_images: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {k: v for k, v in attrs if v is not None}
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            name = (attrs_dict.get("name") or "").strip().lower()
            prop = (attrs_dict.get("property") or "").strip().lower()
            content = (attrs_dict.get("content") or "").strip()
            if not content:
                return
            if name == "description" and self.description is None:
                self.description = content
            elif prop == "og:description" and self.description is None:
                self.description = content
            elif prop in ("og:image", "og:image:url"):
                self.og_images.append(content)
        elif tag in ("script", "style"):
            self._skip_stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag in ("script", "style") and self._skip_stack and self._skip_stack[-1] == tag:
            self._skip_stack.pop()

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
            return
        if self._skip_stack:
            return
        if self._body_text_len >= RAW_TEXT_SNIPPET_MAX_CHARS:
            return
        stripped = data.strip()
        if stripped:
            self._body_text_parts.append(stripped)
            self._body_text_len += len(stripped)

    @property
    def title(self) -> str:
        return "".join(self._title_parts).strip()

    @property
    def snippet(self) -> str:
        return " ".join(self._body_text_parts)[:RAW_TEXT_SNIPPET_MAX_CHARS]


class UrlContentService(ABC):
    """URL内容抓取服务抽象基类。"""

    @abstractmethod
    async def fetch_brand_info(self, url: str) -> BrandInfo:
        """抓取给定URL并提取品牌/商品信息。失败时抛出 UrlFetchError。"""
        ...


class HttpUrlContentService(UrlContentService):
    """真实实现：用 httpx 请求URL，再用标准库 html.parser 解析关键信息。"""

    TIMEOUT_SECONDS = 10.0
    # 避免抓到异常巨大的页面耗尽内存/解析时间，只读取前若干字节做解析（对提取
    # title/meta/正文摘要这类"头部信息"完全够用）。
    MAX_CONTENT_BYTES = 2 * 1024 * 1024  # 2MB

    async def fetch_brand_info(self, url: str) -> BrandInfo:
        import httpx  # 局部import，保持与 llm_service.py 一致的风格，减少模块级强依赖

        try:
            async with httpx.AsyncClient(timeout=self.TIMEOUT_SECONDS, follow_redirects=True) as client:
                resp = await client.get(url)
        except httpx.TimeoutException as exc:
            raise UrlFetchError(f"请求URL超时（{self.TIMEOUT_SECONDS}秒）: {url}") from exc
        except httpx.HTTPError as exc:
            raise UrlFetchError(f"请求URL失败: {url}，原因: {exc}") from exc

        if resp.status_code >= 400:
            raise UrlFetchError(f"URL返回异常状态码 {resp.status_code}: {url}")

        content_type = resp.headers.get("content-type", "")
        if "text/html" not in content_type.lower():
            raise UrlFetchError(f"目标URL返回的不是HTML内容（content-type={content_type or '未知'}），暂不支持解析: {url}")

        # resp.text 已按响应头/猜测的编码解码为str，这里再按字符数做一次截断兜底。
        html_text = resp.text[: self.MAX_CONTENT_BYTES]
        return self._parse_html(html_text, url)

    def _parse_html(self, html_text: str, url: str) -> BrandInfo:
        """解析逻辑独立成方法，方便离线单测（不依赖网络）直接调用。"""
        parser = _BrandInfoHTMLParser()
        try:
            parser.feed(html_text)
        except Exception as exc:  # html.parser在极端畸形HTML下理论上可能抛异常，兜底降级而不是整体崩溃
            logger.warning("HTML解析过程中出现异常，将返回已提取到的部分结果: %s", exc)

        title = parser.title or url
        category = _guess_category(title, parser.description or "")

        return BrandInfo(
            title=title,
            description=parser.description,
            main_image_urls=parser.og_images,
            detected_category=category,
            raw_text_snippet=parser.snippet,
        )


def get_url_content_service() -> UrlContentService:
    """返回当前启用的URL内容抓取服务实现。

    当前仅有真实实现（HttpUrlContentService），保留此工厂函数是为了与
    llm_service.get_llm_service() / audit_service.get_audit_service() 的调用方式保持一致，
    方便未来按 settings 中的某个 provider 配置切换（例如接入统一抓取代理网关时）。
    """
    _ = settings  # 占位引用，未来可根据 settings 中的代理/白名单配置调整客户端构造方式
    return HttpUrlContentService()
