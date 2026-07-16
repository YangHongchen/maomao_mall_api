#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
SOURCE_DIR=${SOURCE_DIR:-$(cd -- "$SCRIPT_DIR/.." && pwd)}

APP_NAME=${APP_NAME:-maomao-api-python}
APP_ENV=${APP_ENV:-prod}
DEPLOY_DIR=${DEPLOY_DIR:-/data/docker/maomao-api-python}
BACKUP_DIR=${BACKUP_DIR:-$DEPLOY_DIR/backups}
COMPOSE_FILE=${COMPOSE_FILE:-docker-compose.prod.yml}
ENV_FILE=${ENV_FILE:-$DEPLOY_DIR/.env}
COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-maomao-api-python}
HOST_PORT=${HOST_PORT:-8000}
APP_NETWORK=${APP_NETWORK:-maomao-api-python-backend}
CONTAINER_NAME=${CONTAINER_NAME:-maomao-api-python-web}
API_PUBLIC_URL=${API_PUBLIC_URL:-}
HEALTHCHECK_PATH=${HEALTHCHECK_PATH:-/api/schema/}
HEALTHCHECK_HOST=${HEALTHCHECK_HOST:-}

DOMAIN=${DOMAIN:-}
SSL_EMAIL=${SSL_EMAIL:-}

DOCKER_IMAGE=${DOCKER_IMAGE:-}
DOCKER_IMAGE_PULL_CANDIDATES=${DOCKER_IMAGE_PULL_CANDIDATES:-}
DOCKER_REGISTRY=${DOCKER_REGISTRY:-}
DOCKER_REGISTRY_USERNAME=${DOCKER_REGISTRY_USERNAME:-}
DOCKER_REGISTRY_PASSWORD=${DOCKER_REGISTRY_PASSWORD:-}
DOCKER_INSTALL_REGION=${DOCKER_INSTALL_REGION:-domestic}
DOCKER_REGISTRY_MIRRORS=${DOCKER_REGISTRY_MIRRORS:-}
DEFAULT_DOMESTIC_DOCKER_REGISTRY_MIRRORS=${DEFAULT_DOMESTIC_DOCKER_REGISTRY_MIRRORS:-https://docker.m.daocloud.io,https://docker.1ms.run,https://docker.1panel.live}
COMPOSE_VERSION=${COMPOSE_VERSION:-v2.29.7}
KEEP_IMAGE_HOURS=${KEEP_IMAGE_HOURS:-72}

if [ "$(id -u)" -eq 0 ]; then
    SUDO=""
else
    SUDO="sudo"
fi

run_sudo() {
    if [ -n "$SUDO" ]; then
        "$SUDO" "$@"
    else
        "$@"
    fi
}

die() {
    echo "ERROR: $*" >&2
    exit 1
}

require_file() {
    [ -f "$1" ] || die "Missing required file: $1"
}

get_env_value() {
    local key="$1"
    local file="${2:-$ENV_FILE}"
    [ -f "$file" ] || return 0
    grep -E "^[[:space:]]*${key}=" "$file" | tail -n 1 | cut -d= -f2- | sed 's/^[[:space:]]*//;s/[[:space:]]*$//;s/^"//;s/"$//;s/^'\''//;s/'\''$//'
}

url_host() {
    printf '%s' "$1" | sed -E 's#^[a-zA-Z][a-zA-Z0-9+.-]*://##;s#/.*$##;s#:.*$##'
}

print_system_info() {
    echo "System information"
    if [ -f /etc/os-release ]; then
        awk -F= '/^(PRETTY_NAME|ID|VERSION_ID)=/ { gsub(/"/, "", $2); print $1 "=" $2 }' /etc/os-release || true
        os_id=$(awk -F= '/^ID=/ { gsub(/"/, "", $2); print $2 }' /etc/os-release)
        os_version=$(awk -F= '/^VERSION_ID=/ { gsub(/"/, "", $2); print $2 }' /etc/os-release)
        if [ "$os_id" != "ubuntu" ] || [ "$os_version" != "24.04" ]; then
            echo "WARN: this script is tuned for Ubuntu 24.04; continuing on ${os_id:-unknown} ${os_version:-unknown}"
        fi
    fi
    uname -a || true
}

is_podman_docker() {
    local docker_path
    docker_path=$(command -v docker 2>/dev/null || true)
    [ -n "$docker_path" ] || return 1
    "$docker_path" --version 2>&1 | grep -qi podman && return 0
    run_sudo "$docker_path" info 2>&1 | grep -qi podman && return 0
    return 1
}

detect_compose_command() {
    if command -v docker >/dev/null 2>&1 && ! is_podman_docker && run_sudo docker compose version >/dev/null 2>&1; then
        echo "docker compose"
        return
    fi
    if command -v docker-compose >/dev/null 2>&1 && run_sudo docker-compose version >/dev/null 2>&1; then
        echo "docker-compose"
        return
    fi
    if [ -x /usr/local/bin/docker-compose ] && run_sudo /usr/local/bin/docker-compose version >/dev/null 2>&1; then
        echo "/usr/local/bin/docker-compose"
        return
    fi
    echo ""
}

compose_cmd() {
    local command
    command=$(detect_compose_command)
    [ -n "$command" ] || die "Docker Compose is not available"
    if [ "$command" = "docker compose" ]; then
        run_sudo docker compose "$@"
    else
        run_sudo "$command" "$@"
    fi
}

configure_docker_registry_mirrors() {
    local mirrors="$DOCKER_REGISTRY_MIRRORS"
    if [ -z "$mirrors" ] && [ "$DOCKER_INSTALL_REGION" = "domestic" ]; then
        mirrors="$DEFAULT_DOMESTIC_DOCKER_REGISTRY_MIRRORS"
    fi
    [ -n "$mirrors" ] || return 0

    echo "Configure Docker registry mirrors: $mirrors"
    local tmp_file
    tmp_file=$(mktemp)

    if command -v python3 >/dev/null 2>&1; then
        python3 - "$mirrors" "$tmp_file" <<'PY'
import json
import os
import sys

mirrors = [item.strip() for item in sys.argv[1].split(",") if item.strip()]
out_file = sys.argv[2]
config = {}
path = "/etc/docker/daemon.json"
if os.path.exists(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            config = json.load(fh)
    except Exception:
        config = {}
config["registry-mirrors"] = mirrors
with open(out_file, "w", encoding="utf-8") as fh:
    json.dump(config, fh, indent=2, ensure_ascii=False)
    fh.write("\n")
PY
    else
        {
            printf '{\n  "registry-mirrors": [\n'
            local first=1
            local old_ifs=$IFS
            IFS=,
            for mirror in $mirrors; do
                mirror=$(printf '%s' "$mirror" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
                [ -n "$mirror" ] || continue
                [ "$first" -eq 1 ] || printf ',\n'
                printf '    "%s"' "$mirror"
                first=0
            done
            IFS=$old_ifs
            printf '\n  ]\n}\n'
        } > "$tmp_file"
    fi

    run_sudo mkdir -p /etc/docker
    if [ -f /etc/docker/daemon.json ]; then
        run_sudo cp /etc/docker/daemon.json "/etc/docker/daemon.json.bak.$(date +%Y%m%d%H%M%S)" || true
    fi
    run_sudo cp "$tmp_file" /etc/docker/daemon.json
    rm -f "$tmp_file"

    if command -v systemctl >/dev/null 2>&1; then
        run_sudo systemctl restart docker >/dev/null 2>&1 || true
    elif command -v service >/dev/null 2>&1; then
        run_sudo service docker restart >/dev/null 2>&1 || true
    fi
}

ensure_docker_running() {
    if command -v docker >/dev/null 2>&1 && ! is_podman_docker && run_sudo docker info >/dev/null 2>&1; then
        echo "Docker daemon is running"
        return
    fi

    if command -v systemctl >/dev/null 2>&1; then
        run_sudo systemctl enable docker >/dev/null 2>&1 || true
        run_sudo systemctl start docker || true
    elif command -v service >/dev/null 2>&1; then
        run_sudo service docker start || true
    fi

    local i=1
    while [ "$i" -le 20 ]; do
        if command -v docker >/dev/null 2>&1 && ! is_podman_docker && run_sudo docker info >/dev/null 2>&1; then
            echo "Docker daemon is running"
            return
        fi
        sleep 2
        i=$((i + 1))
    done

    command -v systemctl >/dev/null 2>&1 && run_sudo systemctl status docker --no-pager || true
    die "Docker daemon is not running"
}

install_compose_binary() {
    [ -z "$(detect_compose_command)" ] || return 0

    local os arch compose_url
    os=$(uname -s)
    arch=$(uname -m)
    case "$arch" in
        x86_64|amd64) arch="x86_64" ;;
        aarch64|arm64) arch="aarch64" ;;
        *) die "Unsupported architecture for docker-compose binary: $arch" ;;
    esac

    compose_url="https://github.com/docker/compose/releases/download/$COMPOSE_VERSION/docker-compose-$os-$arch"
    echo "Installing docker-compose from $compose_url"
    if command -v curl >/dev/null 2>&1; then
        run_sudo curl -fL "$compose_url" -o /usr/local/bin/docker-compose
    elif command -v wget >/dev/null 2>&1; then
        run_sudo wget -O /usr/local/bin/docker-compose "$compose_url"
    else
        die "Neither curl nor wget is available to install docker-compose"
    fi
    run_sudo chmod +x /usr/local/bin/docker-compose
}

install_docker_if_needed() {
    configure_docker_registry_mirrors

    if command -v docker >/dev/null 2>&1 && ! is_podman_docker && [ -n "$(detect_compose_command)" ]; then
        ensure_docker_running
        return
    fi

    echo "Installing Docker Engine and Compose for Ubuntu 24.04"
    if command -v apt-get >/dev/null 2>&1; then
        run_sudo apt-get update
        run_sudo apt-get install -y ca-certificates curl gnupg lsb-release
        if is_podman_docker; then
            run_sudo apt-get remove -y podman-docker docker || true
        fi
        command -v docker >/dev/null 2>&1 || run_sudo apt-get install -y docker.io
        [ -n "$(detect_compose_command)" ] || run_sudo apt-get install -y docker-compose-v2 || true
        [ -n "$(detect_compose_command)" ] || run_sudo apt-get install -y docker-compose-plugin || true
        [ -n "$(detect_compose_command)" ] || run_sudo apt-get install -y docker-compose || true
    else
        die "This installer expects Ubuntu 24.04 with apt-get"
    fi

    configure_docker_registry_mirrors
    ensure_docker_running
    install_compose_binary
    [ -n "$(detect_compose_command)" ] || die "Docker Compose is not available after installation"
}

docker_login_if_needed() {
    [ -n "$DOCKER_REGISTRY_USERNAME" ] && [ -n "$DOCKER_REGISTRY_PASSWORD" ] || return 0
    echo "Login Docker registry: ${DOCKER_REGISTRY:-default}"
    if [ -n "$DOCKER_REGISTRY" ]; then
        printf '%s' "$DOCKER_REGISTRY_PASSWORD" | run_sudo docker login "$DOCKER_REGISTRY" -u "$DOCKER_REGISTRY_USERNAME" --password-stdin
    else
        printf '%s' "$DOCKER_REGISTRY_PASSWORD" | run_sudo docker login -u "$DOCKER_REGISTRY_USERNAME" --password-stdin
    fi
}

ensure_env_file() {
    if [ -f "$ENV_FILE" ]; then
        return
    fi

    run_sudo mkdir -p "$DEPLOY_DIR"
    if [ -f "$SOURCE_DIR/.env.production.example" ]; then
        run_sudo cp "$SOURCE_DIR/.env.production.example" "$ENV_FILE"
    fi
    die "Missing $ENV_FILE. Fill it on the server, then rerun this script."
}

validate_env_file() {
    local required_keys=(
        DJANGO_SECRET_KEY JWT_SECRET_KEY
        DB_HOST DB_NAME DB_USER
        REDIS_HOST
    )
    if [ "$APP_ENV" = "prod" ]; then
        required_keys+=(
            DJANGO_ALLOWED_HOSTS DB_PASSWORD
            EMAIL_HOST EMAIL_HOST_USER EMAIL_HOST_PASSWORD
        )
    fi

    local key value missing=0
    for key in "${required_keys[@]}"; do
        value=$(get_env_value "$key")
        case "$value" in
            ""|"change-me"|*api.example.com*|"smtp.example.com")
                echo "Missing or placeholder env: $key"
                missing=1
                ;;
        esac
    done

    local oss_type
    oss_type=$(get_env_value OSS_TYPE)
    if [ "${oss_type:-minio}" = "minio" ]; then
        for key in MINIO_ACCESS_KEY MINIO_SECRET_KEY; do
            value=$(get_env_value "$key")
            if [ -z "$value" ]; then
                echo "Missing env for minio: $key"
                missing=1
            fi
        done
    fi

    [ "$missing" -eq 0 ] || die "Server env file is incomplete: $ENV_FILE"

    local api_url api_host allowed_hosts
    api_url="${API_PUBLIC_URL:-$(get_env_value API_PUBLIC_URL || true)}"
    api_host=$(url_host "$api_url")
    allowed_hosts=$(get_env_value DJANGO_ALLOWED_HOSTS || true)
    if [ -n "$api_host" ] && [ -n "$allowed_hosts" ] && [ "$allowed_hosts" != "*" ]; then
        case ",$allowed_hosts," in
            *",$api_host,"*) ;;
            *) echo "WARN: API_PUBLIC_URL host '$api_host' is not listed in DJANGO_ALLOWED_HOSTS" ;;
        esac
    fi
}

prepare_deploy_dir() {
    require_file "$SOURCE_DIR/$COMPOSE_FILE"
    run_sudo mkdir -p "$DEPLOY_DIR" "$DEPLOY_DIR/logs" "$DEPLOY_DIR/storage" "$DEPLOY_DIR/scripts" "$BACKUP_DIR"
    run_sudo mkdir -p "$DEPLOY_DIR/nginx" "$DEPLOY_DIR/certbot/www" "$DEPLOY_DIR/certbot/conf"
    run_sudo mkdir -p "$DEPLOY_DIR/nginx/certs"

    if [ -f "$DEPLOY_DIR/$COMPOSE_FILE" ]; then
        run_sudo cp "$DEPLOY_DIR/$COMPOSE_FILE" "$BACKUP_DIR/$COMPOSE_FILE.$(date +%Y%m%d%H%M%S).bak" || true
    fi

    run_sudo cp "$SOURCE_DIR/$COMPOSE_FILE" "$DEPLOY_DIR/$COMPOSE_FILE"
    run_sudo cp "$SCRIPT_DIR/deploy_docker.sh" "$DEPLOY_DIR/scripts/deploy_docker.sh"
    if [ -f "$SOURCE_DIR/.env.production.example" ]; then
        run_sudo cp "$SOURCE_DIR/.env.production.example" "$DEPLOY_DIR/.env.production.example"
    fi

    # Copy nginx config
    if [ -d "$SOURCE_DIR/nginx" ]; then
        run_sudo cp "$SOURCE_DIR/nginx/nginx.conf.template" "$DEPLOY_DIR/nginx/nginx.conf.template"
        run_sudo cp "$SOURCE_DIR/nginx/start.sh" "$DEPLOY_DIR/nginx/start.sh"
        run_sudo chmod +x "$DEPLOY_DIR/nginx/start.sh"
    fi
}

host_port_in_use() {
    if command -v ss >/dev/null 2>&1; then
        run_sudo ss -ltn "( sport = :$HOST_PORT )" 2>/dev/null | awk 'NR > 1 { found = 1 } END { exit found ? 0 : 1 }'
        return
    fi
    if command -v lsof >/dev/null 2>&1; then
        run_sudo lsof -nP -iTCP:"$HOST_PORT" -sTCP:LISTEN >/dev/null 2>&1
        return
    fi
    return 1
}

host_port_used_by_project() {
    run_sudo docker ps \
        --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" \
        --format '{{.Ports}}' 2>/dev/null | grep -Eq "(^|, |:|\\[::\\]:)$HOST_PORT->"
}

ensure_host_port_available() {
    if ! host_port_in_use; then
        return
    fi
    if host_port_used_by_project; then
        echo "Host port $HOST_PORT is already used by this Compose project; continue"
        return
    fi
    echo "Host port $HOST_PORT usage:"
    command -v ss >/dev/null 2>&1 && run_sudo ss -ltnp "( sport = :$HOST_PORT )" || true
    run_sudo docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}' | grep -E "(NAMES|:$HOST_PORT->|\\[::\\]:$HOST_PORT->)" || true
    die "Host port $HOST_PORT is already in use"
}

pull_image() {
    local image="$1"
    echo "Pull Docker image: $image"
    run_sudo docker pull "$image"
}

ensure_image() {
    [ -n "$DOCKER_IMAGE" ] || DOCKER_IMAGE=$(get_env_value DOCKER_IMAGE || true)
    [ -n "$DOCKER_IMAGE" ] || die "DOCKER_IMAGE is required"

    if pull_image "$DOCKER_IMAGE"; then
        return
    fi

    [ -n "$DOCKER_IMAGE_PULL_CANDIDATES" ] || die "Failed to pull Docker image: $DOCKER_IMAGE"
    echo "Primary image pull failed, try candidate images"
    local old_ifs candidate
    old_ifs=$IFS
    IFS=,
    for candidate in $DOCKER_IMAGE_PULL_CANDIDATES; do
        candidate=$(printf '%s' "$candidate" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
        [ -n "$candidate" ] || continue
        if pull_image "$candidate"; then
            DOCKER_IMAGE="$candidate"
            export DOCKER_IMAGE
            IFS=$old_ifs
            echo "Use candidate image: $DOCKER_IMAGE"
            return
        fi
    done
    IFS=$old_ifs
    die "Failed to pull image from primary and candidates"
}

infer_healthcheck_host() {
    if [ -n "$HEALTHCHECK_HOST" ]; then
        echo "$HEALTHCHECK_HOST"
        return
    fi

    local api_url api_host
    api_url="${API_PUBLIC_URL:-$(get_env_value API_PUBLIC_URL || true)}"
    if [ -n "$api_url" ]; then
        api_host=$(url_host "$api_url")
        if [ -n "$api_host" ]; then
            echo "$api_host"
            return
        fi
    fi

    local configured_host
    configured_host=$(get_env_value HEALTHCHECK_HOST || true)
    if [ -n "$configured_host" ]; then
        echo "$configured_host"
        return
    fi

    local allowed first
    allowed=$(get_env_value DJANGO_ALLOWED_HOSTS || true)
    first=$(printf '%s' "$allowed" | cut -d, -f1 | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')
    if [ -z "$first" ] || [ "$first" = "*" ]; then
        echo "localhost"
    else
        echo "$first"
    fi
}

wait_for_app() {
    local host url i
    host=$(infer_healthcheck_host)
    # Check via nginx on port 80 with Host header (ACME path won't redirect)
    # For the actual health check, use docker exec into the web container
    local container_name="${CONTAINER_NAME:-maomao-api-python-web}"
    echo "Waiting for app to be healthy..."

    for i in $(seq 1 40); do
        if run_sudo docker exec "$container_name" curl -fsS http://127.0.0.1:8000/api/schema/ >/dev/null 2>&1; then
            echo "Docker deploy success!"
            if [ -n "$DOMAIN" ]; then
                echo "API URL: https://$DOMAIN"
            fi
            local api_url
            api_url="${API_PUBLIC_URL:-$(get_env_value API_PUBLIC_URL || true)}"
            if [ -n "$api_url" ]; then
                echo "Public API URL: $api_url"
            fi
            return
        fi
        sleep 3
    done

    echo "App did not become healthy"
    cd "$DEPLOY_DIR"
    compose_cmd --env-file "$ENV_FILE" -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" ps || true
    compose_cmd --env-file "$ENV_FILE" -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" logs --tail=120 || true
    exit 1
}

setup_ssl() {
    [ -n "$DOMAIN" ] || { echo "DOMAIN not set, skipping SSL"; return 0; }
    [ -n "$SSL_EMAIL" ] || { echo "SSL_EMAIL not set, skipping SSL"; return 0; }

    local cert_path="$DEPLOY_DIR/certbot/conf/live/$DOMAIN/fullchain.pem"
    local nginx_cert="$DEPLOY_DIR/nginx/certs/fullchain.pem"
    local nginx_key="$DEPLOY_DIR/nginx/certs/privkey.pem"

    if [ -f "$cert_path" ]; then
        echo "SSL certificate already exists for $DOMAIN, renewing..."
        run_sudo docker run --rm \
            -v "$DEPLOY_DIR/certbot/www:/var/www/certbot" \
            -v "$DEPLOY_DIR/certbot/conf:/etc/letsencrypt" \
            certbot/certbot:latest renew --webroot -w /var/www/certbot --quiet || true
        # Sync renewed certs to nginx
        run_sudo cp "$cert_path" "$nginx_cert"
        run_sudo cp "$DEPLOY_DIR/certbot/conf/live/$DOMAIN/privkey.pem" "$nginx_key"
        run_sudo docker compose -f "$DEPLOY_DIR/$COMPOSE_FILE" exec -T nginx nginx -s reload 2>/dev/null || true
        setup_cert_renewal_cron
        return
    fi

    echo "Obtaining SSL certificate for $DOMAIN..."
    echo "Make sure DNS for $DOMAIN points to this server and port 80 is open."

    # Use webroot mode — nginx must be running and serving /.well-known/acme-challenge/
    run_sudo docker run --rm \
        -v "$DEPLOY_DIR/certbot/www:/var/www/certbot" \
        -v "$DEPLOY_DIR/certbot/conf:/etc/letsencrypt" \
        certbot/certbot:latest certonly --webroot \
        -w /var/www/certbot \
        -d "$DOMAIN" \
        --email "$SSL_EMAIL" \
        --agree-tos \
        --non-interactive \
        --quiet

    if [ -f "$cert_path" ]; then
        echo "SSL certificate obtained successfully for $DOMAIN"
        # Copy real certs to nginx, replacing temp self-signed ones
        run_sudo cp "$cert_path" "$nginx_cert"
        run_sudo cp "$DEPLOY_DIR/certbot/conf/live/$DOMAIN/privkey.pem" "$nginx_key"
        run_sudo docker compose -f "$DEPLOY_DIR/$COMPOSE_FILE" exec -T nginx nginx -s reload 2>/dev/null || true
        setup_cert_renewal_cron
    else
        echo "WARN: Failed to obtain SSL certificate for $DOMAIN. Check DNS resolution and port 80 accessibility."
    fi
}

setup_cert_renewal_cron() {
    [ -n "$DOMAIN" ] || return 0

    local cron_file="/etc/cron.d/maomao-api-python-cert"
    local cert_path="$DEPLOY_DIR/certbot/conf/live/$DOMAIN/fullchain.pem"
    local nginx_cert="$DEPLOY_DIR/nginx/certs/fullchain.pem"
    local nginx_key="$DEPLOY_DIR/nginx/certs/privkey.pem"

    # 每日凌晨3点将证书同步到 nginx 目录并 reload
    run_sudo tee "$cron_file" > /dev/null <<CRONEOF
# Daily: sync Let's Encrypt certs to nginx and reload
0 3 * * * root cp $cert_path $nginx_cert && cp ${DEPLOY_DIR}/certbot/conf/live/$DOMAIN/privkey.pem $nginx_key && cd $DEPLOY_DIR && docker compose -f $COMPOSE_FILE exec -T nginx nginx -s reload >/dev/null 2>&1
CRONEOF
    echo "SSL auto-renewal cron installed ($cron_file)"
}

cleanup() {
    if [ -n "$DOCKER_REGISTRY_USERNAME" ] && [ -n "$DOCKER_REGISTRY_PASSWORD" ]; then
        if [ -n "$DOCKER_REGISTRY" ]; then
            run_sudo docker logout "$DOCKER_REGISTRY" >/dev/null 2>&1 || true
        else
            run_sudo docker logout >/dev/null 2>&1 || true
        fi
    fi
}
trap cleanup EXIT

print_system_info
install_docker_if_needed
ensure_env_file
validate_env_file
prepare_deploy_dir
docker_login_if_needed
ensure_image

echo "Start Docker Compose project: $COMPOSE_PROJECT_NAME"
cd "$DEPLOY_DIR"
export DOCKER_IMAGE APP_ENV HOST_PORT APP_NETWORK CONTAINER_NAME API_PUBLIC_URL DOMAIN
compose_cmd --env-file "$ENV_FILE" -p "$COMPOSE_PROJECT_NAME" -f "$COMPOSE_FILE" up -d --remove-orphans

# 首次获取 SSL 证书（如有配置域名）
setup_ssl

wait_for_app

echo "Clean old Docker images (older than ${KEEP_IMAGE_HOURS}h)"
run_sudo docker image prune -af --filter "until=${KEEP_IMAGE_HOURS}h" || true

echo "Clean old compose backups (keep last 5)"
old_backups=$(ls -1t "$BACKUP_DIR"/*.bak 2>/dev/null | tail -n +6 || true)
if [ -n "$old_backups" ]; then
    while IFS= read -r backup_file; do
        [ -n "$backup_file" ] && run_sudo rm -f "$backup_file"
    done <<EOF
$old_backups
EOF
fi
