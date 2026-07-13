"""消息模块相关类型定义。"""

import time
from dataclasses import dataclass


class MessageTopics:
    """消息主题常量。"""
    DICT = "dict"
    ONLINE_COUNT = "online-count"
    SYSTEM = "system"


@dataclass
class DictChangeEvent:
    """字典变更事件DTO。"""
    dict_code: str
    timestamp: int

    def __init__(self, dict_code: str):
        self.dict_code = dict_code
        self.timestamp = int(time.time() * 1000)

    def to_dict(self):
        return {
            "dictCode": self.dict_code,
            "timestamp": self.timestamp,
        }


@dataclass
class OnlineUserDTO:
    """在线用户信息DTO。"""
    username: str
    session_count: int
    login_time: float

    def to_dict(self):
        return {
            "username": self.username,
            "sessionCount": self.session_count,
            "loginTime": self.login_time,
        }
