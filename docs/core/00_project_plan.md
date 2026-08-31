# 00 项目计划与当前状态

## 产品边界

唯一产品是固定 Scout Mini + RM75 + OmniPicker + D405 的冰壶把手 Isaac Sim 仿真。第一阶段
只做靠近、闭合夹爪、接触并稳定保持把手；不驱动 Scout，不推动、抬起或搬运冰壶，不做真机
后端。唯一运行基准是本机 RTX 4060 Ti、仓库 `/storage1t/isaac_sim` 和
`fasim-isaac:5.1.0-rm75-lab232`。

## 两条共享主线

```text
正式 VR：Quest → isaac_vr mapper → Isaac Lab reset/step → RecorderManager
         → source_kind=vr_teleop → annotation → Mimic 1/10/N → replay/video

辅助 scripted：D2A production anchors → scripted source → 同一 annotation/
               DataGenerator/merge/replay/validator → source_kind=scripted
```

两条路径共享环境 reset event、Recorder、annotation、官方 Mimic DataGenerator、物理回放和
validator。scripted 只用于 smoke、回归和演示，不能冒充真人 VR 或 L2 数据。

## 阶段状态

| 阶段 | 状态 | 证据或缺口 |
| --- | --- | --- |
| D1 reset | 完成 | 共享 reset event；9 点 reset-only `9/9` |
| D2A production region | 完成 | `[-15,+15]×[-15,0] mm`；区域 `14/15`，source anchors `9/9` |
| D2B scripted 1→10 | 完成 | annotation、Mimic、generated physical replay `10/10` |
| D2C scripted 100 | 完成 | `100/100`、191 attempts、100 个 target XY、抽样 `9/10`；视频 `77/69` 通过 |
| P0 | 完成 | demo_83 MP4/三次失败证据保留；demo_69 fallback 后 verify-batch 通过 |
| P1/P2 | 完成 | Recorder 5-term/EEF target、production reset、source provenance 接口通过 |
| P3 | 完成 | 三个一键入口、参数拒绝、全仓库 `113/113` host tests |
| P4 | 完成 | README 与 `docs/core/00～06` 单一路线已收敛 |
| D3B 真人 VR | 等待真人 | 至少 10 条 `vr_teleop`、至少 5 个 reset、抽 3 条回放 |
| D4 VR→Mimic | 等待 D3B | 用真实 VR source 完成 1→10→100、回放和视频 |

## 当前可用入口

- [`01 环境基线`](01_environment_setup.md)：版本、场景、相机和启动前检查；
- [`02 VR 采集`](02_vr_collection.md)：正式真人 Quest 采集；
- [`03 Scripted source`](03_scripted_collection.md)：自动抓取辅助路径；
- [`04 Mimic pipeline`](04_mimic_pipeline.md)：两种 source 的共同下游；
- [`05 验收与交付`](05_validation_delivery.md)：L0/L1/L2 和输出清单；
- [`06 故障排查`](06_troubleshooting.md)：保存现场、恢复和停止条件。

稳定参数和完整命令归档在 [`PROJECT_SETUP.md`](../../PROJECT_SETUP.md)；有效运行证据在
[`docs/run_log.md`](../run_log.md)，问题根因在 [`docs/problem_log.md`](../problem_log.md)。
活动执行顺序以 [`2026-08-30 计划`](../plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md)
为准。

## 交付与停止边界

只有真实 Quest `vr_teleop` source 完成 D3B，并通过 D4 的 annotation、Mimic 1/10/100、
至少 20 个不同 target XY、抽样至少 8/10 和两个 global 视频，才能宣称 VR→Mimic 全流程完成。
在此之前，自动 Recorder 门禁、scripted source 和 D2C 只能称代码/工程验证。

`outputs/`、`.cache/`、数据集、视频、截图和权重都是本机可再生产物，禁止加入 Git。

## 官方版本依据

- [Isaac Sim 5.1 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
