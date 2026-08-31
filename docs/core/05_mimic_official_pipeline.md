# 05 官方 Mimic 实现路线

版本固定为 Isaac Sim 5.1.0 + Isaac Lab 2.3.2。不恢复旧水果任务、旧 adapter 或旧 HDF5。

## 环境契约

环境继承 `ManagerBasedRLMimicEnv`，实现：EEF pose 获取、目标 pose 与 action 双向转换、
gripper action 提取、对象 pose 和 subtask signals。Mimic 生成、回放和写入直接使用同步
`env.step(action)`；ROS 2 只为 VR 示教提供在线目标。

当前 Gym manager 已接入 v003、6D relative D-IK + 1D gripper、reset、timeout、EEF/把手
observation、冰壶掉落 termination 和双指 ContactSensor。已通过单环境 100 次 reset 与短
step；Recorder 的 A/B、60 Hz 原样记录、HDF5 重开和移动回放门禁已通过。S5A 脚本化抓持已
真实经过 PhysX/正式 success term，随后调用官方 annotator 与 DataGenerator。2026-08-31
审计把该结果降级为工程 smoke：当前生成十条同 reset 且只有 3 个唯一 action payload，尚未
证明对象中心变换和数据增强有效；真人 Quest 数据未混入。

## 固定数据语义

- action：`(T, 7)`，末端相对 6D + 1D gripper，frame=`base_footprint`；
- object：`curling_handle`，由冰壶刚体 pose 与固定 handle transform 得到；
- 单一技能段：`grasp_handle`，最终段由成功 episode 结尾封闭；
- success：操作者右 A；连续 10 步物理指标只作质量审计；
- 首批 state-only，双相机在回放稳定后启用。

## 官方实施顺序

1. 完成 `04_collection_state_and_dataset.md` 的 Recorder 闭环（已完成）。
2. 脚本示教、官方 annotation、DataGenerator 和动作回放工程 smoke（已完成）。
3. D2A 的 50 点 reset 区域物理扫描已完成；D2A-F 已删除中心 3×3 前置门禁，并从现有
   manifest 冻结最大连续合格矩形 `[-15,+15]×[-15,0] mm`（`14/15`、source anchors `9/9`），
   下一步进入 D2B。
4. 修复 transform、分布多样性、相机独立性和 deterministic/robustness 分级 validator（待完成）。
5. 冻结第一版 XY holdout；抓取标定、接触阈值和控制 profile 对照不阻塞当前链路。
6. 用至少 5 个 target pose 重新生成十条，记录 selected source 与实际对象变换（待完成）。
7. source/generated 视频和独立 global/scene/wrist 像素验收（scene 视频已核对；其余待完成）。
8. 有效性通过后再增加 RGB 数据写盘、并行环境和规模。

`s5c` 十条 stage 使用独立 Isaac Sim 进程并在 host 侧合并 episode；这是针对该场景
PhysX 接触历史跨 demo 污染的确定性运行约束，不是对官方标注或生成算法的替代。官方入口
仍对应 Isaac Lab 2.3.2 的 `annotate_demos.py`、`generate_dataset.py` 和 `replay_demos.py`。
该事实只证明官方调用路径，不自动证明生成数据具有多样性或可训练价值。

## 4060 Ti 原则

Mimic 从单环境 state-only 开始。若 8 GB 显存不足，先把生成与 RGB 渲染拆成不同阶段、
关闭 GUI/viewport 或降低并行数；只有实测仍不能满足时才讨论其他硬件。容量调整不得改变
源示教格式和任务定义。

官方参考：

- [Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html)
- [Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
