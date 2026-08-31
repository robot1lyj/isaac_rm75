#!/usr/bin/env bash
set -Eeuo pipefail

# One-click live Quest collection entry.  The Isaac Lab runtime remains the
# sole articulation writer; this wrapper only owns its docker process and the
# in-container ROS 2 Quest mapper process.
# Contract: input is the v003 runtime scene, D2A production manifest, and a
# Quest host/tag; output is one new HDF5 source plus its reset manifest/logs.
# Side effects are limited to the declared outputs and two child processes;
# the EXIT trap stops only those children and never deletes partial evidence.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd -P)"
OUTPUT_ROOT="$REPO_ROOT/outputs"
DATASET_ROOT="$OUTPUT_ROOT/datasets"
LOG_ROOT="$OUTPUT_ROOT/logs"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
SCENE_HOST="${RM75_SCENE_HOST:-$REPO_ROOT/scenes/rm75_curling_runtime.usda}"
PRODUCTION_MANIFEST_HOST="${RM75_PRODUCTION_MANIFEST_HOST:-$REPO_ROOT/outputs/datasets/rm75_mimic/d2a_reset_scan.json}"
QUEST_HOST="${RM75_QUEST_HOST:-172.31.1.196}"
GUI_MODE="${RM75_COLLECTION_GUI_MODE:-${ISAACSIM_GUI_MODE:-local}}"
RESET_SEED="${RM75_RESET_SEED:-20260826}"
READY_TIMEOUT_S="${RM75_COLLECTION_READY_TIMEOUT_S:-300}"
MAPPER_TIMEOUT_S="${RM75_COLLECTION_MAPPER_TIMEOUT_S:-30}"
TAG=""

usage() {
    cat <<'EOF'
用法：
  ACCEPT_EULA=Y ./scripts/run_rm75_vr_collection.sh --tag <name>

职责：
  启动唯一 Isaac Lab VR collection runtime 和 Quest HTTP/WebSocket mapper；
  live 运行由真人在 Quest 中完成，A 保存当前 episode，B 放弃并 reset。
  产物自动写入 outputs/datasets/，日志写入 outputs/logs/，不覆盖已有文件。

选项：
  --tag <name>  产物标签，只允许字母、数字、下划线和连字符；省略时使用时间戳。
  --help        显示本帮助。

常用环境变量：
  FASIM_IMAGE、RM75_QUEST_HOST、RM75_COLLECTION_GUI_MODE=local|headless、
  RM75_SCENE_HOST、RM75_PRODUCTION_MANIFEST_HOST、RM75_RESET_SEED、
  RM75_COLLECTION_READY_TIMEOUT_S、RM75_COLLECTION_MAPPER_TIMEOUT_S。

启动后：
  Quest 页面：http://<RM75_QUEST_HOST>:8080
  WebSocket：ws-direct://<RM75_QUEST_HOST>:8443
  运行状态和 reset 编号见终端；完整日志见 outputs/logs/。
EOF
}

while (($# > 0)); do
    case "$1" in
        --help|-h)
            usage
            exit 0
            ;;
        --tag)
            if (($# < 2)) || [[ -z "$2" ]]; then
                echo "--tag 需要非空值" >&2
                exit 2
            fi
            TAG="$2"
            shift 2
            ;;
        *)
            echo "不支持的参数: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ -z "$TAG" ]]; then
    TAG="$(date +%Y%m%dT%H%M%S)"
fi
if [[ ! "$TAG" =~ ^[A-Za-z0-9_-]+$ ]]; then
    echo "tag 只能包含字母、数字、下划线和连字符: $TAG" >&2
    exit 2
fi
if [[ ! "$QUEST_HOST" =~ ^[A-Za-z0-9_.:-]+$ ]]; then
    echo "RM75_QUEST_HOST 含有不安全字符: $QUEST_HOST" >&2
    exit 2
fi
if [[ ! "$RESET_SEED" =~ ^[0-9]+$ ]]; then
    echo "RM75_RESET_SEED 必须是非负整数: $RESET_SEED" >&2
    exit 2
fi
if [[ ! "$READY_TIMEOUT_S" =~ ^[1-9][0-9]*$ || ! "$MAPPER_TIMEOUT_S" =~ ^[1-9][0-9]*$ ]]; then
    echo "collection ready/mapper timeout 必须是正整数" >&2
    exit 2
fi
case "$GUI_MODE" in
    local|headless) ;;
    *) echo "RM75_COLLECTION_GUI_MODE 只能是 local 或 headless: $GUI_MODE" >&2; exit 2 ;;
esac

if [[ "${ACCEPT_EULA:-}" != "Y" ]]; then
    echo "请先设置 ACCEPT_EULA=Y" >&2
    exit 2
fi
if ! command -v docker >/dev/null 2>&1; then
    echo "缺少 docker 命令" >&2
    exit 3
fi
if ! command -v nvidia-smi >/dev/null 2>&1 || ! nvidia-smi -L >/dev/null 2>&1; then
    echo "未检测到可用 NVIDIA GPU；本项目唯一运行基准是本机 RTX 4060 Ti" >&2
    exit 3
fi
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "未找到本地镜像: $IMAGE" >&2
    exit 3
fi

case "$SCENE_HOST" in
    "$REPO_ROOT"/*) ;;
    *) echo "RM75_SCENE_HOST 必须位于仓库内: $SCENE_HOST" >&2; exit 4 ;;
esac
if [[ ! -f "$SCENE_HOST" ]]; then
    echo "缺少 VR 运行场景: $SCENE_HOST" >&2
    exit 3
fi
case "$PRODUCTION_MANIFEST_HOST" in
    "$OUTPUT_ROOT"/*) ;;
    *) echo "RM75_PRODUCTION_MANIFEST_HOST 必须位于 outputs/ 下: $PRODUCTION_MANIFEST_HOST" >&2; exit 4 ;;
esac
if [[ ! -f "$PRODUCTION_MANIFEST_HOST" ]]; then
    echo "缺少已冻结的 production manifest: $PRODUCTION_MANIFEST_HOST" >&2
    exit 3
fi
python3 - "$PRODUCTION_MANIFEST_HOST" <<'PY'
import json
import sys
from pathlib import Path

manifest = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
if manifest.get("stage") != "d2a_reset_scan" or manifest.get("status") != "completed":
    raise SystemExit("production manifest is not a completed d2a_reset_scan")
region = manifest.get("production_region")
if not isinstance(region, dict):
    raise SystemExit("production manifest lacks production_region")
anchors = region.get("source_anchor_offsets")
if not isinstance(anchors, list) or len(anchors) != 9:
    raise SystemExit("production manifest must contain exactly 9 source anchors")
if int(region.get("source_anchor_successes", 0)) < 8:
    raise SystemExit("production source anchors do not meet the 8/9 gate")
print(
    "RM75_VR_COLLECTION_PREFLIGHT_OK"
    f" region={region.get('bounds_m')}"
    f" anchors={region.get('source_anchor_successes')}/{len(anchors)}"
)
PY

if [[ -n "${FASIM_COLLECTION_CONTAINER_NAME:-}" ]]; then
    CONTAINER_NAME="$FASIM_COLLECTION_CONTAINER_NAME"
elif [[ -n "${FASIM_CONTAINER_NAME:-}" ]]; then
    CONTAINER_NAME="$FASIM_CONTAINER_NAME"
else
    CONTAINER_NAME="rm75-vr-${TAG}"
fi
if [[ ! "$CONTAINER_NAME" =~ ^[A-Za-z0-9_.-]+$ ]]; then
    echo "collection container name 含有不安全字符: $CONTAINER_NAME" >&2
    exit 4
fi
if docker inspect "$CONTAINER_NAME" >/dev/null 2>&1; then
    echo "容器名已占用，拒绝影响已有进程: $CONTAINER_NAME" >&2
    exit 4
fi

if command -v ss >/dev/null 2>&1; then
    for port in 8080 8443; do
        if ss -ltnH | awk -v needle=":$port" '$4 ~ (needle "$|\\]" needle "$" ) {found=1} END {exit !found}'; then
            echo "Quest mapper 端口已被占用: $port；不会杀掉已有进程" >&2
            exit 4
        fi
    done
elif command -v lsof >/dev/null 2>&1; then
    for port in 8080 8443; do
        if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
            echo "Quest mapper 端口已被占用: $port；不会杀掉已有进程" >&2
            exit 4
        fi
    done
else
    echo "警告：缺少 ss/lsof，跳过 Quest 端口占用检查" >&2
fi

mkdir -p "$DATASET_ROOT" "$LOG_ROOT"
DATASET_HOST="$DATASET_ROOT/rm75_vr_${TAG}.hdf5"
RESET_MANIFEST_HOST="$DATASET_ROOT/rm75_vr_${TAG}.json"
RUNTIME_LOG="$LOG_ROOT/rm75_vr_${TAG}.runtime.log"
MAPPER_LOG="$LOG_ROOT/rm75_vr_${TAG}.mapper.log"
for artifact in "$DATASET_HOST" "$RESET_MANIFEST_HOST" "$RUNTIME_LOG" "$MAPPER_LOG"; do
    if [[ -e "$artifact" ]]; then
        echo "拒绝覆盖已有采集产物: $artifact" >&2
        exit 4
    fi
done

runtime_pid=""
mapper_pid=""
cleanup() {
    local status=$?
    trap - EXIT INT TERM
    if [[ -n "$mapper_pid" ]] && kill -0 "$mapper_pid" 2>/dev/null; then
        kill "$mapper_pid" 2>/dev/null || true
    fi
    if [[ -n "$runtime_pid" ]] && kill -0 "$runtime_pid" 2>/dev/null; then
        kill "$runtime_pid" 2>/dev/null || true
    fi
    if [[ -n "$mapper_pid" ]]; then
        wait "$mapper_pid" 2>/dev/null || true
    fi
    if [[ -n "$runtime_pid" ]]; then
        wait "$runtime_pid" 2>/dev/null || true
    fi
    exit "$status"
}
trap cleanup EXIT INT TERM

echo "RM75_VR_COLLECTION_START tag=$TAG container=$CONTAINER_NAME reset_mode=reachable_xy"
echo "Quest Browser: http://$QUEST_HOST:8080"
echo "Quest WebSocket: ws-direct://$QUEST_HOST:8443"
echo "A=保存当前成功 episode；B=放弃当前 episode 并 reset；Grip release/press 用于重武装"
echo "初始 reset 编号=1；运行日志=$RUNTIME_LOG；mapper 日志=$MAPPER_LOG"
echo "HDF5=$DATASET_HOST"
echo "manifest=$RESET_MANIFEST_HOST"

(
    exec env \
        ACCEPT_EULA=Y \
        FASIM_IMAGE="$IMAGE" \
        FASIM_CONTAINER_NAME="$CONTAINER_NAME" \
        ISAACSIM_GUI_MODE="$GUI_MODE" \
        RM75_RESET_MODE=reachable_xy \
        RM75_RESET_SEED="$RESET_SEED" \
        RM75_AUTO_RESET_COUNT=0 \
        RM75_AUTO_RECORD_STEPS=0 \
        RM75_RESET_ONLY=0 \
        RM75_SCENE_HOST="$SCENE_HOST" \
        RM75_PRODUCTION_MANIFEST_HOST="$PRODUCTION_MANIFEST_HOST" \
        RM75_DATASET_HOST="$DATASET_HOST" \
        RM75_RESET_MANIFEST_HOST="$RESET_MANIFEST_HOST" \
        PRIVACY_CONSENT="${PRIVACY_CONSENT:-Y}" \
        "$SCRIPT_DIR/run_rm75_vr_reset_runtime.sh"
) >"$RUNTIME_LOG" 2>&1 &
runtime_pid=$!

runtime_ready=0
for ((elapsed = 0; elapsed < READY_TIMEOUT_S; elapsed++)); do
    if grep -q 'RM75_VR_RESET_RUNTIME_READY' "$RUNTIME_LOG" 2>/dev/null; then
        runtime_ready=1
        break
    fi
    if ! kill -0 "$runtime_pid" 2>/dev/null; then
        runtime_status=1
        wait "$runtime_pid" || runtime_status=$?
        echo "Isaac collection runtime 启动失败 status=$runtime_status；证据保留在 $RUNTIME_LOG" >&2
        exit "$runtime_status"
    fi
    sleep 1
done
if [[ "$runtime_ready" != 1 ]]; then
    echo "等待 Isaac collection runtime 超时；证据保留在 $RUNTIME_LOG" >&2
    exit 5
fi

(
    exec env \
        FASIM_CONTAINER_NAME="$CONTAINER_NAME" \
        ISAAC_VR_LAUNCH_CONTROL_STACK=false \
        PRIVACY_CONSENT="${PRIVACY_CONSENT:-Y}" \
        "$SCRIPT_DIR/start_rm75_vr_reset_stack.sh"
) >"$MAPPER_LOG" 2>&1 &
mapper_pid=$!

mapper_ready=0
for ((elapsed = 0; elapsed < MAPPER_TIMEOUT_S; elapsed++)); do
    if ! kill -0 "$mapper_pid" 2>/dev/null; then
        mapper_status=1
        wait "$mapper_pid" || mapper_status=$?
        echo "Quest mapper 启动失败 status=$mapper_status；证据保留在 $MAPPER_LOG" >&2
        exit "$mapper_status"
    fi
    if command -v ss >/dev/null 2>&1; then
        http_ready=0
        websocket_ready=0
        if ss -ltnH | awk '$4 ~ /:8080$/ || $4 ~ /\]:8080$/ {found=1} END {exit !found}'; then
            http_ready=1
        fi
        if ss -ltnH | awk '$4 ~ /:8443$/ || $4 ~ /\]:8443$/ {found=1} END {exit !found}'; then
            websocket_ready=1
        fi
        if [[ "$http_ready" == 1 && "$websocket_ready" == 1 ]]; then
            mapper_ready=1
            break
        fi
    else
        mapper_ready=1
        break
    fi
    sleep 1
done
if [[ "$mapper_ready" != 1 ]]; then
    echo "等待 Quest HTTP/WebSocket mapper 超时；证据保留在 $MAPPER_LOG" >&2
    exit 5
fi

echo "RM75_VR_COLLECTION_READY tag=$TAG reset=1 A=commit B=abort"
echo "保持此终端运行；结束采集请退出 Isaac runtime/GUI。退出时只停止本脚本启动的 runtime 和 mapper。"
echo "可另开终端查看：tail -f $RUNTIME_LOG"

runtime_status=0
wait "$runtime_pid" || runtime_status=$?
if [[ "$runtime_status" != 0 ]]; then
    echo "VR collection runtime 退出 status=$runtime_status；HDF5/manifest/log（如已生成）均保留" >&2
else
    echo "RM75_VR_COLLECTION_DONE tag=$TAG HDF5=$DATASET_HOST manifest=$RESET_MANIFEST_HOST"
fi
exit "$runtime_status"
