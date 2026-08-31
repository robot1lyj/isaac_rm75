# 模式：ROS 2-first 与 Mimic

用于 VR 控制、数据录制、Isaac Lab 环境和 Mimic 数据生成。全部先在本机 4060 Ti 执行；
ROS 2 节点与 Isaac 使用同一 `fasim-isaac:5.1.0-rm75-lab232` 容器。

## 唯一当前路线

1. 读取 `docs/core/README.md`、`docs/architecture/ros2_mimicgen.md` 和相关官方资料。
2. 用 v003 场景启动单环境，验证 reset、60 Hz action/physics、观测和接触。
3. 普通诊断可由 `isaac_vr` 经 Mink/trajectory 驱动 PhysX；正式采集由 VR runtime 直接生成
   同步 7D action，禁止两条执行链并发。
4. 每次 episode 在可达区域随机 reset 冰壶，依 `docs/core/02_vr_collection.md` 完成人工
   A/B 边界和 RecorderManager 写盘；记录请求/实际 reset pose 和 source provenance。
5. 通过 `run_rm75_vr_to_mimic.sh` 或 `run_rm75_scripted_to_mimic.sh` 回放 source，再按官方 Mimic 单条、十条、目标数量顺序在独立 target reset 上生成。
6. 每增加 GUI、相机、Recorder 或并行环境，都重新记录峰值显存；8 GB 不足时再讨论
   降分辨率、分进程/离线生成或更大显存设备，不提前改变架构。

## 当前边界

- 当前 USD 直接使用已有 RM75/OmniPicker/Scout 资产，不通过 ROS 2 导入模型。
- ROS 2 只承担在线 VR 目标与仿真接口；Mimic 每步同步数据不得绕 DDS。
- 已通过 manager reset/step、观测、接触张量和离线采集契约；三个一键入口的主机参数/拒绝门禁与 D2B verify-all 回归通过。
- S5A scripted source、正式 success、官方 annotation/DataGenerator 和逐 demo 回放工程 smoke
  已通过；D1/D2A-F/D2B/D2C 与 P0 batch gate 已完成。P1 修复 VR production reset/Recorder，P2
  已让 live manifest 写入 `vr_teleop` demo/reset/seed 映射并让 annotation/generation/validator
  传播 source kind；P5 只做有调用证据的交付清理、必要注释和文档收敛，不能借机重构核心链路；D3B/L2 仍必须使用真实 Quest/VR source，RGB 后置。
- 旧水果任务不得恢复为当前实现。

## 放行门禁

- `/clock`、关节状态、末端位姿、夹爪和目标命令连续且超时保护有效。
- reset/step/对象位姿/成功信号可自动测试。
- 腕部、场景和独立 global 相机实际像素/视频通过交叉验收；同 prim 或相同字节失败。
- 成功示教 HDF5 可重开、校验和确定性回放。
- `pipeline_*_s5c` 仅为 smoke 基线；L1 脚本批量必须标记 scripted 并覆盖多 target pose，
  L2 的 source 必须标记且实证为 `vr_teleop`；跨 demo 保持进程隔离。
