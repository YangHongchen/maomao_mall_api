#!/bin/bash
# ============================================================
# 服务管理脚本
# 用法: bash startup.sh {start|stop|restart|status} [dev|prod]
# ============================================================

APP_DIR="/data/app/tk-clawer-api"
VENV_DIR="$APP_DIR/venv"
LOG_DIR="$APP_DIR/logs"
PID_FILE="$APP_DIR/server.pid"

CMD=${1:-status}
ENV=${2:-prod}
PORT=${3:-8000}

mkdir -p "$LOG_DIR"

# ── 获取所有相关进程 ──
get_pids() {
    ps -ef | grep "[p]ython.*manage.py runserver.*${PORT}" | awk '{print $2}'
}

# ── 停止服务 ──
do_stop() {
    echo "正在停止服务 (端口: $PORT) ..."
    PIDS=$(get_pids)
    if [ -z "$PIDS" ]; then
        echo "没有运行中的服务"
        rm -f "$PID_FILE"
        return 0
    fi
    for pid in $PIDS; do
        kill "$pid" 2>/dev/null && echo "发送终止信号 -> PID $pid"
    done
    sleep 3
    # 强制终止残留进程
    PIDS=$(get_pids)
    if [ -n "$PIDS" ]; then
        for pid in $PIDS; do
            kill -9 "$pid" 2>/dev/null && echo "强制终止 -> PID $pid"
        done
    fi
    rm -f "$PID_FILE"
    echo "服务已停止"
}

# ── 启动服务 ──
do_start() {
    if [ -n "$(get_pids)" ]; then
        echo "服务已在运行中 (端口: $PORT)"
        return 0
    fi

    if [ ! -d "$VENV_DIR" ]; then
        echo "错误: 虚拟环境不存在 $VENV_DIR，请先运行部署脚本"
        exit 1
    fi

    echo "正在启动服务 ($ENV 环境, 端口: $PORT) ..."
    source "$VENV_DIR/bin/activate"
    cd "$APP_DIR"

    export ENV="$ENV"
    export PYTHONPATH="$APP_DIR"

    nohup python manage.py runserver 0.0.0.0:$PORT --settings=config.settings.$ENV \
        >> "$LOG_DIR/server.log" 2>&1 &

    echo $! > "$PID_FILE"
    sleep 2

    if [ -n "$(get_pids)" ]; then
        echo "服务启动成功 (PID: $(cat $PID_FILE))"
        echo "日志: $LOG_DIR/server.log"
    else
        echo "服务启动失败，查看日志: tail -100 $LOG_DIR/server.log"
        exit 1
    fi
}

# ── 状态查看 ──
do_status() {
    PIDS=$(get_pids)
    if [ -n "$PIDS" ]; then
        echo "服务运行中 (端口: $PORT)"
        echo "PID: $PIDS"
        echo "进程详情:"
        ps -f -p $PIDS 2>/dev/null
    else
        echo "服务未运行 (端口: $PORT)"
    fi
}

# ── 命令行分发 ──
case "$CMD" in
    start)   do_start ;;
    stop)    do_stop ;;
    restart) do_stop; sleep 2; do_start ;;
    status)  do_status ;;
    *)
        echo "用法: $0 {start|stop|restart|status} [dev|prod] [port]"
        echo "  start    - 启动服务"
        echo "  stop     - 停止服务"
        echo "  restart  - 重启服务"
        echo "  status   - 查看状态"
        echo "  dev|prod - 环境 (默认 prod)"
        echo "  port     - 端口 (默认 8000)"
        exit 1
        ;;
esac
