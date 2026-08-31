# 模式：本机部署与启动

用于 RTX 4060 Ti 上的 Docker、Isaac Sim、X11/WebRTC、GPU、端口和新机器交接。

## 固定环境

- 仓库：`/storage1t/isaac_sim`；镜像：`fasim-isaac:5.1.0-rm75-lab232`。
- 容器用户为 `ubuntu`；项目只读挂载，`outputs/` 与 Kit cache/data/logs 单独可写。
- Quest 采集入口：`scripts/run_rm75_vr_collection.sh`，同时启动采集运行时和 VR mapper。
- `run_isaac_gui.sh` 仅用于 GUI 诊断；`start_rm75_vr_reset_stack.sh` 仅用于普通控制诊断。
- 本机模式复用 `DISPLAY`、Xauthority 和 X socket，不使用 `xhost +`。
- 可选 `ISAACSIM_GUI_MODE=webrtc` 提供远程 Streaming Client 能力。
- 镜像与新机器交接按 `docs/core/07_image_delivery.md` 执行。

## 默认启动

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_rm75_vr_collection.sh --tag quest_<timestamp>
```

Quest 通过本机局域网 IP 访问 HTTP `8080` 和 WebSocket `8443`；这两个服务与 Isaac WebRTC
相互独立。

## 验证边界

- 启动前确认镜像、GPU、EULA、可写输出目录、显示环境和端口。
- 8 GB GPU 按 headless、场景、单相机、双相机、Recorder 顺序逐级验证。
- WebRTC 单独验证，不并入本机采集显存结论。
- 先识别同名容器和端口占用者，未经授权不删除容器、缓存或镜像。
- 不重建 Isaac Sim 基础镜像；派生镜像变化按 `docker/README.md` 验证。
