#!/usr/bin/env bash
# 渲染 nginx/systemd 配置到 deploy/out/。用法: ./deploy/render.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
set -a; . "${DEPLOY_ENV:-$DIR/deploy.env}"; set +a
VARS='${BASE_PATH} ${WEB_DIR} ${APP_DIR} ${SERVICE_USER} ${BACKEND_HOST} ${BACKEND_PORT}'
mkdir -p "$DIR/out"
envsubst "$VARS" < "$DIR/nginx-master_chef.conf.template" > "$DIR/out/master_chef.nginx.conf"
envsubst "$VARS" < "$DIR/master_chef.service.template"   > "$DIR/out/master_chef.service"
echo "已生成 $DIR/out/{master_chef.nginx.conf,master_chef.service}"
