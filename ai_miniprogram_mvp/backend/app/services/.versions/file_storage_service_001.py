"""文件存储服务抽象与实现，用于承载小程序端上传的图片（商品图/品牌素材图等），
为图片理解服务与营销文案生成提供可公开访问的图片URL。

生产环境替换说明：
- LocalFileStorageService 仅将文件写入后端进程所在机器的本地磁盘
  （backend/uploads/ 目录），依赖 PREVIEW_MODE 本地联调场景；多副本部署/容器化部署
  下本机磁盘既不持久也不能在多个实例间共享，因此生产环境必须切换为对象存储服务。
- 切换方式：新增 FileStorageService 子类接入对象存储，例如：
    * 阿里云OSS：使用 oss2 SDK，核心调用形如
      `oss2.Bucket(oss2.Auth(ak, sk), endpoint, bucket_name).put_object(object_key, file_content)`，
      再拼接 CDN/Bucket 域名得到可访问URL；
    * 腾讯云COS：使用 qcloud_cos SDK，核心调用形如
      `CosS3Client(config).put_object(Bucket=..., Body=file_content, Key=object_key)`，
      同样拼接COS域名得到可访问URL。
  实际的AK/SK、Bucket、Endpoint等需要通过配置项 + 密钥管理系统注入，不能硬编码。
  并在 settings.file_storage_provider 配置为 "oss"/"cos" 时，通过
  get_file_storage_service() 切换到对应实现。
"""
import logging
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

# backend/ 根目录（本文件路径为 backend/app/services/file_storage_service.py）。
_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent


class FileStorageService(ABC):
    """文件存储服务抽象基类。"""

    @abstractmethod
    async def save(self, file_content: bytes, filename: str) -> str:
        """保存文件内容，返回可访问的URL（相对路径或绝对URL，取决于具体实现）。"""
        ...


class LocalFileStorageService(FileStorageService):
    """本地开发用：保存到 backend/uploads/ 目录，返回本地可访问的相对URL路径。

    !!! 仅用于 PREVIEW_MODE 本地联调，生产环境必须切换 file_storage_provider 为
    真实的OSS/COS实现（见本模块顶部说明），否则多实例部署下文件会"随机"落在某一台
    机器上，其他实例/重启后的新实例都读不到 !!!

    返回的 `/uploads/xxx.jpg` 路径需要配合 app/main.py 里挂载的 StaticFiles 路由才能
    真正通过HTTP访问到；本项目已在 main.py 中默认挂载该静态目录。
    """

    UPLOAD_DIR = _BACKEND_ROOT / "uploads"

    async def save(self, file_content: bytes, filename: str) -> str:
        self.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        ext = Path(filename).suffix or ".bin"
        safe_name = f"{uuid.uuid4().hex}{ext}"
        dest = self.UPLOAD_DIR / safe_name
        dest.write_bytes(file_content)
        logger.info("本地保存上传文件: %s", dest)
        return f"/uploads/{safe_name}"


def get_file_storage_service() -> FileStorageService:
    """根据配置返回当前启用的文件存储服务实现，调用方式参照 audit_service.get_audit_service()。"""
    if settings.file_storage_provider in ("oss", "cos"):
        # 真实OSS/COS接入是基础设施层工作（需要AK/SK、Bucket、CDN域名等生产配置），
        # 这里明确抛出而不是静默退化为本地存储，避免"以为已经接入对象存储"的误解。
        raise NotImplementedError(
            f"file_storage_provider={settings.file_storage_provider!r} 需要接入真实的OSS/COS SDK，"
            "当前代码仅提供 LocalFileStorageService 骨架，请先完成对应云厂商SDK的实现后再切换此配置。"
        )
    return LocalFileStorageService()
