# 00 产品范围与运行路线

## 1. 产品用途

系统在固定 Scout Mini、RM75、OmniPicker、D405 和冰壶场景中采集手柄抓取示教，再通过
Isaac Lab Mimic 扩增数据，并提供物理回放和视频检查工具。场景任务是夹住手柄并稳定保持。

系统不控制 Scout 移动，不执行冰壶搬运，不连接真实机器人。运行基准为 RTX 4060 Ti 8 GB、
Isaac Sim 5.1.0、Isaac Lab 2.3.2 和镜像
`fasim-isaac:5.1.0-rm75-lab232`。

## 2. 两条数据路径

```text
Quest 遥操作
  → 原始 source 数据（source_kind=vr_teleop）
  → Mimic 标注和扩增
  → 物理回放、视频和批量验证

自动轨迹采集
  → 原始 source 数据（source_kind=scripted）
  → 相同的 Mimic 标注、扩增、回放和验证工具
```

Quest 遥操作是主要数据路径。自动轨迹采集用于检查软件和数据接口，不替代 Quest 数据。
两条路径使用相同的场景初始化规则，来源字段不能混用。

## 3. 使用流程

1. 按 [`01_environment_setup.md`](01_environment_setup.md) 检查镜像、GPU、场景和相机。
2. 使用 [`02_vr_collection.md`](02_vr_collection.md) 采集 Quest 数据，或使用
   [`03_scripted_collection.md`](03_scripted_collection.md) 运行自动轨迹流程。
3. 按 [`04_mimic_pipeline.md`](04_mimic_pipeline.md) 处理已有 source 数据。
4. 按 [`05_validation_delivery.md`](05_validation_delivery.md) 检查数据、回放、视频和交付文件。
5. 发生异常时使用 [`06_troubleshooting.md`](06_troubleshooting.md)。
6. 在新机器部署时使用 [`07_image_delivery.md`](07_image_delivery.md)。

## 4. 流程检查

Quest 数据路径的检查包括：至少 10 条成功 source、至少 5 个 reset 位置、3 条 source 回放、
Mimic 1/10/100 条扩增、批量物理回放和两段视频。字段和数量要求见
[`05_validation_delivery.md`](05_validation_delivery.md)。

运行记录见 [`run_log.md`](../run_log.md)，问题记录见 [`problem_log.md`](../problem_log.md)。

## 官方依据

- [Isaac Sim 5.1 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
