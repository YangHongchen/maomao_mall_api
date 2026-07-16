#!/bin/sh
set -e

# 用环境变量替换 nginx 模板中的 ${DOMAIN}
envsubst '${DOMAIN}' < /etc/nginx/nginx.conf.template > /etc/nginx/nginx.conf

CERT_DIR=/etc/nginx/certs
FULLCHAIN="$CERT_DIR/fullchain.pem"
PRIVKEY="$CERT_DIR/privkey.pem"

# 如果证书不存在，生成自签名临时证书，确保 nginx 能启动
# certbot 获取真实证书后 reload 即可切换
if [ ! -f "$FULLCHAIN" ] || [ ! -f "$PRIVKEY" ]; then
    echo "No SSL certificate found, generating temporary self-signed cert..."
    mkdir -p "$CERT_DIR"
    openssl req -x509 -nodes -days 7 \
        -subj "/CN=${DOMAIN:-localhost}" \
        -keyout "$PRIVKEY" \
        -out "$FULLCHAIN" 2>/dev/null
    echo "Temporary self-signed certificate created (valid 7 days)"
fi

exec nginx -g 'daemon off;'
