# 05 官方 Mimic 实现路线

版本固定为 Isaac Sim 5.1.0 + Isaac Lab 2.3.2。不恢复旧水果任务、旧 adapter 或旧 HDF5。

## 环境契约

环境继承 `ManagerBasedRLMimicEnv`，实现：EEF pose 获取、目标 pose 与 action 双向转换、
gripper action 提取、对象 pose 和 subtask signals。Mimic 生成、回放和写入直接使用同步
`env.step(action)`；ROS 2 只为 VR 示教提供在线目标。

当前 Gym manager 已接入 v003、6D relative D-IK + 1D gripper、reset、timeout、EEF/把手
observation、冰壶掉落 termination 和双指 ContactSensor。已通过单环境 100 次 reset 与短
step；Recorder 的 A/B、60 Hz 原样记录、HDF5 重开和移动回放门禁已通过。S5A 脚本化抓持已
真实经过 PhysX/正式 success term，随后由官方 annotator 与 DataGenerator 完成数据闭环；
真人 Quest 数据仍未在本页结果中混入。

## 固定数据语义

- action：`(T, 7)`，末端相对 6D + 1D gripper，frame=`base_footprint`；
- object：`curling_handle`，由冰壶刚体 pose 与固定 handle transform 得到；
- 单一技能段：`grasp_handle`，最终段由成功 episode 结尾封闭；
- success：操作者右 A；连续 10 步物理指标只作质量审计；
- 首批 state-only，双相机在回放稳定后启用。

## 官方实施顺序

1. 完成 `04_collection_state_and_dataset.md` 的 Recorder 闭环（已完成）。
2. 生成至少 10 条短而连续的脚本成功示教，每条立即回放（已完成，10/10）。
3. 使用官方 annotator/DataGenInfoPool 生成唯一段 annotations（已完成，10/10）。
4. 单环境、可视化生成 1 条，并逐步检查接触和动作（已完成）。
5. 生成 10 条小集，只保留成功 episode，逐条回放（已完成，10/10）。
6. 报告 attempted/success ratio、失败类型和显存峰值（已记录在 `docs/run_log.md`）。
7. 最后再增加对象随机化、RGB、并行环境和规模（仍为后置事项）。

本轮十条 stage 使用独立 Isaac Sim 进程并在 host 侧合并已验证 episode；这是针对该场景
PhysX 接触历史跨 demo 污染的确定性运行约束，不是对官方标注或生成算法的替代。官方入口
仍对应 Isaac Lab 2.3.2 的 `annotate_demos.py`、`generate_dataset.py` 和 `replay_demos.py`。

## 4060 Ti 原则

Mimic 从单环境 state-only 开始。若 8 GB 显存不足，先把生成与 RGB 渲染拆成不同阶段、
关闭 GUI/viewport 或降低并行数；只有实测仍不能满足时才讨论其他硬件。容量调整不得改变
源示教格式和任务定义。

官方参考：

- [Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html)
- [Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
