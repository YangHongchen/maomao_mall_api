"""消息会话注册表。

维护SSE连接的用户会话信息，支持多设备同时登录。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from threading import Lock
from typing import Dict, Set, List, Optional
from asgiref.sync import async_to_sync

from apps.message import OnlineUserDTO


@dataclass
class SessionInfo:
    """SSE 会话详情。"""
    username: str
    connect_time: float


class SseSessionRegistry:
    """SSE 会话注册表。

    维护SSE连接的用户会话信息，支持多设备同时登录。
    """

    def __init__(self):
        # 用户连接映射表：用户名 -> 连接集合
        self._user_emitters_map: Dict[str, Set] = {}
        # 连接详情映射表：连接对象 -> 会话详情
        self._emitter_user_map: Dict = {}
        # 连接时间映射表
        self._emitter_time_map: Dict = {}
        # 线程锁
        self._lock = Lock()

    def user_connected(self, username: str, emitter) -> None:
        """用户上线（建立SSE连接）。"""
        with self._lock:
            if username not in self._user_emitters_map:
                self._user_emitters_map[username] = set()
            self._user_emitters_map[username].add(emitter)
            self._emitter_user_map[emitter] = SessionInfo(
                username=username,
                connect_time=time.time()
            )
            self._emitter_time_map[emitter] = time.time()

    def remove_emitter(self, emitter) -> None:
        """移除指定连接。"""
        with self._lock:
            session_info = self._emitter_user_map.pop(emitter, None)
            if not session_info:
                return

            self._emitter_time_map.pop(emitter, None)
            username = session_info.username
            emitters = self._user_emitters_map.get(username)
            if emitters:
                emitters.discard(emitter)
                if not emitters:
                    self._user_emitters_map.pop(username, None)

    def get_online_user_count(self) -> int:
        """获取在线用户数量。"""
        return len(self._user_emitters_map)

    def get_total_connection_count(self) -> int:
        """获取在线连接总数。"""
        return len(self._emitter_user_map)

    def is_user_online(self, username: str) -> bool:
        """检查用户是否在线。"""
        emitters = self._user_emitters_map.get(username)
        return bool(emitters)

    def get_online_users(self) -> List[OnlineUserDTO]:
        """获取所有在线用户列表。"""
        result = []
        with self._lock:
            for username, emitters in self._user_emitters_map.items():
                earliest_login_time = float('inf')
                for emitter in emitters:
                    t = self._emitter_time_map.get(emitter)
                    if t and t < earliest_login_time:
                        earliest_login_time = t

                if earliest_login_time == float('inf'):
                    earliest_login_time = time.time()

                result.append(OnlineUserDTO(
                    username=username,
                    session_count=len(emitters),
                    login_time=earliest_login_time
                ))
        return result

    def get_all_emitters(self) -> List:
        """获取所有连接。"""
        return list(self._emitter_user_map.keys())

    def get_user_emitters(self, username: str) -> Optional[List]:
        """获取指定用户的连接列表。"""
        emitters = self._user_emitters_map.get(username)
        return list(emitters) if emitters else None

    def close_all(self) -> None:
        """关闭所有SSE连接，在应用关闭时调用。"""
        with self._lock:
            count = len(self._emitter_user_map)
            if count == 0:
                return
            for emitter in list(self._emitter_user_map.keys()):
                if hasattr(emitter, 'close'):
                    try:
                        emitter.close()
                    except Exception:
                        pass
            self._user_emitters_map.clear()
            self._emitter_user_map.clear()
            self._emitter_time_map.clear()


# 全局单例
_sse_session_registry: Optional[SseSessionRegistry] = None


def get_sse_session_registry() -> SseSessionRegistry:
    """获取全局SSE会话注册表实例。"""
    global _sse_session_registry
    if _sse_session_registry is None:
        _sse_session_registry = SseSessionRegistry()
    return _sse_session_registry
