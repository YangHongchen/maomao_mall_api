"""IP 限流中间件。

基于 Redis 固定窗口计数器实现全局 IP 限流。
默认限制同一 IP 每秒最多 10 次请求。
"""

import logging

from django.conf import settings
from django.http import HttpRequest, JsonResponse
from django_redis import get_redis_connection

logger = logging.getLogger(__name__)

DEFAULT_IP_LIMIT = 10
RATE_LIMIT_WINDOW = 1
RATE_LIMIT_KEY_PREFIX = "rate_limiter:ip:"


class RateLimitMiddleware:
    """IP 限流中间件。

    使用 Redis INCR + EXPIRE 实现固定窗口计数器限流。
    限流阈值可通过 Django settings.RATE_LIMIT_IP_QPS 配置，默认 10。
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest):
        if request.method == "OPTIONS":
            return self.get_response(request)

        ip = self._get_client_ip(request)
        if ip and self._is_rate_limited(ip):
            return JsonResponse(
                {"code": "A0502", "msg": "请求并发数超出限制", "data": None},
                status=429,
            )

        return self.get_response(request)

    @staticmethod
    def _get_client_ip(request: HttpRequest) -> str:
        x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded_for:
            return x_forwarded_for.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR", "")

    def _is_rate_limited(self, ip: str) -> bool:
        try:
            redis_conn = get_redis_connection("default")
            key = f"{RATE_LIMIT_KEY_PREFIX}{ip}"
            limit = getattr(settings, "RATE_LIMIT_IP_QPS", DEFAULT_IP_LIMIT)

            count = redis_conn.incr(key)
            if count == 1:
                redis_conn.expire(key, RATE_LIMIT_WINDOW)
            elif redis_conn.ttl(key) < 0:
                redis_conn.expire(key, RATE_LIMIT_WINDOW)

            return count > limit
        except Exception:
            logger.warning("Redis 限流检查异常，跳过限流")
            return False
