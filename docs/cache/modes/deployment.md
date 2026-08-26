# 模式：本机部署与启动

用于 RTX 4060 Ti 上的 Docker、Isaac Sim 镜像、GPU、端口、cache 和容器运行。

## 默认环境

- 仓库：`/storage1t/isaac_sim`。
- 镜像：`fasim-isaac:5.1.0-rm75-lab232`；基础镜像不因场景变化重建。
- 容器用户：`ubuntu`，`HOME=/home/ubuntu`。
- 项目只读挂载到 `/workspace/FaSim-Isaac`；GUI 组合输出目录单独可写。
- cache/data/logs 显式挂载到 `/isaac-sim/kit/{cache,data,logs}`。
- GUI/WebRTC 入口：`scripts/run_isaac_gui.sh`。
- 同容器 ROS/VR 入口：`scripts/start_isaac_vr_stack.sh`。

## 本机启动

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
export ISAACSIM_HOST=<本机局域网IP>
./scripts/run_isaac_gui.sh
```

另开终端运行 `./scripts/start_isaac_vr_stack.sh`。Quest 使用同一 `<本机局域网IP>` 访问
HTTP `8080` 和 WebSocket `8443`；Isaac Streaming Client 使用同一 IP。

## 验证与边界

- 启动前确认镜像、GPU、EULA、输出目录和端口；`nvidia-smi` 记录显存基线。
- 修改场景后先做 headless 加载和短步进，再启动 GUI/Quest 联调。
- 端口冲突或同名容器先只读检查，不直接删除。
- 8 GB 显存下逐级开启：state-only → GUI/WebRTC → 单相机 → 双相机 → Recorder。
- 不把宿主仓库整体设为容器可写；生成文件只写显式 output/cache 挂载。
- 未经明确要求不删除容器、cache 或镜像。
