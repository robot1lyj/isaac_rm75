#!/usr/bin/env bash
set -Eeuo pipefail

# Open the tracked formal USD with Isaac Sim 5.1 and validate its full
# RM75/OmniPicker/Scout/curling/camera composition.  Only Kit cache is writable.
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
CACHE_ROOT="${RM75_ASSET_CACHE_ROOT:-$REPO_ROOT/.cache/asset-validation}"
SCENE_CONTAINER=/workspace/FaSim-Isaac/assets/rm75_curling/RM75_scout_curling_scene_v003.usd

if [[ "${ACCEPT_EULA:-}" != "Y" ]]; then
    echo "请先设置 ACCEPT_EULA=Y" >&2
    exit 2
fi
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "未找到镜像: $IMAGE" >&2
    exit 3
fi
mkdir -p "$CACHE_ROOT/kit-cache" "$CACHE_ROOT/kit-data" "$CACHE_ROOT/kit-logs"

exec docker run --rm --gpus all --network host --user ubuntu \
    --env HOME=/home/ubuntu --env ACCEPT_EULA=Y --env PYTHONUNBUFFERED=1 \
    --env PRIVACY_CONSENT="${PRIVACY_CONSENT:-Y}" \
    --volume "$REPO_ROOT:/workspace/FaSim-Isaac:ro" \
    --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache:rw" \
    --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data:rw" \
    --volume "$CACHE_ROOT/kit-logs:/isaac-sim/kit/logs:rw" \
    --entrypoint /isaac-sim/python.sh "$IMAGE" \
    /workspace/FaSim-Isaac/scripts/validate_rm75_scout_curling_scene_v003.py \
    "$SCENE_CONTAINER"
