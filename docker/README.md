# 本机 Isaac 派生镜像

当前运行标签是 `fasim-isaac:5.1.0-rm75-lab232`。它在 Isaac Sim 5.1.0 基础上加入本项目
ROS 2 workspace、Mink、Isaac Lab 2.3.2、Mimic 和 Robomimic；场景和普通代码变化不要求
重建基础镜像。

## 固定边界

- 运行主机：本机 RTX 4060 Ti 8 GB。
- 容器用户：`ubuntu`，`HOME=/home/ubuntu`。
- 仓库只读挂载到 `/workspace/FaSim-Isaac`。
- `outputs/gui_assembly`、Kit cache/data/logs 分别显式可写。
- ROS 2 Jazzy 与 Isaac 位于同一容器，`ROS_LOCALHOST_ONLY=1`。
- 未经用户明确要求不重建或删除基础镜像。

## 镜像门禁

```bash
docker image inspect fasim-isaac:5.1.0-rm75-lab232
python3 scripts/validate_rm75_image.py
```

当前镜像内单环境 v003 manager 已通过 100 次 reset 和 2 次 step；state-only headless
采样峰值约 4,617 MiB。这不覆盖 local GUI + 场景、双 RGB 或 Recorder。

最终镜像必须显式安装从 ROS builder 复制 `/opt/ros/jazzy` 时不会自动带入的 Ubuntu
共享库和 Python runtime；构建门禁会执行 `rclpy` import 与 `ros2 launch --help`。只看到
ROS 可执行文件存在，不代表运行依赖完整。

## 启动

默认本机 X11 GUI 使用仓库入口，不直接复制长 `docker run`：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_isaac_gui.sh
```

远程显示仍可用：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP> \
  ./scripts/run_isaac_gui.sh
```

`ISAACSIM_GUI_WIDTH/HEIGHT` 控制 UI/流的初始尺寸，默认 `1280×720`。

另一个终端通过 `./scripts/start_isaac_vr_stack.sh` 在同一容器启动 ROS/VR 栈。

## 何时允许重建

只有 Dockerfile、ROS 2 编译产物、Isaac Lab/Mink/Robomimic 版本或镜像内 `/opt/rm75`
内容变化时才重建派生镜像。重建后至少验证：镜像标签、Python imports、ROS 包安装、
manager reset/step、显存峰值和启动脚本。wheelhouse 是临时构建输入，不进入 Git。
