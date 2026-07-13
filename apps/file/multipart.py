"""OSS 分片上传通用模块。

支持 MinIO 和阿里云 OSS 的分片上传，供各业务模块调用。

使用示例:
    from apps.file.multipart import upload_to_oss

    oss_url = upload_to_oss("/path/to/video.mp4", base_path="videos")
"""

from __future__ import annotations

import hashlib
import logging
import mimetypes
import os
import time
from typing import Callable

from django.conf import settings

logger = logging.getLogger(__name__)

# 尝试导入 MinIO，若未安装则提供友好提示
try:
    from minio import Minio
    HAS_MINIO = True
except ImportError:
    HAS_MINIO = False
    logger.warning("minio 未安装，MinIO 分片上传不可用。安装: pip install minio")


def _strip_endpoint(endpoint: str) -> str:
    """去除 endpoint 中的 http:// 或 https:// 前缀，MinIO SDK 只需要 host:port。"""
    return endpoint.replace("https://", "").replace("http://", "")


# ============================================================================
# 类型定义
# ============================================================================

ProgressCallback = Callable[[int, int], None]  # (uploaded_bytes, total_bytes)


# ============================================================================
# MinIO 分片上传
# ============================================================================

class MinioMultipartUploader:
    """基于 MinIO 的分片上传器。"""

    def __init__(
        self,
        endpoint: str = "",
        access_key: str = "",
        secret_key: str = "",
        bucket_name: str = "",
        secure: bool | None = None,
        part_size: int = 0,
        max_threads: int = 0,
    ):
        self.endpoint = _strip_endpoint(endpoint or settings.MINIO_HOST_PORT)
        self.access_key = access_key or settings.MINIO_ACCESS_KEY
        self.secret_key = secret_key or settings.MINIO_SECRET_KEY
        self.bucket_name = bucket_name or settings.MINIO_BUCKET_NAME
        self.secure = secure if secure is not None else settings.MINIO_SSL
        self.part_size = part_size or getattr(settings, 'OSS_MULTIPART_PART_SIZE', 5 * 1024 * 1024)
        self.max_threads = max_threads or getattr(settings, 'OSS_MULTIPART_MAX_THREADS', 3)

        if not HAS_MINIO:
            raise ImportError("minio 未安装，请执行: pip install minio")

        self._client = Minio(
            self.endpoint,
            access_key=self.access_key,
            secret_key=self.secret_key,
            secure=self.secure,
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        """确保 Bucket 存在且有公共读权限。"""
        if not self._client.bucket_exists(self.bucket_name):
            self._client.make_bucket(self.bucket_name)
            logger.info(f"[OSS] 创建 Bucket: {self.bucket_name}")
            self._set_public_policy()

    def _set_public_policy(self) -> None:
        """设置 Bucket 为公共读。"""
        import json

        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"AWS": "*"},
                    "Action": ["s3:GetObject"],
                    "Resource": [f"arn:aws:s3:::{self.bucket_name}/*"],
                }
            ],
        }
        self._client.set_bucket_policy(self.bucket_name, json.dumps(policy))

    def upload(
        self,
        file_path: str,
        object_name: str = "",
        base_path: str = "",
        content_type: str = "",
        progress_callback: ProgressCallback | None = None,
    ) -> str:
        """分片上传本地文件到 MinIO。

        Args:
            file_path: 本地文件路径
            object_name: OSS 对象名称（完整路径），为空则自动生成
            base_path: 存储基础路径，默认取配置 OSS_MULTIPART_UPLOAD_BASE_PATH
            content_type: MIME 类型，为空则自动推断
            progress_callback: 上传进度回调 (uploaded_bytes, total_bytes)

        Returns:
            文件的 OSS 访问 URL
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")

        file_size = os.path.getsize(file_path)
        file_name = os.path.basename(file_path)

        if not object_name:
            if not base_path:
                base_path = getattr(settings, 'OSS_MULTIPART_UPLOAD_BASE_PATH', 'uploads')
            # 计算 MD5 用于路径混淆
            md5_hash = hashlib.md5()
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    md5_hash.update(chunk)
            md5_code = md5_hash.hexdigest()
            object_name = f"{base_path}/{md5_code[:2]}/{md5_code}_{file_name}"

        if not content_type:
            content_type, _ = mimetypes.guess_type(file_path)
            if not content_type:
                content_type = 'application/octet-stream'

        logger.info(
            f"[OSS] 开始分片上传: {file_path} -> {object_name} "
            f"(大小: {file_size / (1024*1024):.2f}MB, 分片: {self.part_size / (1024*1024):.0f}MB)"
        )

        start_time = time.time()

        with open(file_path, 'rb') as file_data:
            self._client.put_object(
                self.bucket_name,
                object_name,
                file_data,
                file_size,
                part_size=self.part_size,
                content_type=content_type,
            )

        elapsed = time.time() - start_time
        speed_mbps = (file_size / (1024 * 1024)) / elapsed if elapsed > 0 else 0

        # 生成访问 URL
        url = self._build_url(object_name)

        logger.info(
            f"[OSS] 上传完成: {object_name} "
            f"(大小: {file_size / (1024*1024):.2f}MB, "
            f"耗时: {elapsed:.2f}s, 速度: {speed_mbps:.2f}MB/s)"
        )

        if progress_callback:
            progress_callback(file_size, file_size)

        return url

    def _build_url(self, object_name: str) -> str:
        """构建 OSS 访问 URL。"""
        import urllib.parse

        if getattr(settings, 'MINIO_CUSTOM_DOMAIN', ''):
            base_url = settings.MINIO_CUSTOM_DOMAIN.rstrip('/')
        else:
            protocol = 'https' if self.secure else 'http'
            base_url = f"{protocol}://{self.endpoint}/{self.bucket_name}"
        return f"{base_url}/{urllib.parse.quote(object_name)}"

    def delete(self, object_name: str) -> None:
        """删除 OSS 对象。"""
        self._client.remove_object(self.bucket_name, object_name)
        logger.info(f"[OSS] 删除对象: {object_name}")


# ============================================================================
# 阿里云 OSS 分片上传（预留接口）
# ============================================================================

class AliyunOSSUploader:
    """阿里云 OSS 分片上传器（需安装 oss2）。"""

    def __init__(
        self,
        endpoint: str = "",
        access_key_id: str = "",
        access_key_secret: str = "",
        bucket_name: str = "",
    ):
        self.endpoint = endpoint or settings.ALIYUN_OSS_ENDPOINT
        self.access_key_id = access_key_id or settings.ALIYUN_OSS_ACCESS_KEY_ID
        self.access_key_secret = access_key_secret or settings.ALIYUN_OSS_ACCESS_KEY_SECRET
        self.bucket_name = bucket_name or settings.ALIYUN_OSS_BUCKET_NAME

        try:
            import oss2
            self._oss2 = oss2
        except ImportError:
            logger.warning("oss2 未安装，阿里云 OSS 上传不可用。安装: pip install oss2")

    def upload(
        self,
        file_path: str,
        object_name: str = "",
        base_path: str = "",
        content_type: str = "",
        progress_callback: ProgressCallback | None = None,
    ) -> str:
        """分片上传到阿里云 OSS（预留实现）。"""
        if not hasattr(self, '_oss2'):
            raise ImportError("oss2 未安装，请执行: pip install oss2")

        file_size = os.path.getsize(file_path)
        file_name = os.path.basename(file_path)

        if not object_name:
            if not base_path:
                base_path = getattr(settings, 'OSS_MULTIPART_UPLOAD_BASE_PATH', 'uploads')
            object_name = f"{base_path}/{file_name}"

        auth = self._oss2.Auth(self.access_key_id, self.access_key_secret)

        # 临时清除代理环境变量，避免 OSS HTTPS 请求走代理导致 502
        _old_proxies = {k: os.environ.pop(k, None) for k in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy', 'REQUESTS_CA_BUNDLE')}
        os.environ['NO_PROXY'] = '*'

        bucket = self._oss2.Bucket(auth, self.endpoint, self.bucket_name)

        def _oss_progress(consumed_bytes, total_bytes):
            if progress_callback:
                progress_callback(consumed_bytes, total_bytes)

        logger.info(
            f"[阿里云OSS] 开始分片上传: {file_path} -> {object_name} "
            f"(大小: {file_size / (1024*1024):.2f}MB)"
        )

        start = time.time()
        try:
            self._oss2.resumable_upload(
                bucket, object_name, file_path,
                progress_callback=_oss_progress,
                multipart_threshold=5 * 1024 * 1024,
                part_size=5 * 1024 * 1024,
                num_threads=3,
            )
        finally:
            for k, v in _old_proxies.items():
                if v is not None:
                    os.environ[k] = v
            if 'NO_PROXY' in os.environ:
                del os.environ['NO_PROXY']
        elapsed = time.time() - start

        import urllib.parse
        custom_domain = getattr(settings, 'ALIYUN_OSS_CUSTOM_DOMAIN', '')
        if custom_domain:
            url = f"https://{custom_domain}/{object_name}"
        else:
            url = f"https://{self.bucket_name}.{self.endpoint}/{urllib.parse.quote(object_name, safe='/')}"

        logger.info(
            f"[阿里云OSS] 上传完成: {object_name} "
            f"(大小: {file_size / (1024*1024):.2f}MB, 耗时: {elapsed:.2f}s)"
        )

        return url

    def delete(self, object_name: str) -> None:
        """删除阿里云 OSS 对象。"""
        if not hasattr(self, '_oss2'):
            raise ImportError("oss2 未安装，请执行: pip install oss2")

        auth = self._oss2.Auth(self.access_key_id, self.access_key_secret)
        bucket = self._oss2.Bucket(auth, self.endpoint, self.bucket_name)
        bucket.delete_object(object_name)
        logger.info(f"[阿里云OSS] 删除对象: {object_name}")


# ============================================================================
# 统一上传入口
# ============================================================================

def get_oss_uploader(**kwargs) -> MinioMultipartUploader | AliyunOSSUploader:
    """根据 OSS_TYPE 配置返回对应的上传器实例。"""
    oss_type = getattr(settings, 'OSS_TYPE', 'minio')

    if oss_type == 'minio':
        return MinioMultipartUploader(**kwargs)
    elif oss_type == 'aliyun':
        return AliyunOSSUploader(**kwargs)
    else:
        raise ValueError(f"不支持的 OSS 类型: {oss_type}，支持: minio / aliyun")


def upload_to_oss(file_path: str, object_name: str = "", base_path: str = "", **kwargs) -> str:
    """统一 OSS 上传入口。

    自动根据 OSS_TYPE 配置选择上传器（MinIO / 阿里云）。

    Args:
        file_path: 本地文件路径
        object_name: OSS 对象完整路径（可选）
        base_path: 存储基础路径（可选），如 "videos"
        **kwargs: 传递给上传器的额外参数

    Returns:
        OSS 文件访问 URL

    Example:
        >>> url = upload_to_oss("/tmp/video.mp4", base_path="videos")
        >>> url = upload_to_oss("/tmp/avatar.png", object_name="avatars/user_1.png")
    """
    uploader = get_oss_uploader()
    return uploader.upload(file_path, object_name=object_name, base_path=base_path, **kwargs)
