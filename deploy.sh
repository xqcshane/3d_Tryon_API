#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

fail() { echo "$1" >&2; exit 1; }
command -v docker >/dev/null || fail "请先安装 Docker 和 Docker Compose v2。"
docker compose version >/dev/null || fail "请安装 Docker Compose v2。"
docker info >/dev/null || fail "无法连接 Docker，请检查引擎状态和当前用户权限。"
docker compose config -q

echo "正在构建并启动 EasyWear 服务…"
if ! docker compose up -d --build --wait --wait-timeout 120; then
    docker compose ps -a >&2 || true
    docker compose logs --tail 50 rig >&2 || true
    fail "部署失败，请检查以上日志及 5577 端口占用情况。"
fi
echo "服务已通过健康检查。接口文档 http://localhost:5577/docs"
