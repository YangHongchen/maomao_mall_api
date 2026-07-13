"""消息视图层。

提供SSE连接和在线用户数查询接口。
"""

import json
import logging
from django.http import StreamingHttpResponse, JsonResponse
from django.views import View
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework.response import Response

from drf_spectacular.utils import extend_schema
from rest_framework.renderers import BaseRenderer
from apps.message.service import get_sse_service
from apps.message.registry import get_sse_session_registry
from core.response import success


class SseRenderer(BaseRenderer):
    """SSE渲染器，使DRF内容协商接受text/event-stream。"""
    media_type = "text/event-stream"
    format = "sse"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data

logger = logging.getLogger(__name__)


class SseEmitter:
    """SSE 发送器封装。"""

    def __init__(self):
        self.closed = False

    def send_event(self, event_name: str, data):
        """缓存待发送事件，由event_stream生成器轮询取出。"""
        if self.closed:
            return
        self._last_event = (event_name, data)

    def get_last_event(self):
        """获取最后的事件。"""
        return getattr(self, '_last_event', None)

    def close(self):
        """关闭连接。"""
        self.closed = True


class SseConnectView(APIView):
    """SSE 连接接口。"""
    permission_classes = [IsAuthenticated]
    renderer_classes = [SseRenderer]

    @extend_schema(tags=["13. 消息服务"])
    def get(self, request):
        """建立SSE连接。"""
        username = request.user.username

        def event_stream():
            emitter = SseEmitter()
            sse_service = get_sse_service()
            sse_service.create_connection(username, emitter)
            registry = get_sse_session_registry()

            try:
                # 发送初始在线用户数
                yield f"event: online-count\n"
                yield f"data: {registry.get_online_user_count()}\n\n"

                # 心跳
                import time
                while not emitter.closed:
                    # 检查是否有事件待发送
                    event = emitter.get_last_event()
                    if event:
                        event_name, data = event
                        yield f"event: {event_name}\n"
                        yield f"data: {json.dumps(data)}\n\n"
                        emitter._last_event = None
                    else:
                        # 发送心跳
                        yield ": heartbeat\n\n"
                    time.sleep(30)
            except GeneratorExit:
                pass
            finally:
                sse_service.remove_emitter(emitter)

        response = StreamingHttpResponse(
            event_stream(),
            content_type="text/event-stream"
        )
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response


class OnlineCountView(APIView):
    """在线用户数接口。"""
    permission_classes = [IsAuthenticated]

    @extend_schema(tags=["13. 消息服务"], description="获取当前在线用户数")
    def get(self, request):
        """获取在线用户数。"""
        sse_service = get_sse_service()
        return success(sse_service.get_online_user_count())
