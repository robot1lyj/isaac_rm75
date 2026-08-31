# RM75 冰壶手柄仿真数据系统

本项目在 Isaac Sim 中运行固定 Scout Mini、RM75、OmniPicker 和 D405 场景，用于采集冰壶
手柄抓取示教，并通过 Isaac Lab Mimic 扩增数据。当前任务是机械臂接近手柄、闭合夹爪并
稳定保持；不控制 Scout 底盘，不推动或搬运冰壶，不包含真实机器人控制后端。

## 项目内部标记

| 内部标记 | 本项目中的含义 |
| --- | --- |
| `source_kind` | 本项目清单中的数据来源字段，取值 `vr_teleop` 或 `scripted` |
| `vr_teleop` | `source_kind` 的内部取值，表示数据来自 Quest 遥操作采集 |
| `scripted` | `source_kind` 的内部取值，表示数据来自自动轨迹脚本 |
| D2A | 本项目内部的历史阶段编号，含义为“reset 区域扫描与冻结”；不是外部标准术语，也不是用户要执行的步骤 |

两种来源可以使用相同的 Mimic 工具，但来源标记不可互换。

## 1. 准备环境

已验证配置如下：

| 项目 | 配置 |
| --- | --- |
| GPU | RTX 4060 Ti 8 GB |
| 软件 | Isaac Sim 5.1.0、Isaac Lab 2.3.2 |
| Docker 镜像 | `fasim-isaac:5.1.0-rm75-lab232` |
| 默认项目路径 | `/storage1t/isaac_sim` |

新机器应先按 [`07 镜像与新机器交接`](docs/core/07_image_delivery.md) 加载镜像并克隆项目，
然后按 [`01 环境与场景基线`](docs/core/01_environment_setup.md) 执行启动前检查。

## 2. 选择数据路径

### 路径 A：Quest 遥操作采集

该路径用于采集项目的主要示教数据。入口会同时启动 Isaac Lab 采集运行时和 VR 映射节点：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_vr_collection.sh --tag quest_001
```

进入 Quest 页面后，右手 A 键保存当前 episode，B 键放弃当前 episode 并执行 reset。采集
结束后，将生成的 HDF5 和 manifest 交给 Mimic：

```bash
./scripts/run_rm75_vr_to_mimic.sh \
  --source outputs/datasets/rm75_vr_<tag>.hdf5 \
  --manifest outputs/datasets/rm75_vr_<tag>.json \
  --count 100 --resume
```

操作方法、网络地址和输出说明见
[`02 Quest 遥操作采集`](docs/core/02_vr_collection.md)。

### 路径 B：自动轨迹采集

该路径自动读取冰壶手柄的实时位姿并生成抓取轨迹，用于验证采集、Mimic、回放和视频流程：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_scripted_to_mimic.sh \
  --tag scripted_001 --count 100 --resume
```

自动轨迹数据固定标记为 `source_kind=scripted`，不能作为 Quest 遥操作数据。详细说明见
[`03 自动轨迹采集`](docs/core/03_scripted_collection.md)。

## 3. 输出位置

数据集、manifest、回放报告、视频和截图统一写入 `outputs/`，运行缓存写入 `.cache/`。
这两个目录以及 HDF5、MP4、权重和镜像归档均不进入 Git。

## 4. 目录职责

| 目录 | 内容 |
| --- | --- |
| `assets/rm75_curling/` | 正式场景、运行资产和生产 reset 配置 |
| `scenes/` | 正式场景的运行覆盖层 |
| `source/rm75_curling_mimic/` | Isaac Lab 任务、Recorder 和 Mimic 适配 |
| `control/` | 控制核心及 ROS 2 适配节点 |
| `ros2_ws/` | Quest 输入、控制消息和 ROS 2 包源码 |
| `scripts/` | 运行入口、数据处理、回放和验证工具 |
| `models/rm75_scout_planning/` | 运动学和碰撞规划模型 |
| `docker/` | 派生镜像定义与依赖约束 |
| `tests/` | 宿主机单元测试 |
| `docs/` | 运行教程、架构、技术决策和验证记录 |

脚本职责见 [`scripts/README.md`](scripts/README.md)。稳定版本、路径和参数见
[`PROJECT_SETUP.md`](PROJECT_SETUP.md)。完整阅读顺序见
[`docs/core/README.md`](docs/core/README.md)。

## 官方资料

- [Isaac Sim 5.1 Documentation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/index.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
