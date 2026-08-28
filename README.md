# Isaac Sim RM75 冰壶 VR 数据采集

本项目在本机 RTX 4060 Ti 上运行固定 Scout Mini + RM75 + OmniPicker + D405 的纯虚拟
Isaac Sim 场景。当前目标是先跑通 VR 示教采集：操作者用 Quest 控制机械臂夹住冰壶把手，
用 A 确认成功、B 放弃，然后由 Isaac Lab RecorderManager 保存可回放的数据。Mimic 数据
生成是下一阶段；若届时 8 GB 显存不足，再根据实测调整运行方式。

## 当前软件与任务基线

- GPU：RTX 4060 Ti 8 GB；唯一运行仓库：`/storage1t/isaac_sim`。
- 容器：`fasim-isaac:5.1.0-rm75-lab232`。
- Isaac Sim 5.1.0、Isaac Lab 2.3.2、Mimic 1.0.16、Robomimic 0.4.0。
- 场景：固定 Scout、RM75、OmniPicker、D405、原尺寸冰壶、地面和灯光。
- 第一阶段：只夹住并稳定保持冰壶把手，不推动、不抬起、不控制底盘。
- 相机：场景 RGB `720×640`，腕部 RGB `225×225`。
- 采集控制：Quest → `isaac_vr` mapper → Isaac Lab 7D action → PhysX；环境进程是唯一写入者。
- 数据：60 Hz 的 7D relative action，与 60 Hz physics 同步；第一批 state-only。

单环境 state-only headless manager 的采样峰值约 4,617 MiB。当前测试默认使用本机 X11
GUI `1280×720`，不启动 WebRTC；state-only Recorder 已通过，双相机仍需逐级测量。

## 文档阅读顺序

0. [项目总计划](docs/core/00_project_plan.md)
1. [第一阶段任务](docs/core/01_task_scope.md)
2. [场景与规划模型契约](docs/core/02_scene_contract.md)
3. [本机 VR 实测步骤](docs/core/03_vr_teleop_readiness.md)
4. [采集状态机与数据格式](docs/core/04_collection_state_and_dataset.md)
5. [官方 Mimic 接入路线](docs/core/05_mimic_official_pipeline.md)
6. [实施与验收顺序](docs/core/06_acceptance_sequence.md)

完整目录见 [docs/README.md](docs/README.md)。稳定路径、参数和命令见
[PROJECT_SETUP.md](PROJECT_SETUP.md)。从空 Stage 重新组装模型时读
[GUI 装配教程](docs/tutorials/rm75_omnipicker_gui_assembly.md)。

## 本机快速启动

先确认镜像和 GPU：

```bash
cd /storage1t/isaac_sim
git pull --ff-only origin main
docker image inspect fasim-isaac:5.1.0-rm75-lab232 >/dev/null
nvidia-smi
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
```

当前采集入口会自己加载受 Git 管理的 runtime layer（引用 v003）、启动 timeline
并进入固定 `work_ready`，禁止再
手工打开 USD 或点 Play：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_rm75_vr_reset_runtime.sh
```

另开终端，只启动 Quest 网页和 mapper；该模式不会启动 Mink、target adapter 或 trajectory
backend：

```bash
cd /storage1t/isaac_sim
./scripts/start_rm75_vr_reset_stack.sh
```

Quest Browser 打开 `http://<HOST_LAN_IP>:8080`，页面 WebSocket 填
`ws-direct://<HOST_LAN_IP>:8443`，严格执行
[VR live 验收清单](docs/core/03_vr_teleop_readiness.md)。项目沿用参考实现的 HTTP，不生成
TLS 证书。每次 reset 后必须先松开一次右 Grip，再重新按下；右 B 执行真实环境 reset。
松 Grip、断流和等待任意时长都只会持位，不会自动跳回，当前没有 episode 时限。

`run_rm75_vr_reset_runtime.sh` 默认 local `1280×720`。通用空 Stage 入口
`run_isaac_gui.sh` 仍保留 WebRTC 模式，供远程装配/诊断使用，但不作为数据采集入口：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP> \
  ./scripts/run_isaac_gui.sh
```

两种模式都可通过 `ISAACSIM_GUI_WIDTH`、`ISAACSIM_GUI_HEIGHT` 调整初始分辨率。它们只管
操作界面/流画面，不改变两路数据相机的 RenderProduct 分辨率。

## 目录

```text
control/                         Mink 与控制节点
models/rm75_scout_planning/      简化 URDF 和碰撞规划模型
ros2_ws/src/isaac_vr/            Quest/VR ROS 2 包
ros2_ws/src/rm75_*/              仿真控制接口与后端
source/rm75_curling_mimic/        Isaac Lab 环境和采集契约
scripts/                         场景构建、校验和启动入口
docs/core/                       编号主计划
docs/architecture/               架构理由与边界
docs/reference/                  稳定接口和官方资料索引
outputs/                         可再生成场景、截图和数据，不进 Git
```

## 当前完成与下一步

已完成 v003、双相机样图、VR 遥操作、状态机/HDF5 schema、单环境 manager，以及
采集 runtime 的自动加载、自动 Play、15 cm 下行、无时限断流持位、重复序号 B 重置
和 Grip 重武装门禁；RecorderManager 的逐控制步记录、ROS A 落盘重开、ROS B 丢弃和移动
回放也已通过自动门禁。下一步是本机 Quest 验收 A/B，并录 1 条真实示教做确定性回放，再累计 10 条
成功示教；未完成回放前不启动 Mimic 生成。

官方版本资料：

- [Isaac Sim 5.1 文档](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/index.html)
- [Isaac Sim 5.1 ROS 2](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/index.html)
- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)

维护者从 [AGENTS.md](AGENTS.md)、[kernel.md](docs/cache/kernel.md) 和
[context_index.md](docs/cache/context_index.md) 恢复上下文。
