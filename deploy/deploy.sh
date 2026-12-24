#!/usr/bin/env bash
# 构建前端 (子路径取自 BASE_PATH) 并发布。用法: ./deploy/deploy.sh
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
set -a; . "${DEPLOY_ENV:-$DIR/deploy.env}"; set +a

cd "$DIR/../frontend"
npm ci
VITE_BASE_PATH="${BASE_PATH}/" npm run build
mkdir -p "$WEB_DIR"
rsync -a --delete dist/ "$WEB_DIR"/
echo "前端已发布到 $WEB_DIR"
