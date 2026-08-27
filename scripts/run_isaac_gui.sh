#!/usr/bin/env bash
set -euo pipefail

# 启动一个不加载项目场景的 Isaac Sim 5.1.0 GUI；默认本机 X11，可选 WebRTC。
# 项目资产只读挂载；组合 USD 只能保存到 outputs/gui_assembly/。

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${FASIM_IMAGE:-fasim-isaac:5.1.0-rm75-lab232}"
CONTAINER_NAME="${FASIM_CONTAINER_NAME:-rm75-isaac-sim}"
CACHE_ROOT="$REPO_ROOT/.cache/isaac-sim"
OUTPUT_ROOT="$REPO_ROOT/outputs/gui_assembly"
GUI_MODE="${ISAACSIM_GUI_MODE:-local}"
GUI_WIDTH="${ISAACSIM_GUI_WIDTH:-1280}"
GUI_HEIGHT="${ISAACSIM_GUI_HEIGHT:-720}"

usage() {
    cat <<'EOF'
用法：
  ACCEPT_EULA=Y ./scripts/run_isaac_gui.sh
  ACCEPT_EULA=Y ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP> \
    ./scripts/run_isaac_gui.sh

说明：
  默认 local：在本机显示器启动空白 Stage，不启用 WebRTC。
  可选 webrtc：启动 Isaac Streaming Server，供远程 Streaming Client 使用。
  GUI 中的组合文件请保存到 /workspace/FaSim-Isaac/outputs/gui_assembly/。

可选环境变量：
  FASIM_IMAGE     使用的本地镜像，默认 fasim-isaac:5.1.0-rm75-lab232
  FASIM_CONTAINER_NAME  容器名，默认 rm75-isaac-sim，供同容器 ROS 2 shell 使用
  ISAACSIM_GUI_MODE  local（默认）或 webrtc
  ISAACSIM_GUI_WIDTH/HEIGHT  GUI/流画面初始分辨率，默认 1280×720
  DISPLAY/XAUTHORITY  local 模式的 X11 display 和 cookie
  ISAACSIM_HOST   webrtc 模式下客户端可访问的 IP
  ISAACSIM_LIVESTREAM_PORT  webrtc 信令端口，默认 49100
  PRIVACY_CONSENT 是否同意遥测，默认 Y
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

if ! [[ "$GUI_WIDTH" =~ ^[1-9][0-9]*$ && "$GUI_HEIGHT" =~ ^[1-9][0-9]*$ ]]; then
    echo "ISAACSIM_GUI_WIDTH/HEIGHT 必须是正整数: ${GUI_WIDTH}x${GUI_HEIGHT}" >&2
    exit 4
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
    --volume "$OUTPUT_ROOT:/workspace/FaSim-Isaac/outputs/gui_assembly:rw"
    --volume "$CACHE_ROOT/kit-cache:/isaac-sim/kit/cache:rw"
    --volume "$CACHE_ROOT/kit-data:/isaac-sim/kit/data:rw"
    --volume "$CACHE_ROOT/kit-logs:/home/ubuntu/.nvidia-omniverse/logs:rw"
)

app_args=(
    "--/app/window/width=$GUI_WIDTH"
    "--/app/window/height=$GUI_HEIGHT"
)
case "$GUI_MODE" in
    local)
        display="${DISPLAY:-}"
        if [ -z "$display" ]; then
            echo "未检测到 DISPLAY；请从本机图形桌面的终端运行 local 模式。" >&2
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
            echo "未找到 X11 socket: $x_socket (DISPLAY=$display)" >&2
            exit 4
        fi
        docker_args+=(
            --entrypoint /isaac-sim/runapp.sh
            --env "DISPLAY=$display"
            --env XAUTHORITY=/tmp/.Xauthority
            --env QT_X11_NO_MITSHM=1
            --volume /tmp/.X11-unix:/tmp/.X11-unix:ro
            --volume "$xauthority:/tmp/.Xauthority:ro"
        )
        ;;
    webrtc)
        host="${ISAACSIM_HOST:-}"
        if [ -z "$host" ]; then
            echo "webrtc 模式必须设置 ISAACSIM_HOST=<客户端可访问IP>" >&2
            exit 4
        fi
        livestream_port="${ISAACSIM_LIVESTREAM_PORT:-49100}"
        if ! [[ "$livestream_port" =~ ^[0-9]+$ ]]; then
            echo "ISAACSIM_LIVESTREAM_PORT 必须是数字: $livestream_port" >&2
            exit 4
        fi
        docker_args+=(
            --entrypoint /isaac-sim/runheadless.sh
            --env "ISAACSIM_HOST=$host"
        )
        app_args+=(
            "--/app/livestream/publicEndpointAddress=$host"
            "--/app/livestream/port=$livestream_port"
        )
        ;;
    *)
        echo "ISAACSIM_GUI_MODE 只能是 local 或 webrtc: $GUI_MODE" >&2
        exit 4
        ;;
esac

if [ -t 0 ] && [ -t 1 ]; then
    docker_args+=(--interactive --tty)
fi

exec docker "${docker_args[@]}" "$IMAGE" "${app_args[@]}"
