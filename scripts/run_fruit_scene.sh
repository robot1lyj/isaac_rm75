#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0}"
SCENE_REL="${1:-scenes/rm75_omnipicker_fruit.usda}"
CACHE_ROOT="$REPO_ROOT/.cache/isaac-sim"

if [ "${ACCEPT_EULA:-}" != "Y" ]; then
    echo "请先阅读并接受 NVIDIA Isaac Sim EULA，然后设置: export ACCEPT_EULA=Y" >&2
    echo "https://www.nvidia.com/en-us/agreements/enterprise-software/isaac-sim-additional-software-and-materials-license/" >&2
    exit 2
fi

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "未找到本地镜像: $IMAGE" >&2
    exit 3
fi

if [ ! -f "$REPO_ROOT/$SCENE_REL" ]; then
    echo "未找到场景: $REPO_ROOT/$SCENE_REL" >&2
    exit 4
fi

mkdir -p \
    "$CACHE_ROOT/kit-cache" \
    "$CACHE_ROOT/kit-data" \
    "$CACHE_ROOT/kit-logs"

docker_args=(
    run
    --rm
    --gpus all
    --user ubuntu
    --env HOME=/home/ubuntu
    --env ACCEPT_EULA=Y
    --publish 47998:47998/udp
    --publish 49100:49100/tcp
    --volume "$REPO_ROOT:/workspace/FaSim-Isaac:ro"
    --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache"
    --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data"
    --volume "$CACHE_ROOT/kit-logs:/isaac-sim/kit/logs"
)

if [ -t 0 ] && [ -t 1 ]; then
    docker_args+=(--interactive --tty)
fi

exec docker "${docker_args[@]}" \
    "$IMAGE" \
    "/workspace/FaSim-Isaac/$SCENE_REL"
