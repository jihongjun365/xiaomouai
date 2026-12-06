"""文件上传路由：当前仅支持图片上传，用作营销文案生成的素材输入来源之一。

上传成功后返回的 image_url 可直接传给：
- POST /api/marketing/analyze-image
- POST /api/marketing/generate-copy （请求体中的 image_url 字段）
"""
import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.config import settings
from app.core.deps import get_current_user
from app.models.user import User
from app.services.file_storage_service import get_file_storage_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/uploads", tags=["文件上传"])

# 当前仅开放图片上传场景所需的几种常见图片MIME类型。
ALLOWED_IMAGE_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


@router.post("/image", summary="上传图片，返回可访问URL")
async def upload_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> dict:
    """接收小程序端上传的图片文件（multipart/form-data），落地存储后返回图片URL。"""
    if file.content_type not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"不支持的图片格式: {file.content_type}",
        )

    content = await file.read()
    max_bytes = settings.upload_max_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"图片大小超过限制（最大 {settings.upload_max_size_mb}MB）",
        )
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="上传的文件内容为空")

    storage = get_file_storage_service()
    try:
        image_url = await storage.save(content, file.filename or "upload.jpg")
    except NotImplementedError:
        # file_storage_provider 配置为 oss/cos 但尚未实现真实SDK接入时，明确提示而不是静默失败。
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="当前配置的对象存储服务尚未实现，请联系后端完成OSS/COS接入",
        )
    except Exception:
        logger.exception("图片上传保存失败")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="图片保存失败，请稍后重试")

    return {"image_url": image_url}
