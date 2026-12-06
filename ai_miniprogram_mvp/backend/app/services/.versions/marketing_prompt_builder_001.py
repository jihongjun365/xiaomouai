"""营销文案生成的Prompt模板组装。

根据是否提供品牌信息（来自URL抓取，见 url_fetch_service.BrandInfo）、是否提供
图片分析结果（来自图片理解，见 image_understanding_service.ProductImageInfo），
拼装不同的Prompt，确保LLM清楚自己要做的是"生成营销文案"，而不是把输入当成一次
普通问答去回复。

System角色设定统一放在Prompt最前面：当前 llm_service.LLMService.stream_chat 的签名是
`stream_chat(prompt, history=None, style_params=None)`，没有单独的 system message 参数，
因此这里把角色设定直接拼进最终发给LLM的单一prompt文本里；如果未来 LLMService 升级为支持
显式 system message，可以把 _SYSTEM_PROMPT 单独抽出来作为 history[0] 传入。
"""
from app.services.image_understanding_service import ProductImageInfo
from app.services.url_fetch_service import BrandInfo

_SYSTEM_PROMPT = (
    "你是一名资深营销文案专家，深谙小红书/朋友圈/电商详情页/公众号推文等多种场景下的文案套路，"
    "擅长结合品牌调性、产品卖点与目标人群，撰写有吸引力、有传播力、有转化力的营销文案。\n"
    "请始终输出营销文案本身，不要输出寒暄、免责声明、提纲说明或与任务无关的内容；"
    "如果已知信息不够充分，也要基于现有信息给出合理、完整的创作结果，而不是反问用户或拒绝创作。"
)


def build_marketing_copy_prompt(
    brand_info: BrandInfo | None,
    product_image_info: ProductImageInfo | None,
    user_input: str,
    style: str | None,
) -> str:
    """组装最终发给LLM的营销文案生成Prompt（已包含角色设定）。

    Args:
        brand_info: URL抓取得到的品牌/商品页面信息，没有则传None。
        product_image_info: 图片理解得到的商品图片分析结果，没有则传None。
        user_input: 用户在小程序端输入的创作需求/卖点描述等自由文本。
        style: 文案风格要求（例如"小红书种草风" "专业商务风"），可为None。

    Returns:
        拼装好的完整Prompt文本。
    """
    sections: list[str] = [_SYSTEM_PROMPT, ""]

    if brand_info is not None:
        sections.append("【品牌/商品页面信息（来自URL抓取）】")
        sections.append(f"标题: {brand_info.title}")
        if brand_info.description:
            sections.append(f"页面描述: {brand_info.description}")
        if brand_info.detected_category:
            sections.append(f"推测品类: {brand_info.detected_category}")
        if brand_info.main_image_urls:
            sections.append(f"页面主图数量: {len(brand_info.main_image_urls)}")
        if brand_info.raw_text_snippet:
            sections.append(f"页面正文摘要: {brand_info.raw_text_snippet}")
        sections.append("")

    if product_image_info is not None:
        sections.append("【商品图片理解结果】")
        if product_image_info.detected_objects:
            sections.append(f"图片中识别到的物体: {', '.join(product_image_info.detected_objects)}")
        if product_image_info.suggested_selling_points:
            sections.append(f"图片分析建议的卖点: {', '.join(product_image_info.suggested_selling_points)}")
        if product_image_info.description:
            sections.append(f"图片整体描述: {product_image_info.description}")
        sections.append("")

    sections.append("【用户创作需求】")
    sections.append(user_input.strip() or "（用户未填写具体需求，请基于上面的品牌/图片信息自行发挥）")

    if style:
        sections.append("")
        sections.append(f"【文案风格要求】{style}")

    sections.append("")
    if brand_info is None and product_image_info is None:
        sections.append("请直接基于上面的创作需求撰写一段完整的营销文案。")
    else:
        sections.append("请综合上面的品牌/图片信息与用户创作需求，撰写一段完整、可直接使用的营销文案。")

    return "\n".join(sections)
