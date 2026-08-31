# 模式：ROS 2-first 与 Mimic

用于 VR 控制、数据录制、Isaac Lab 环境和 Mimic 数据生成。全部先在本机 4060 Ti 执行；
ROS 2 节点与 Isaac 使用同一 `fasim-isaac:5.1.0-rm75-lab232` 容器。

## 唯一当前路线

1. 读取 `docs/core/README.md`、`docs/architecture/ros2_mimicgen.md` 和相关官方资料。
2. 用 v003 场景启动单环境，验证 reset、60 Hz action/physics、观测和接触。
3. 通过 `isaac_vr` 接收 Quest 输入，经 Mink 和连续目标后端驱动 Isaac PhysX。
4. 依 `04_collection_state_and_dataset.md` 完成人工 A/B 边界和 RecorderManager 写盘。
5. 回放至少 10 条成功示教，再按官方 Mimic 单条、十条、小批顺序生成。
6. 每增加 GUI、相机、Recorder 或并行环境，都重新记录峰值显存；8 GB 不足时再讨论
   降分辨率、分进程/离线生成或更大显存设备，不提前改变架构。

## 当前边界

- 当前 USD 直接使用已有 RM75/OmniPicker/Scout 资产，不通过 ROS 2 导入模型。
- ROS 2 只承担在线 VR 目标与仿真接口；Mimic 每步同步数据不得绕 DDS。
- 已通过 manager reset/step、观测、接触张量和离线采集契约。
- S5A 脚本源示教、正式 success、官方 annotation/DataGenerator 和逐 demo 回放工程 smoke
  已通过；`s5c` 同 reset/低 action 多样性，不能作为增强有效性证明。真人 Quest 与 RGB 扩展待验。
- 旧水果任务不得恢复为当前实现。

## 放行门禁

- `/clock`、关节状态、末端位姿、夹爪和目标命令连续且超时保护有效。
- reset/step/对象位姿/成功信号可自动测试。
- 腕部、场景和独立 global 相机实际像素/视频通过交叉验收；同 prim 或相同字节失败。
- 成功示教 HDF5 可重开、校验和确定性回放。
- `pipeline_*_s5c` 仅为 smoke 基线；正式生成集还须证明 source→target 非恒等变换、至少
  5 个 target pose、至少 3 个 source demo 和无大组重复 action；跨 demo 保持进程隔离。
