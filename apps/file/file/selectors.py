"""平台-文件查询。

"""

from __future__ import annotations

from urllib.parse import unquote, urlparse

from django.conf import settings


def extract_file_path(path_or_url: str) -> str | None:
    if not path_or_url:
        return None

    if path_or_url.startswith(('http://', 'https://')):
        parsed = urlparse(path_or_url)
        path = unquote(parsed.path.lstrip('/'))
        if not path:
            return None

        for bucket_name in (
            getattr(settings, 'MINIO_BUCKET_NAME', ''),
            getattr(settings, 'ALIYUN_OSS_BUCKET_NAME', ''),
        ):
            if bucket_name and path.startswith(f"{bucket_name}/"):
                return path[len(bucket_name) + 1:]

        minio_custom = str(getattr(settings, 'MINIO_CUSTOM_DOMAIN', '') or '').rstrip('/')
        aliyun_custom = str(getattr(settings, 'ALIYUN_OSS_CUSTOM_DOMAIN', '') or '').rstrip('/')
        if minio_custom and path_or_url.startswith(f"{minio_custom}/"):
            return unquote(path_or_url[len(minio_custom) + 1:])
        if aliyun_custom and path_or_url.startswith(f"{aliyun_custom}/"):
            return unquote(path_or_url[len(aliyun_custom) + 1:])

        return path

    return path_or_url
