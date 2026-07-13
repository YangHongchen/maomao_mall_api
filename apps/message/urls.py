"""消息模块路由配置。"""

from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.message.views import SseConnectView, OnlineCountView

urlpatterns = [
    path("connect", SseConnectView.as_view(), name="message-connect"),
    path("online-count", OnlineCountView.as_view(), name="message-online-count"),
]
