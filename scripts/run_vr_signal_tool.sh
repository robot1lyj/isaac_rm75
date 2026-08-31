#!/usr/bin/env bash
set -euo pipefail

# 在现有 Isaac 容器内调用 VR 原始信号记录、分析或重放工具。

CONTAINER_NAME="${FASIM_CONTAINER_NAME:-rm75-isaac-sim}"

if [ "$#" -lt 1 ]; then
    echo "用法: $0 record|analyze|replay [参数]" >&2
    exit 2
fi
if ! docker inspect --format '{{.State.Running}}' "$CONTAINER_NAME" 2>/dev/null | grep -qx true; then
    echo "Isaac 容器未运行: $CONTAINER_NAME" >&2
    exit 3
fi

exec docker exec --interactive "$CONTAINER_NAME" bash -lc '
    source /opt/ros/jazzy/setup.bash
    project_overlay=/workspace/FaSim-Isaac/outputs/ros2_overlay
    if [ -f "$project_overlay/setup.bash" ]; then
        source "$project_overlay/setup.bash"
    else
        source /opt/rm75/ros2_ws/install/setup.bash
    fi
    export ROS_LOCALHOST_ONLY=1
    cd /workspace/FaSim-Isaac
    exec python3 scripts/vr_signal_tool.py "$@"
' bash "$@"
