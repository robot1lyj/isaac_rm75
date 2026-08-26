# 04 官方 Mimic 实现路线

版本边界固定为 Isaac Sim 5.1.0 对应的 Isaac Lab `v2.3.2`。不恢复旧水果任务或旧
Mimic adapter，也不从旧 HDF5 schema 反推新环境。

## 环境接口

新环境继承 `ManagerBasedRLMimicEnv`，必须实现官方要求的六组语义：

1. `get_robot_eef_pose`；
2. `target_eef_pose_to_action`；
3. `action_to_target_eef_pose`；
4. `actions_to_gripper_actions`；
5. `get_object_poses`；
6. `get_subtask_term_signals`。

普通 manager-based 环境同时负责 reset、同步 step、observations、timeout 和 success。
Mimic 的生成、回放和数据写入直接使用同步 `env.step(action)`；ROS 2 只用于人在环 VR
示教输入，不作为生成器内部每一步的 DDS 总线。

## S3 已落地（2026-08-25）

`source/rm75_curling_mimic/` 已实现框架轻量的任务契约、7 维相对动作编解码、连续抓持质量
判定和六个官方环境适配方法。唯一且最终的 `grasp_handle` 段配置为
`subtask_term_signal=None`、offset `(0, 0)`；最终段由成功 episode 的结尾封闭，不额外
制造切段信号。环境仍保留 `grasp_handle` observation，供自动标注和验收。

这一阶段故意不注册 Gym task。下面四个 observation 的框架轻量契约已经落地；真正的
scene/action/reset/termination manager 尚未完成，因此仍不是可运行环境：

```text
policy/eef_pos                    (N, 3), base_footprint
policy/eef_quat                   (N, 4), wxyz, base_footprint
datagen_info/curling_handle_pose  (N, 7), xyz+wxyz, base_footprint
subtask_terms/grasp_handle        (N,), bool
```

## S4 前置门禁与采集契约已落地（2026-08-25）

`SynchronizedSingleEnvLifecycle` 已冻结 `reset(seed) → observe` 和“一次 7D action →
严格 3 个 PhysX step → 一次 observation”的顺序。本机 `fasim-isaac:5.1.0` 对 v003
完成 100 次同 seed reset：EEF/手柄重复误差为 0、关节最大回差约
`0.000993 rad`、冰壶位置最大回差约 `3e-8 m`。

`CollectionStateMachine`、`OperatorEventLatch`、`validate_episode_data` 与
`validate_episode_hdf5_attributes` 同时冻结示教的开始、人工 A 成功提交、
B 放弃、保存失败保留、reset 以及官方 HDF5 raw/annotated shape。具体按键、字段和图像扩展见
[`06_collection_state_and_dataset.md`](06_collection_state_and_dataset.md)。

这仍只是 S4 前置门禁：本机派生镜像已经安装并运行验证 Isaac Lab 2.3.2、Mimic 和
Robomimic，但尚未实现接触/碰撞/timeout/接触质量 manager，也没有 Gym 注册、
RecorderManager 真实 HDF5 和回放。因此不能把依赖门禁称为“可运行 Mimic 环境”或跳过
VR live 门禁；4090 部署也仍待恢复后完成。

## 第一版 action 和对象

- action：相对末端 6D pose delta + 1D gripper，共 7 维；
- action frame：`base_footprint`；
- object pose key：`curling_handle`，由冰壶刚体 pose 与已标定 handle fixed transform 得到；
- 唯一技能段：`grasp_handle`，对象参考为 `curling_handle`；
- episode success：由操作者右 A 明确提交；`01_task_scope.md` 的连续 10 步判定
  仅作任务质量指标、subtask signal 和离线审计，不自动结束 episode；
- 首批数据：state-only，图像数据另开配置和 HDF5。

## 官方顺序

1. 注册并验证单环境；
2. VR 录制少量成功示教；
3. 回放每条示教；
4. 标注或自动计算唯一子任务边界；
5. 单环境可视生成 1 条；
6. 生成 10 条小集并逐条回放；
7. 统计 attempted/success ratio 后才扩大并行与随机化。

官方参考：

- [Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html)
- [Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab binaries installation](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/setup/installation/binaries_installation.html)
