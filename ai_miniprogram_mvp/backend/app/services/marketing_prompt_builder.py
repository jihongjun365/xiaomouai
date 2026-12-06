"""营销内容 Prompt 组装工具。

本文件在"营销视频生成任务队列"开发时创建，用于把用户输入 + 素材来源 + 风格要求组装成最终
交给 AI（文本/图文/视频生成）使用的 Prompt。写之前已用 ripgrep / fdfind 检查过
artifacts/ai_miniprogram_mvp/backend/app/services/marketing_prompt_builder.py 当时不存在，
所以这里直接实现一个最小可用版本，避免阻塞视频生成任务队列的开发；若后续"营销文案/图文生成"
模块的并行任务已经创建了更完整的版本，合并时请以更完整的版本为准，但务必保留下面
`build_video_prompt` 这个视频生成场景专用的组装函数（调用方：app/api/video_generation.py）。

补充说明（后续协作时发现）：app/api/marketing.py（营销文案生成路由）在并行开发中落地后，
依赖本文件提供 `build_marketing_copy_prompt`，这里一并补上，避免该路由 import 失败。
为保持本文件对调用方的依赖最小化（不强依赖 url_fetch_service / image_understanding_service
的具体dataclass类型，避免引入不必要的模块间耦合），`build_marketing_copy_prompt` 对
brand_info / product_image_info 采用鸭子类型（duck typing）读取属性，只要对象具备
title/description/detected_category/raw_text_snippet 或
detected_objects/suggested_selling_points/description 等同名属性即可，不要求
是某个具体类的实例。
"""
from typing import Any


def build_marketing_prompt(
    user_input: str,
    source_type: str,
    source_ref: str,
    style: str | None = None,
) -> str:
    """组装营销内容生成用的基础 Prompt（文案/图文等通用场景可直接复用）。

    source_type 取值：url（素材链接）/ image（图片地址）/ text（参考文案）。
    """
    parts = [f"营销需求：{user_input}"]
    if source_type == "url":
        parts.append(f"参考素材链接：{source_ref}")
    elif source_type == "image":
        parts.append(f"参考图片：{source_ref}")
    elif source_type == "text":
        parts.append(f"参考文案：{source_ref}")
    else:
        # 未识别的来源类型不阻断流程，仅原样带上，交由上层/模型自行判断
        parts.append(f"参考素材（{source_type}）：{source_ref}")
    if style:
        parts.append(f"风格要求：{style}")
    return "\n".join(parts)


def build_video_prompt(
    user_input: str,
    source_type: str,
    source_ref: str,
    style: str | None = None,
) -> str:
    """在基础营销 Prompt 之上，补充视频生成场景特有的描述要求（画面/时长/镜头等）。

    供 app/api/video_generation.py 的 `/api/videos/generate` 调用，拼装出最终传给
    VideoGenerationService.submit_task 的 prompt。
    """
    base = build_marketing_prompt(user_input, source_type, source_ref, style)
    return (
        f"{base}\n"
        "请生成一段营销短视频：画面需紧扣上述需求与素材，叙事流畅自然，包含清晰的产品/卖点"
        "展示镜头，时长控制在15-30秒，画面风格统一、避免出现版权争议元素。"
    )


def build_marketing_copy_prompt(
    brand_info: Any | None,
    product_image_info: Any | None,
    user_input: str,
    style: str | None = None,
) -> str:
    """组装营销文案生成Prompt：融合URL品牌信息抓取结果与商品图片理解结果。

    供 app/api/marketing.py 的 `POST /api/marketing/generate-copy` 调用。
    brand_info（对应 app/services/url_fetch_service.py 的 BrandInfo）与
    product_image_info（对应 app/services/image_understanding_service.py 的
    ProductImageInfo）均为可选——用户可以只提供文案需求，不提供URL或图片。
    """
    parts = [f"营销需求：{user_input}"]

    if brand_info is not None:
        title = getattr(brand_info, "title", None)
        if title:
            parts.append(f"品牌/商品标题：{title}")
        description = getattr(brand_info, "description", None)
        if description:
            parts.append(f"品牌/商品描述：{description}")
        detected_category = getattr(brand_info, "detected_category", None)
        if detected_category:
            parts.append(f"识别品类：{detected_category}")
        raw_text_snippet = getattr(brand_info, "raw_text_snippet", None)
        if raw_text_snippet:
            parts.append(f"页面正文摘要：{raw_text_snippet}")

    if product_image_info is not None:
        detected_objects = getattr(product_image_info, "detected_objects", None)
        if detected_objects:
            parts.append(f"图片识别到的物体：{'、'.join(detected_objects)}")
        suggested_selling_points = getattr(product_image_info, "suggested_selling_points", None)
        if suggested_selling_points:
            parts.append(f"建议卖点：{'、'.join(suggested_selling_points)}")
        image_description = getattr(product_image_info, "description", None)
        if image_description:
            parts.append(f"图片整体描述：{image_description}")

    if style:
        parts.append(f"风格要求：{style}")

    return "\n".join(parts)
