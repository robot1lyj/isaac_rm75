#!/usr/bin/env bash
set -euo pipefail

# 唯一正式 VR 采集入口：自动加载 runtime layer、自动 Play，并由 Isaac Lab 独占机器人。
# 本脚本不启动 Quest mapper；运行后在另一个终端执行 start_rm75_vr_reset_stack.sh。

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
CONTAINER_NAME="${FASIM_CONTAINER_NAME:-rm75-isaac-sim}"
CACHE_ROOT="$REPO_ROOT/.cache/isaac-sim"
OUTPUT_ROOT="$REPO_ROOT/outputs"
SCENE_HOST="${RM75_SCENE_HOST:-$REPO_ROOT/scenes/rm75_curling_runtime.usda}"
case "$SCENE_HOST" in
    "$REPO_ROOT"/*)
        SCENE_CONTAINER="/workspace/FaSim-Isaac/${SCENE_HOST#"$REPO_ROOT"/}"
        ;;
    *)
        echo "RM75_SCENE_HOST 必须位于仓库内: $SCENE_HOST" >&2
        exit 3
        ;;
esac
MODE="${ISAACSIM_GUI_MODE:-local}"
WIDTH="${ISAACSIM_GUI_WIDTH:-1280}"
HEIGHT="${ISAACSIM_GUI_HEIGHT:-720}"
RESET_MODE="${RM75_RESET_MODE:-fixed}"
RESET_SEED="${RM75_RESET_SEED:-20260826}"
RESET_ONLY="${RM75_RESET_ONLY:-0}"
AUTO_RESET_COUNT="${RM75_AUTO_RESET_COUNT:-0}"
AUTO_RECORD_STEPS="${RM75_AUTO_RECORD_STEPS:-0}"
DATASET_HOST="${RM75_DATASET_HOST:-}"
RESET_MANIFEST_HOST="${RM75_RESET_MANIFEST_HOST:-}"
PRODUCTION_MANIFEST_HOST="${RM75_PRODUCTION_MANIFEST_HOST:-}"

usage() {
    cat <<'EOF'
用法：
  ACCEPT_EULA=Y ./scripts/run_rm75_vr_reset_runtime.sh
  ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless RM75_AUTO_RESET_COUNT=10 \
    ./scripts/run_rm75_vr_reset_runtime.sh
  ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless RM75_RESET_MODE=reachable_xy \
    RM75_RESET_SEED=20260826 RM75_AUTO_RESET_COUNT=9 \
    ./scripts/run_rm75_vr_reset_runtime.sh
  ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless RM75_RESET_MODE=reachable_xy \
    RM75_PRODUCTION_MANIFEST_HOST=outputs/datasets/rm75_mimic/d2a_reset_scan.json \
    RM75_AUTO_RESET_COUNT=8 ./scripts/run_rm75_vr_reset_runtime.sh
  ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless RM75_AUTO_RECORD_STEPS=9 \
    ./scripts/run_rm75_vr_reset_runtime.sh

说明：
  local（默认）自动加载 runtime layer、自动 Play、固定 work_ready reset，不手工打开 USD。
  headless 可运行 reset 门禁或 Recorder A/B+HDF5 门禁，完成后自动退出。
  live 运行后，另开终端执行 ./scripts/start_rm75_vr_reset_stack.sh。
  采集模式禁止运行 start_isaac_vr_stack.sh 的默认 Mink/trajectory 控制链。

可选环境变量：
  FASIM_IMAGE/FASIM_CONTAINER_NAME
  ISAACSIM_GUI_MODE=local|headless
  ISAACSIM_GUI_WIDTH/HEIGHT（默认 1280×720）
  RM75_RESET_MODE=fixed|reachable_xy（默认 fixed）
  RM75_RESET_SEED（默认 20260826）
  RM75_RESET_ONLY=0|1（默认 0；只跑 reset/Grip 门禁时设为 1）
  RM75_AUTO_RESET_COUNT（默认 0）
  RM75_AUTO_RECORD_STEPS（默认 0；建议门禁值 9）
  RM75_DATASET_HOST（可选，必须是 outputs/ 下尚不存在的 .hdf5）
  RM75_RESET_MANIFEST_HOST（可选，必须是 outputs/ 下尚不存在的 .json）
  RM75_PRODUCTION_MANIFEST_HOST（reachable_xy 必须提供；默认使用 D2A manifest）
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
    echo "请先设置 ACCEPT_EULA=Y" >&2
    exit 2
fi
if [ ! -f "$SCENE_HOST" ]; then
    echo "缺少运行场景层: $SCENE_HOST" >&2
    exit 3
fi
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "未找到本地镜像: $IMAGE" >&2
    exit 3
fi
if docker inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
    echo "容器名已占用: $CONTAINER_NAME；先退出旧 Isaac 进程。" >&2
    exit 4
fi
if ! [[ "$WIDTH" =~ ^[1-9][0-9]*$ && "$HEIGHT" =~ ^[1-9][0-9]*$ ]]; then
    echo "ISAACSIM_GUI_WIDTH/HEIGHT 必须是正整数" >&2
    exit 4
fi
if ! [[ "$AUTO_RESET_COUNT" =~ ^[0-9]+$ ]]; then
    echo "RM75_AUTO_RESET_COUNT 必须是非负整数" >&2
    exit 4
fi
if ! [[ "$AUTO_RECORD_STEPS" =~ ^[0-9]+$ ]]; then
    echo "RM75_AUTO_RECORD_STEPS 必须是非负整数" >&2
    exit 4
fi
case "$RESET_MODE" in
    fixed|reachable_xy) ;;
    *)
        echo "RM75_RESET_MODE 只能是 fixed 或 reachable_xy" >&2
        exit 4
        ;;
esac
if ! [[ "$RESET_SEED" =~ ^[0-9]+$ ]]; then
    echo "RM75_RESET_SEED 必须是非负整数" >&2
    exit 4
fi
if ! [[ "$RESET_ONLY" =~ ^[01]$ ]]; then
    echo "RM75_RESET_ONLY 必须是 0 或 1" >&2
    exit 4
fi
if [ "$AUTO_RESET_COUNT" -gt 0 ] && [ "$AUTO_RECORD_STEPS" -gt 0 ]; then
    echo "RM75_AUTO_RESET_COUNT 与 RM75_AUTO_RECORD_STEPS 不能同时启用" >&2
    exit 4
fi

case "$MODE" in
    local|headless) ;;
    *)
        echo "采集 runtime 的 ISAACSIM_GUI_MODE 只能是 local 或 headless" >&2
        echo "通用空 Stage 的 WebRTC 选项仍由 scripts/run_isaac_gui.sh 保留。" >&2
        exit 4
        ;;
esac
if { [ "$AUTO_RESET_COUNT" -gt 0 ] || [ "$AUTO_RECORD_STEPS" -gt 0 ]; } \
    && [ "$MODE" != "headless" ]; then
    echo "自动门禁必须配合 ISAACSIM_GUI_MODE=headless" >&2
    exit 4
fi

dataset_args=()
if [ -n "$DATASET_HOST" ]; then
    DATASET_HOST="$(realpath -m "$DATASET_HOST")"
    case "$DATASET_HOST" in
        "$OUTPUT_ROOT"/*)
            DATASET_CONTAINER="/workspace/FaSim-Isaac/outputs/${DATASET_HOST#"$OUTPUT_ROOT"/}"
            ;;
        *)
            echo "RM75_DATASET_HOST 必须位于 $OUTPUT_ROOT 下" >&2
            exit 4
            ;;
    esac
    if [ -e "$DATASET_HOST" ]; then
        echo "拒绝覆盖已有数据集: $DATASET_HOST" >&2
        exit 4
    fi
    dataset_args=(--dataset-file "$DATASET_CONTAINER")
fi

manifest_args=()
if [ -n "$RESET_MANIFEST_HOST" ]; then
    RESET_MANIFEST_HOST="$(realpath -m "$RESET_MANIFEST_HOST")"
    case "$RESET_MANIFEST_HOST" in
        "$OUTPUT_ROOT"/*)
            RESET_MANIFEST_CONTAINER="/workspace/FaSim-Isaac/outputs/${RESET_MANIFEST_HOST#"$OUTPUT_ROOT"/}"
            ;;
        *)
            echo "RM75_RESET_MANIFEST_HOST 必须位于 $OUTPUT_ROOT 下" >&2
            exit 4
            ;;
    esac
    if [ -e "$RESET_MANIFEST_HOST" ]; then
        echo "拒绝覆盖已有 reset manifest: $RESET_MANIFEST_HOST" >&2
        exit 4
    fi
    manifest_args=(--reset-manifest-file "$RESET_MANIFEST_CONTAINER")
fi

production_manifest_args=()
if [ "$RESET_MODE" = "reachable_xy" ] && [ -z "$PRODUCTION_MANIFEST_HOST" ]; then
    PRODUCTION_MANIFEST_HOST="$REPO_ROOT/outputs/datasets/rm75_mimic/d2a_reset_scan.json"
fi
if [ -n "$PRODUCTION_MANIFEST_HOST" ]; then
    PRODUCTION_MANIFEST_HOST="$(realpath -m "$PRODUCTION_MANIFEST_HOST")"
    case "$PRODUCTION_MANIFEST_HOST" in
        "$OUTPUT_ROOT"/*)
            PRODUCTION_MANIFEST_CONTAINER="/workspace/FaSim-Isaac/outputs/${PRODUCTION_MANIFEST_HOST#"$OUTPUT_ROOT"/}"
            ;;
        *)
            echo "RM75_PRODUCTION_MANIFEST_HOST 必须位于 $OUTPUT_ROOT 下" >&2
            exit 4
            ;;
    esac
    if [ ! -f "$PRODUCTION_MANIFEST_HOST" ]; then
        echo "缺少 production manifest: $PRODUCTION_MANIFEST_HOST" >&2
        exit 4
    fi
    production_manifest_args=(--production-manifest-file "$PRODUCTION_MANIFEST_CONTAINER")
fi

reset_only_args=()
if [ "$RESET_ONLY" = "1" ]; then
    reset_only_args=(--reset-only)
fi

mkdir -p \
    "$CACHE_ROOT/kit-cache" \
    "$CACHE_ROOT/kit-data" \
    "$CACHE_ROOT/kit-logs" \
    "$OUTPUT_ROOT"

docker_args=(
    run
    --rm
    --name "$CONTAINER_NAME"
    --gpus all
    --network host
    --ipc host
    --user ubuntu
    --env HOME=/home/ubuntu
    --env ACCEPT_EULA=Y
    --env ROS_LOCALHOST_ONLY=1
    --env "PRIVACY_CONSENT=${PRIVACY_CONSENT:-Y}"
    --volume "$REPO_ROOT:/workspace/FaSim-Isaac:ro"
    --volume "$OUTPUT_ROOT:/workspace/FaSim-Isaac/outputs:rw"
    --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache:rw"
    --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data:rw"
    --volume "$CACHE_ROOT/kit-logs:/home/ubuntu/.nvidia-omniverse/logs:rw"
    --entrypoint /isaac-sim/python.sh
)

if [ "$MODE" = "local" ]; then
    display="${DISPLAY:-}"
    if [ -z "$display" ]; then
        echo "local 模式未检测到 DISPLAY" >&2
        exit 4
    fi
    xauthority="${XAUTHORITY:-/run/user/$(id -u)/gdm/Xauthority}"
    if [ ! -r "$xauthority" ]; then
        echo "XAUTHORITY 不存在或不可读: $xauthority" >&2
        exit 4
    fi
    display_number="${display#*:}"
    display_number="${display_number%%.*}"
    x_socket="/tmp/.X11-unix/X${display_number}"
    if [ ! -S "$x_socket" ]; then
        echo "未找到 X11 socket: $x_socket" >&2
        exit 4
    fi
    docker_args+=(
        --env "DISPLAY=$display"
        --env XAUTHORITY=/tmp/.Xauthority
        --env QT_X11_NO_MITSHM=1
        --volume /tmp/.X11-unix:/tmp/.X11-unix:ro
        --volume "$xauthority:/tmp/.Xauthority:ro"
    )
fi

if [ -t 0 ] && [ -t 1 ]; then
    docker_args+=(--interactive --tty)
fi

exec docker "${docker_args[@]}" "$IMAGE" \
    /workspace/FaSim-Isaac/scripts/run_rm75_vr_reset_runtime.py \
    --scene "$SCENE_CONTAINER" \
    --mode "$MODE" \
    --width "$WIDTH" \
    --height "$HEIGHT" \
    --reset-mode "$RESET_MODE" \
    --reset-seed "$RESET_SEED" \
    --auto-reset-count "$AUTO_RESET_COUNT" \
    --auto-record-steps "$AUTO_RECORD_STEPS" \
    "${dataset_args[@]}" \
    "${manifest_args[@]}" \
    "${production_manifest_args[@]}" \
    "${reset_only_args[@]}"
