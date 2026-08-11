#!/usr/bin/env bash
set -euo pipefail

# 启动一个不加载任何项目场景的 Isaac Sim 5.1.0 WebRTC GUI。
# 项目资产只读挂载；组合 USD 只能保存到 outputs/gui_assembly/。

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0}"
CACHE_ROOT="$REPO_ROOT/.cache/isaac-sim"
OUTPUT_ROOT="$REPO_ROOT/outputs/gui_assembly"

usage() {
    cat <<'EOF'
用法：
  ACCEPT_EULA=Y ./scripts/run_isaac_gui.sh

说明：
  启动空白 Isaac Sim Stage，不加载旧场景或机器人 USD。
  GUI 中的组合文件请保存到 /workspace/FaSim-Isaac/outputs/gui_assembly/。

可选环境变量：
  FASIM_IMAGE     使用的本地镜像，默认 fasim-isaac:5.1.0
  ISAACSIM_HOST   WebRTC 客户端访问的主机地址，默认由镜像决定
EOF
}

case "${1:-}" in
    "") ;;
    -h|--help)
        usage
        exit 0
        ;;
    *)
        usage >&2
        exit 2
        ;;
esac

if [ "${ACCEPT_EULA:-}" != "Y" ]; then
    echo "请先阅读并接受 NVIDIA Isaac Sim EULA，然后设置: export ACCEPT_EULA=Y" >&2
    echo "https://www.nvidia.com/en-us/agreements/enterprise-software/isaac-sim-additional-software-and-materials-license/" >&2
    exit 2
fi

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "未找到本地镜像: $IMAGE" >&2
    exit 3
fi

mkdir -p \
    "$CACHE_ROOT/kit-cache" \
    "$CACHE_ROOT/kit-data" \
    "$CACHE_ROOT/kit-logs" \
    "$OUTPUT_ROOT"

docker_args=(
    run
    --rm
    --gpus all
    --network host
    --user ubuntu
    --env HOME=/home/ubuntu
    --env ACCEPT_EULA=Y
    --volume "$REPO_ROOT:/workspace/FaSim-Isaac:ro"
    --volume "$OUTPUT_ROOT:/workspace/FaSim-Isaac/outputs/gui_assembly:rw"
    --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache:rw"
    --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data:rw"
    --volume "$CACHE_ROOT/kit-logs:/isaac-sim/kit/logs:rw"
)

if [ -n "${ISAACSIM_HOST:-}" ]; then
    docker_args+=(--env "ISAACSIM_HOST=$ISAACSIM_HOST")
fi

if [ -t 0 ] && [ -t 1 ]; then
    docker_args+=(--interactive --tty)
fi

exec docker "${docker_args[@]}" "$IMAGE"
