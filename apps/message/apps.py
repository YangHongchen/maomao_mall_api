"""消息模块应用配置。"""

import logging
from django.apps import AppConfig

logger = logging.getLogger(__name__)


class MessageConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.message"
    verbose_name = "消息服务"

    def ready(self):
        import atexit
        from apps.message.registry import get_sse_session_registry

        @atexit.register
        def cleanup_sse_connections():
            try:
                registry = get_sse_session_registry()
                registry.close_all()
                logger.info("所有消息连接已断开")
            except Exception:
                pass
