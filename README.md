# RM75 冰壶手柄 Isaac Sim

这是固定 Scout Mini + RM75 + OmniPicker + D405 的纯虚拟仿真项目。第一阶段任务是让
RM75 夹住冰壶手柄并稳定保持；不驱动 Scout，不推动或抬起冰壶，也不提供真机后端。

## 环境基线

- 本机：RTX 4060 Ti 8 GB，仓库 `/storage1t/isaac_sim`；
- 镜像：`fasim-isaac:5.1.0-rm75-lab232`；Isaac Sim 5.1.0、Isaac Lab 2.3.2；
- 运行：容器内 `ubuntu`，项目只读挂载，`outputs/` 和 `.cache/` 单独可写；
- 相机：global scene `720×640`，wrist/D405 `225×225`；验收必须查看真实像素。

## Quick Start A：正式 VR 主线（采集 → Mimic）

真人 Quest 采集由一个入口启动 runtime 和 mapper：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_vr_collection.sh --tag quest_001
```

A 保存 episode，B 放弃并 reset。只有真人 Recorder export 才能产生
`source_kind=vr_teleop`；自动门禁不会冒充真人数据。采集完成后，将同一对 source 文件交给
共同 Mimic 下游：

```bash
./scripts/run_rm75_vr_to_mimic.sh \
  --source outputs/datasets/rm75_vr_<tag>.hdf5 \
  --manifest outputs/datasets/rm75_vr_<tag>.json \
  --count 100 --resume
```

## Quick Start B：scripted 辅助路径

无人 smoke/回归使用冻结 D2A production region：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_scripted_to_mimic.sh --tag scripted_001 --count 100 --resume
```

该路径所有数据都标记 `source_kind=scripted`，用于工程验证和演示，不代表 VR 示教。

## 当前完成度

工程交付已收尾：正式 USD 与最小依赖随 Git 发布，scripted 100 条、VR Recorder/reset、
provenance、三个一键入口和新机教程均通过验证。真人 Quest source 和真实 VR→Mimic 仍等待
现场，当前交付等级为 L1，不能宣称 L2。

## 输出与文档

正式场景和 reset 清单位于 `assets/rm75_curling/`。`outputs/`、`.cache/`、HDF5、MP4、截图、
日志和权重都是本机可再生产物，不进入 Git。
从 [`docs/core/00_project_plan.md`](docs/core/00_project_plan.md) 开始阅读编号文档；稳定
路径、参数和详细命令见 [`PROJECT_SETUP.md`](PROJECT_SETUP.md)。运行证据见
[`docs/run_log.md`](docs/run_log.md)，故障记录见 [`docs/problem_log.md`](docs/problem_log.md)。

## 编号文档

0. [`00 项目计划与当前状态`](docs/core/00_project_plan.md)
1. [`01 环境与场景基线`](docs/core/01_environment_setup.md)
2. [`02 VR 采集`](docs/core/02_vr_collection.md)
3. [`03 Scripted source 辅助路径`](docs/core/03_scripted_collection.md)
4. [`04 Mimic pipeline`](docs/core/04_mimic_pipeline.md)
5. [`05 验收与交付`](docs/core/05_validation_delivery.md)
6. [`06 故障排查与恢复`](docs/core/06_troubleshooting.md)

## 官方版本资料

- [Isaac Sim 5.1 文档](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/index.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
