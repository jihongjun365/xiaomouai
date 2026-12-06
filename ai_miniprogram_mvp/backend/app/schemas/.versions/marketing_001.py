"""营销文案生成相关 Pydantic 模型。"""
from pydantic import BaseModel, Field


class UrlAnalyzeRequest(BaseModel):
    """URL品牌信息抓取请求体。"""

    url: str


class ImageAnalyzeRequest(BaseModel):
    """图片理解分析请求体。"""

    image_url: str


class BrandInfoOut(BaseModel):
    """BrandInfo 的API输出模型（字段与 url_fetch_service.BrandInfo 一一对应）。"""

    title: str
    description: str | None = None
    main_image_urls: list[str] = Field(default_factory=list)
    detected_category: str | None = None
    raw_text_snippet: str = ""


class ProductImageInfoOut(BaseModel):
    """ProductImageInfo 的API输出模型（字段与 image_understanding_service.ProductImageInfo 一一对应）。"""

    detected_objects: list[str] = Field(default_factory=list)
    suggested_selling_points: list[str] = Field(default_factory=list)
    description: str = ""


class GenerateCopyRequest(BaseModel):
    """营销文案生成请求体：url / image_url 均可选，至少应提供 user_input。"""

    url: str | None = None
    image_url: str | None = None
    user_input: str
    style: str | None = None
