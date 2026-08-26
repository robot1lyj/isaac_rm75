# 纯仿真架构：ROS 2 遥操作 → Isaac Sim 冰壶任务 → Isaac Lab Mimic

## 已确定边界

- 产品只运行在 Isaac Sim，不开发或验收真机驱动、硬件接口和 sim/real 切换。
- 当前唯一任务是固定 Scout Mini 上的 RM75 + OmniPicker 操作冰壶手柄。
- Isaac Sim 固定为 5.1.0；本机派生镜像已固定并验证 Isaac Lab 2.3.2，不跟随 6.0 的
  `develop/main` API；4090 部署仍待恢复后完成。
- VR、Mink 和 ROS 2 控制代码继续保留；旧水果任务入口已从当前工作树移除。
- 第一阶段已冻结为闭合夹爪抓住把手并稳定保持，不推动、不抬起冰壶；Mimic 开始按
  官方接口落地。

详细方案比较、理由和待确认项见
[`04_mimic_official_pipeline.md`](../core/04_mimic_official_pipeline.md)，
VR 当前链路见 [`vr_teleop.md`](vr_teleop.md)。

## 当前代码架构核查

| 层 | 当前实现 | 已知状态 |
| --- | --- | --- |
| 场景 | v003 builder/validator/capture | 继承 v002 单 articulation、接触材料和 ROS 2 图；`work_ready` 与双相机真实像素已通过 |
| 规划模型 | `models/rm75_scout_planning/` | 固定底盘、七轴、夹爪/相机和 primitive 碰撞模型已存在 |
| VR 输入 | C++ `isaac_vr`，OpenArm 核心 + A/B 派生协议 | 84-byte A=成功/B=放弃、按下沿和 ROS publisher 本地通过，Quest 全链未验收 |
| IK | `rm75_mink_ik` + `control/rm75_mink_ik*` | 离线模型与派生镜像门禁通过 |
| 目标合并 | `rm75_target_mux` | 防止夹爪消息续命过期臂目标，单元门禁通过 |
| 连续目标 | target adapter + trajectory compatibility backend | v002 joint1/夹爪 live 门禁通过 |
| Mimic 环境 | `source/rm75_curling_mimic/` | 本机 Isaac Lab/Mimic/Robomimic runtime 已过 1 步物理门禁；S3 壳与 S4 前置门禁已实现，正式 manager/接触 termination/Gym 尚未实现 |
| 数据录制 | 人工边界状态机 + 官方 HDF5 契约 | A commit/B abort、写盘失败保留、raw/annotated shape 和临时 HDF5 重开已测；RecorderManager/live 回放待接 |

## 当前可用控制链

```text
Quest/WebXR
  → VRP1/WebSocket
  → /isaac_vr/right_mapper_pose + /rm75/gripper_target
  → Mink
  → /rm75/joint_target
  → target mux
  → target adapter
  → JointTrajectory compatibility backend
  → /joint_command
  → Isaac Articulation Controller / PhysX drive
  ← /joint_states
```

这条链证明了 ROS 2 目标可以驱动仿真，S3/S4 前置门禁又冻结了 Mimic 数据语义和采集
边界，但还不能录制正式源示教，因为缺少：

1. `/rm75/ee_pose` 的镜像 runtime 与完整 VR 实机门禁；
2. 已单测并完成 direct-PhysX 预检、但尚未接入 Isaac Lab manager 的同步采样；
3. 已有把手 pose 契约、但尚未由正式 scene observation term 逐步提供；
4. 已通过固定 seed reset 预检、但尚未加入 manager randomization/settle；
5. 与 PhysX 接触传感绑定的任务质量/subtask 指标（不自动结束人工 episode）；
6. 状态机到 Isaac Lab RecorderManager 的 adapter、双相机同步 HDF5 和回放门禁。

## 为什么暂不把正式 Controller Manager 当成 Mimic 前置条件

项目已经只做仿真。正式 `ros2_control/controller_manager` 仍可改善标准化启动和状态
管理，但它不能自动提供 Mimic 所需的同步 `env.step()`、对象位姿、reset 或成功判定。
当前兼容轨迹后端已经保留标准 `JointTrajectory` 边界并通过 live 门禁，所以先用它完成
VR 全链更划算；是否安装正式 Controller Manager 不应阻塞 Mimic 环境设计。

## 下一阶段顺序

1. 使用已验收的 v003 `work_ready` 和双相机作为统一场景入口。
2. 跑通 VR → Mink → Isaac 的完整抓持遥操作，不录正式数据。
3. 把已完成的官方 Mimic S3 适配层接到单环境、状态观测版
   `reset/step/quality-metrics` manager。
4. 把 A/B 事件 latch 和采集状态机接到 RecorderManager，用 VR 人工提交并回放少量成功示教。
5. 标注唯一 `grasp_handle` 段，先生成 1 集，再做 10 集小批量。
6. 状态数据稳定后再把已启用的 D405/全局 RGB 同步写入 visuomotor 数据集。

## 官方版本依据

- [Isaac Sim 5.1.0 Release Notes](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/overview/release_notes.html)
- [Isaac Lab v2.3.2 Release](https://github.com/isaac-sim/IsaacLab/releases/tag/v2.3.2)
- [Isaac Lab 2.3.2 Mimic/Teleoperation](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html#isaaclab.envs.ManagerBasedRLMimicEnv)
- [Isaac Lab Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
