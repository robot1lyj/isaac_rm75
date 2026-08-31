# 模式：ROS 2 与 Mimic

用于 VR 控制、数据采集、Isaac Lab 环境和 Mimic 数据生成。所有运行先在 RTX 4060 Ti 和
`fasim-isaac:5.1.0-rm75-lab232` 中验证。

## 执行路线

1. 读取 `docs/core/README.md`、`docs/architecture/02_mimic_pipeline.md` 和对应官方资料。
2. 使用正式场景启动单环境，验证 reset、60 Hz action/physics、观测和接触。
3. 正式采集由 VR runtime 生成同步 7D action；不得并发启动 Mink/trajectory 诊断链。
4. 按 `docs/core/02_vr_collection.md` 完成 A/B 边界和 Recorder 写盘，并记录 reset 与来源映射。
5. 使用 `run_rm75_vr_to_mimic.sh` 或 `run_rm75_scripted_to_mimic.sh` 执行单条、十条和目标数量扩增。
6. 每次增加 GUI、相机、Recorder 或并行环境均重新记录显存；8 GB 不足时再调整运行策略。

## 当前边界

- USD 直接使用当前 RM75、OmniPicker 和 Scout 资产，不由 ROS 2 导入模型。
- ROS 2 只负责在线 VR 目标与仿真接口；Mimic 同步数据不通过 DDS 组合。
- 自动轨迹 source、官方标注、Mimic 1/10/100、物理抽样和视频检查已完成。
- VR reset、Recorder、A/B 和来源映射已通过自动化工程验证。
- Quest source 及其 Mimic 扩增仍需现场完成；RGB 在 state-only 链稳定后启用。
- 不恢复与当前冰壶任务无关的旧任务或机器人资产。

## 验证要求

- `/clock`、关节状态、末端位姿、夹爪和目标命令连续，超时保护有效。
- reset、step、对象位姿和成功信号可自动测试。
- 腕部与全局相机通过真实像素交叉检查。
- 成功示教 HDF5 可重开，并完成确定性 source 回放。
- 自动轨迹数据保持 `scripted`，Quest 数据保持 `vr_teleop`；跨 demo 使用独立进程。
