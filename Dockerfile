# ============================================================
# 阶段 1: 构建依赖
# ============================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        gcc \
        python3-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

# ============================================================
# 阶段 2: 运行镜像
# ============================================================
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV ENV=prod
ENV PYTHONPATH=/app

WORKDIR /app

# 安装运行时依赖
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        curl \
        libpq-dev \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r django && useradd -r -g django django

# 从构建阶段复制已安装的包
COPY --from=builder /root/.local /usr/local

# 复制项目代码
COPY --chown=django:django . .

# 创建运行时目录
RUN mkdir -p /app/logs /app/storage /app/staticfiles \
    && chown -R django:django /app/logs /app/storage /app/staticfiles

USER django

EXPOSE 8000

# 健康检查。Compose 会传入 HEALTHCHECK_HOST，避免生产 ALLOWED_HOSTS 导致误报。
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=5 \
    CMD-SHELL "curl -fsS -H \"Host: ${HEALTHCHECK_HOST:-localhost}\" -H \"X-Forwarded-Proto: https\" http://127.0.0.1:8000/api/schema/ >/dev/null || exit 1"

# 启动脚本
COPY --chown=django:django scripts/docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

ENTRYPOINT ["/docker-entrypoint.sh"]
