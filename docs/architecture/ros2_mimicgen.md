# 纯仿真架构：ROS 2 遥操作 → Isaac Sim 冰壶任务 → Isaac Lab Mimic

## 已确定边界

- 产品只运行在 Isaac Sim，不开发或验收真机驱动、硬件接口和 sim/real 切换。
- 当前唯一任务是固定 Scout Mini 上的 RM75 + OmniPicker 操作冰壶手柄。
- Isaac Sim 固定为 5.1.0；本机 4060 Ti 派生镜像已固定并验证 Isaac Lab 2.3.2，不跟随
  6.0 的 `develop/main` API。
- VR、Mink 和 ROS 2 控制代码继续保留；旧水果任务入口已从当前工作树移除。
- 第一阶段已冻结为闭合夹爪抓住把手并稳定保持，不推动、不抬起冰壶；Mimic 开始按
  官方接口落地。

详细方案比较、理由和待确认项见
[`05_mimic_official_pipeline.md`](../core/05_mimic_official_pipeline.md)，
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
| Mimic 环境 | `source/rm75_curling_mimic/` | Gym + 单环境 manager 已加载 v003 并通过 100 reset、step、观测/双指过滤接触张量；禁止碰撞和真实抓持 live 校准待做 |
| 数据录制 | 人工边界状态机 + 官方 HDF5 契约 | RecorderManager 60 Hz、A/B、HDF5 重开与移动回放已测；Quest A/真实示教待验收 |

## 两条链必须互斥

普通控制诊断保留原 ROS 2 链：`mapper → Mink → trajectory → /joint_command`。正式采集不用
这条执行链，而是：

```text
Quest/WebXR
  → isaac_vr mapper（ROS 2 mapped pose / gripper / A/B）
  → rm75_vr_reset_runtime（状态机、共享 reset profile、7D relative action）
  → Isaac Lab action manager + 带 work_ready 零空间正则的 D-IK action term
  → PhysX articulation
  → RecorderManager（Grip 门控、60 Hz、A 导出/B 丢弃）
```

七轴关节对 6D 末端任务有一个冗余自由度。采集执行端必须锁存最后末端目标，并把姿态回正
量投影到 Jacobian 零空间；相对 D-IK 的全零 action 只表示“从当前实测位姿零增量”，不能
作为持位控制，否则重力偏移会被下一步接纳。该正则不改变对外 7D action 数据格式。

这样 ROS 2 仍负责遥操作输入，但 `env.step()`、reset、动作应用和 Recorder 的时间边界都在
同一个 Isaac Lab 进程。采集 runtime 每秒检查 ROS 图；发现 Mink target、trajectory 或
`/joint_command` publisher 就失败关闭，防止两个控制器同时写机器人。

普通链证明了 ROS 2 目标可以驱动仿真；采集链已经证明自动加载/Play、ROS A/B、共享 reset
profile、单 writer 与 HDF5 重开。D1 的 9 点 reset-only 门禁已通过；D2A 的全/半包络各 25 点
扫描完成，D2A-F 已从现有 manifest 修正冻结器并冻结 `[-15,+15]×[-15,0] mm` production
region（区域 `14/15`、source anchors `9/9`）；D2B 已完成 scripted source/annotation/
Mimic 1→10、独立 target replay 和 host `verify-all`，但仍因为以下事项不能宣称最终 VR 产品：

1. Quest B 与 reset 后 Grip 重武装实机门禁；
2. 底盘/地面禁止碰撞传感器，以及双指力阈值与连续 10 步真实抓持校准；
3. 正式示教回放门禁；双相机同步 HDF5 后置到 state-only 稳定之后。

## 为什么暂不把正式 Controller Manager 当成 Mimic 前置条件

项目已经只做仿真。正式 `ros2_control/controller_manager` 仍可改善标准化启动和状态
管理，但它不能自动提供 Mimic 所需的同步 `env.step()`、对象位姿、reset 或成功判定。
当前兼容轨迹后端已经保留标准 `JointTrajectory` 边界并通过 live 门禁，所以先用它完成
VR 全链更划算；是否安装正式 Controller Manager 不应阻塞 Mimic 环境设计。

## 下一阶段顺序

1. D2C：在冻结 region 和独立 target seed 上完成 100 条 state-only、抽样物理回放和两个 target
   视频。
2. D2C 通过后，再做 Quest B/A 真实示教与 D3/D4；D3B 仍必须由真人完成。
3. 状态数据稳定后再把已启用的 D405/全局 RGB 同步写入 visuomotor 数据集。

## 官方版本依据

- [Isaac Sim 5.1.0 Release Notes](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/overview/release_notes.html)
- [Isaac Lab v2.3.2 Release](https://github.com/isaac-sim/IsaacLab/releases/tag/v2.3.2)
- [Isaac Lab 2.3.2 Mimic/Teleoperation](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html#isaaclab.envs.ManagerBasedRLMimicEnv)
- [Isaac Lab Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
