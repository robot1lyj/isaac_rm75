# 本机 Isaac 派生镜像

默认镜像标签为 `fasim-isaac:5.1.0-rm75-lab232`。镜像在 Isaac Sim 5.1.0 基础上加入系统
ROS 2 workspace、Mink、Isaac Lab 2.3.2、Mimic 和 Robomimic；场景和普通代码变化不要求
重建基础镜像。

## 固定边界

- 运行主机：本机 RTX 4060 Ti 8 GB。
- 容器用户：`ubuntu`，`HOME=/home/ubuntu`。
- 仓库只读挂载到 `/workspace/FaSim-Isaac`。
- `outputs/gui_assembly`、Kit cache/data/logs 分别显式可写。
- ROS 2 Jazzy 与 Isaac 位于同一容器，`ROS_LOCALHOST_ONLY=1`。
- 一般不需要重建或删除基础镜像。

## 镜像检查

```bash
docker image inspect fasim-isaac:5.1.0-rm75-lab232
python3 scripts/validate_rm75_image.py
```

镜像检查命令只用于确认运行依赖，不替代带图像的完整数据采集。

如果修改 Dockerfile、ROS 2 编译产物或镜像内依赖，需要重新构建并执行上面的检查。除检查
ROS 2 可执行文件外，还应确认 Python 可以导入 `rclpy`，并且 `ros2 launch --help` 可以执行。

## 启动

默认本机使用 X11 启动 GUI，请使用仓库入口：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_isaac_gui.sh
```

需要远程显示时，可以使用 WebRTC：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP> \
  ./scripts/run_isaac_gui.sh
```

`ISAACSIM_GUI_WIDTH/HEIGHT` 控制用户界面和视频流的初始尺寸，默认 `1280×720`。

VR 映射栈可在另一个终端通过 `./scripts/start_isaac_vr_stack.sh` 在同一容器启动。

## 重建条件

只有 Dockerfile、ROS 2 编译产物、Isaac Lab/Mink/Robomimic 版本或镜像内 `/opt/rm75`
内容变化时才重建派生镜像。重建后至少验证：镜像标签、Python imports、ROS 包安装、
manager reset/step、显存峰值和启动脚本。wheelhouse 是临时构建输入，不进入 Git。
