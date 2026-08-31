#!/usr/bin/env bash
set -euo pipefail

# 在现有 Isaac 容器内启动 Quest 页面、VR 映射节点和可选控制诊断链。

CONTAINER_NAME="${FASIM_CONTAINER_NAME:-rm75-isaac-sim}"
LAUNCH_CONTROL_STACK="${ISAAC_VR_LAUNCH_CONTROL_STACK:-true}"

case "$LAUNCH_CONTROL_STACK" in
    true|false) ;;
    *)
        echo "ISAAC_VR_LAUNCH_CONTROL_STACK 只能是 true 或 false" >&2
        exit 2
        ;;
esac

if ! docker inspect --format '{{.State.Running}}' "$CONTAINER_NAME" 2>/dev/null | grep -qx true; then
    echo "Isaac 容器未运行: $CONTAINER_NAME" >&2
    echo "先用 local 或 webrtc 模式启动: ACCEPT_EULA=Y ./scripts/run_isaac_gui.sh" >&2
    exit 3
fi

tty_args=()
if [ -t 0 ] && [ -t 1 ]; then
    tty_args+=(--interactive --tty)
fi

exec docker exec "${tty_args[@]}" \
    --env "ISAAC_VR_LAUNCH_CONTROL_STACK=$LAUNCH_CONTROL_STACK" \
    "$CONTAINER_NAME" bash -lc '
    source /opt/ros/jazzy/setup.bash
    project_overlay=/workspace/FaSim-Isaac/outputs/ros2_overlay
    if [ -f "$project_overlay/setup.bash" ]; then
        source "$project_overlay/setup.bash"
    else
        source /opt/rm75/ros2_ws/install/setup.bash
    fi
    export ROS_DISTRO=jazzy
    export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
    export ROS_LOCALHOST_ONLY=1
    exec ros2 launch isaac_vr isaac_vr.launch.py \
        launch_control_stack:="$ISAAC_VR_LAUNCH_CONTROL_STACK"
'
