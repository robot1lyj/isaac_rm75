#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
CONTAINER_NAME="${FASIM_REPLAY_CONTAINER_NAME:-rm75-collection-replay}"
CACHE_ROOT="$REPO_ROOT/.cache/isaac-sim"
OUTPUT_ROOT="$REPO_ROOT/outputs"
SCENE_HOST="${RM75_SCENE_HOST:-$REPO_ROOT/scenes/rm75_curling_runtime.usda}"
EPISODE="${RM75_REPLAY_EPISODE:-demo_0}"

if [ "$#" -ne 1 ]; then
    echo "用法: ACCEPT_EULA=Y $0 outputs/datasets/<file>.hdf5" >&2
    exit 2
fi
if [ "${ACCEPT_EULA:-}" != "Y" ]; then
    echo "请先设置 ACCEPT_EULA=Y" >&2
    exit 2
fi
DATASET_HOST="$(realpath "$1")"
case "$DATASET_HOST" in
    "$OUTPUT_ROOT"/*) ;;
    *)
        echo "数据集必须位于 $OUTPUT_ROOT 下" >&2
        exit 3
        ;;
esac
if [ ! -f "$SCENE_HOST" ]; then
    echo "缺少运行场景层: $SCENE_HOST" >&2
    exit 3
fi
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "未找到本地镜像: $IMAGE" >&2
    exit 3
fi
if docker inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
    echo "容器名已占用: $CONTAINER_NAME" >&2
    exit 4
fi

DATASET_CONTAINER="/workspace/FaSim-Isaac/outputs/${DATASET_HOST#"$OUTPUT_ROOT"/}"
SCENE_CONTAINER="/workspace/FaSim-Isaac/${SCENE_HOST#"$REPO_ROOT"/}"
mkdir -p "$CACHE_ROOT/kit-cache" "$CACHE_ROOT/kit-data" "$CACHE_ROOT/kit-logs"

exec docker run --rm --name "$CONTAINER_NAME" --gpus all --network host --ipc host \
    --user ubuntu \
    --env HOME=/home/ubuntu \
    --env ACCEPT_EULA=Y \
    --env "PRIVACY_CONSENT=${PRIVACY_CONSENT:-Y}" \
    --volume "$REPO_ROOT:/workspace/FaSim-Isaac:ro" \
    --volume "$OUTPUT_ROOT:/workspace/FaSim-Isaac/outputs:ro" \
    --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache:rw" \
    --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data:rw" \
    --volume "$CACHE_ROOT/kit-logs:/home/ubuntu/.nvidia-omniverse/logs:rw" \
    --entrypoint /isaac-sim/python.sh \
    "$IMAGE" /workspace/FaSim-Isaac/scripts/replay_rm75_collection.py \
    --dataset-file "$DATASET_CONTAINER" \
    --scene "$SCENE_CONTAINER" \
    --episode "$EPISODE"
