#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0}"
OUTPUT_REL="${1:-outputs/original_rm75_pick_place}"
CACHE_ROOT="$REPO_ROOT/.cache/isaac-sim"

if [ "${ACCEPT_EULA:-}" != "Y" ]; then
    echo "请先设置 ACCEPT_EULA=Y" >&2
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
    "$REPO_ROOT/$OUTPUT_REL"

docker run --rm --gpus all --user ubuntu \
    --env HOME=/home/ubuntu \
    --env ACCEPT_EULA=Y \
    --volume "$REPO_ROOT:/workspace/FaSim-Isaac:ro" \
    --volume "$REPO_ROOT/$OUTPUT_REL:/workspace/FaSim-Isaac/$OUTPUT_REL:rw" \
    --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache" \
    --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data" \
    --volume "$CACHE_ROOT/kit-logs:/isaac-sim/kit/logs" \
    --entrypoint /isaac-sim/python.sh \
    "$IMAGE" \
    /workspace/FaSim-Isaac/scripts/run_original_pick_place.py \
    --output-dir "/workspace/FaSim-Isaac/$OUTPUT_REL"
