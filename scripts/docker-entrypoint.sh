#!/bin/bash
set -e

echo "=========================================="
echo "  Docker 容器启动 - ${ENV:-prod} 环境"
echo "=========================================="

wait_for_tcp() {
    local name="$1"
    local host="$2"
    local port="$3"
    local timeout="$4"
    local elapsed=0

    if [ -z "$host" ] || [ -z "$port" ]; then
        return 0
    fi

    echo "等待 ${name}: ${host}:${port} ..."
    while ! timeout 3 bash -c "</dev/tcp/${host}/${port}" >/dev/null 2>&1; do
        elapsed=$((elapsed + 3))
        if [ "$elapsed" -ge "$timeout" ]; then
            echo "错误: ${name} 在 ${timeout}s 内不可连接: ${host}:${port}"
            exit 1
        fi
        sleep 3
    done
    echo "${name} 已可连接"
}

wait_for_tcp "MySQL" "${DB_HOST:-}" "${DB_PORT:-3306}" "${DB_WAIT_TIMEOUT:-60}"
wait_for_tcp "Redis" "${REDIS_HOST:-}" "${REDIS_PORT:-6379}" "${REDIS_WAIT_TIMEOUT:-60}"

# 数据库迁移
echo ""
echo "[1/2] 执行数据库迁移..."
if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    python manage.py migrate --settings=config.settings.${ENV:-prod} --noinput
else
    echo "跳过数据库迁移 (RUN_MIGRATIONS=false)"
fi

# 收集静态文件
echo ""
echo "[2/2] 收集静态文件..."
if [ "${RUN_COLLECTSTATIC:-true}" = "true" ]; then
    python manage.py collectstatic --settings=config.settings.${ENV:-prod} --noinput --clear
else
    echo "跳过静态文件收集 (RUN_COLLECTSTATIC=false)"
fi

echo ""
echo "=========================================="
echo "  启动服务 (0.0.0.0:8000)"
echo "=========================================="

# 使用 gunicorn + uvicorn worker 运行 ASGI 应用
exec gunicorn config.asgi:application \
    --bind 0.0.0.0:8000 \
    --worker-class uvicorn.workers.UvicornWorker \
    --workers ${GUNICORN_WORKERS:-4} \
    --threads ${GUNICORN_THREADS:-2} \
    --timeout ${GUNICORN_TIMEOUT:-120} \
    --access-logfile - \
    --error-logfile - \
    --log-level ${GUNICORN_LOG_LEVEL:-info}
