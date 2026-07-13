#!/bin/bash
# ============================================================
# 部署脚本 - 在服务器上执行
# 用法: bash deploy.sh [dev|prod]
# ============================================================

set -e

APP_DIR="/data/app/tk-clawer-api"
ENV=${1:-prod}
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

echo "=========================================="
echo "  部署开始 - ${ENV} 环境 - ${TIMESTAMP}"
echo "=========================================="

cd "$APP_DIR" || { echo "错误: 无法进入 $APP_DIR"; exit 1; }

# ── 1. 停止现有服务 ──
echo ""
echo "[1/5] 停止现有服务..."
bash scripts/startup.sh stop "$ENV" 2>/dev/null || true

# ── 2. 备份旧版本（保留最近 5 份） ──
echo ""
echo "[2/5] 备份旧版本..."
BACKUP_DIR="${APP_DIR}_backups"
mkdir -p "$BACKUP_DIR"
BACKUP_FILE="$BACKUP_DIR/backup_${ENV}_${TIMESTAMP}.tar.gz"
tar -czf "$BACKUP_FILE" apps config core manage.py requirements.txt 2>/dev/null || true
# 只保留最近 5 个备份
ls -t "$BACKUP_DIR"/backup_${ENV}_*.tar.gz 2>/dev/null | tail -n +6 | xargs rm -f 2>/dev/null || true
echo "备份完成: $BACKUP_FILE"

# ── 3. 虚拟环境 & 依赖 ──
echo ""
echo "[3/5] 安装依赖..."

if [ ! -d "venv" ]; then
    python3 -m venv venv
fi

source venv/bin/activate

pip install --upgrade pip -q
pip install -r requirements.txt -q
echo "依赖安装完成"

# ── 4. 数据库迁移 ──
echo ""
echo "[4/5] 数据库迁移..."
python manage.py migrate --settings=config.settings.${ENV} --fake-initial --noinput
echo "迁移完成"

# ── 5. 启动服务 ──
echo ""
echo "[5/5] 启动服务..."
bash scripts/startup.sh start "$ENV"

echo ""
echo "=========================================="
echo "  部署完成 - ${ENV} 环境"
echo "  日志: $APP_DIR/logs/server.log"
echo "=========================================="
