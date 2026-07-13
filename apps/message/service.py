"""消息服务层。

处理SSE连接、事件发送和广播。
"""

import json
import time
import logging
from typing import Optional, List, Any

from apps.message import MessageTopics, DictChangeEvent, OnlineUserDTO
from apps.message.registry import get_sse_session_registry, SseSessionRegistry

logger = logging.getLogger(__name__)


class SseService:
    """SSE 服务类。"""

    def __init__(self):
        self.registry: SseSessionRegistry = get_sse_session_registry()

    def create_connection(self, username: str, emitter):
        """创建SSE连接。"""
        self.registry.user_connected(username, emitter)
        logger.debug(f"SSE connection established: username={username}")

        # 发送初始在线用户数
        self.send_online_count()

    def send_dict_change(self, dict_code: str) -> None:
        """发送字典变更事件。"""
        if not dict_code:
            return
        event = DictChangeEvent(dict_code)
        self.broadcast(MessageTopics.DICT, event.to_dict())
        logger.debug(f"Dict change event sent: dictCode={dict_code}")

    def send_online_count(self) -> None:
        """发送在线用户数。"""
        count = self.registry.get_online_user_count()
        self.broadcast(MessageTopics.ONLINE_COUNT, count)

    def send_to_user(self, username: str, event_name: str, data: Any) -> None:
        """向指定用户发送事件。"""
        emitters = self.registry.get_user_emitters(username)
        if not emitters:
            return
        for emitter in emitters:
            try:
                emitter.send_event(event_name, data)
            except Exception as e:
                logger.warning(f"Failed to send event to user {username}: {e}")
                self.registry.remove_emitter(emitter)
        logger.debug(f"Event sent to user: username={username} event={event_name}")

    def get_online_users(self) -> List[OnlineUserDTO]:
        """获取在线用户列表。"""
        return self.registry.get_online_users()

    def get_online_user_count(self) -> int:
        """获取在线用户数。"""
        return self.registry.get_online_user_count()

    def send_system_message(self, message: str) -> None:
        """发送系统消息。"""
        system_message = {
            "sender": "系统通知",
            "content": message,
            "timestamp": int(time.time() * 1000),
        }
        self.broadcast(MessageTopics.SYSTEM, system_message)
        logger.debug(f"System message sent: {message}")

    def remove_emitter(self, emitter) -> None:
        """移除连接。"""
        self.registry.remove_emitter(emitter)

    def broadcast(self, event_name: str, data: Any) -> None:
        """广播事件到所有连接。"""
        emitters = self.registry.get_all_emitters()
        for emitter in emitters:
            try:
                emitter.send_event(event_name, data)
            except Exception:
                self.registry.remove_emitter(emitter)


# 全局单例
_sse_service: Optional[SseService] = None


def get_sse_service() -> SseService:
    """获取全局SSE服务实例。"""
    global _sse_service
    if _sse_service is None:
        _sse_service = SseService()
    return _sse_service
