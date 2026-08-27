#!/usr/bin/env bash
set -euo pipefail

# 采集/reset-only 模式只启动 Quest 网页和 mapper。Isaac Lab 环境是机器人唯一写入者，
# 因此绝不能同时启动 Mink、目标整形或 trajectory backend。
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export ISAAC_VR_LAUNCH_CONTROL_STACK=false
exec "$SCRIPT_DIR/start_isaac_vr_stack.sh"
