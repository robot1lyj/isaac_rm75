#!/usr/bin/env bash
set -euo pipefail

CONTAINER_NAME="${FASIM_CONTAINER_NAME:-rm75-isaac-sim}"

if ! docker inspect --format '{{.State.Running}}' "$CONTAINER_NAME" 2>/dev/null | grep -qx true; then
    echo "Isaac 容器未运行: $CONTAINER_NAME" >&2
    echo "先执行 ACCEPT_EULA=Y ISAACSIM_HOST=<本机局域网IP> ./scripts/run_isaac_gui.sh" >&2
    exit 3
fi

tty_args=()
if [ -t 0 ] && [ -t 1 ]; then
    tty_args+=(--interactive --tty)
fi

exec docker exec "${tty_args[@]}" "$CONTAINER_NAME" bash -lc '
    source /opt/ros/jazzy/setup.bash
    source /opt/rm75/ros2_ws/install/setup.bash
    export ROS_DISTRO=jazzy
    export RMW_IMPLEMENTATION=rmw_fastrtps_cpp
    export ROS_LOCALHOST_ONLY=1
    exec ros2 launch isaac_vr isaac_vr.launch.py
'
