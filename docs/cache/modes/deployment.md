# 模式：本机部署与启动

用于 RTX 4060 Ti 上的 Docker、Isaac Sim、X11/WebRTC、GPU、端口和容器运行。

## 默认环境

- 仓库 `/storage1t/isaac_sim`；镜像 `fasim-isaac:5.1.0-rm75-lab232`。
- 容器用户 `ubuntu`，项目只读挂载；output 与 Kit cache/data/logs 单独可写。
- 采集入口 `scripts/run_rm75_vr_collection.sh`，自动完成 reset runtime 与 VR mapper 启动，默认 local `1280×720`。
- 正式 state-only HDF5 默认写 `outputs/datasets/rm75_curling_state_<timestamp>.hdf5`；
  `RM75_AUTO_RECORD_STEPS=9` 是 A/B/重开门禁。
- 空 Stage 装配/诊断入口 `scripts/run_isaac_gui.sh`；保留显式 WebRTC 模式。
- local 复用本机 `DISPLAY`、Xauthority 和 X socket，不使用 WebRTC 或 `xhost +`。
- 可选 `ISAACSIM_GUI_MODE=webrtc` 保留远程 Streaming Client 能力。
- VR mapper 由 `scripts/run_rm75_vr_collection.sh` 一键启动；`scripts/start_rm75_vr_reset_stack.sh` 只用于普通控制诊断。
- 新机器交接按 `docs/plans/2026-08-31-rm75-new-machine-handoff.md`；场景与 D2A 已纳入 Git，
  只需交付可校验镜像和精确 GitHub 提交。

## 默认本机启动

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_rm75_vr_collection.sh --tag quest_<timestamp>
```

入口会自动启动 mapper。Quest 用本机局域网 IP 访问 HTTP `8080` 和 WebSocket `8443`；这不是
Isaac WebRTC。A 导出、B 放弃和输出路径见 `docs/core/02_vr_collection.md`。

## 可选 WebRTC

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP> \
  ./scripts/run_isaac_gui.sh
```

默认信令端口 `49100`。local 与 webrtc 共用容器名，只能选择一个，不能同时运行。

## 验证与边界

- 启动前确认镜像、GPU、EULA、输出目录、display 或端口；记录 `nvidia-smi` 基线。
- 8 GB 逐级开启：headless → local 空 Stage → v003 → 单相机 → 双相机 → Recorder。
- UI/流初始尺寸由 `ISAACSIM_GUI_WIDTH/HEIGHT` 控制，不改变相机 RenderProduct。
- WebRTC 是独立可选门禁，不混入当前本机采集显存结论。
- 场景改动先做 headless 短步进；同名容器先只读检查，不直接删除。
- 不把仓库整体设为可写，未经明确要求不删除容器、cache 或镜像。
