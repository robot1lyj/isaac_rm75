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

`source/rm75_curling_mimic/` 已实现框架轻量的任务契约、7 维相对动作编解码、连续成功
判定和六个官方环境适配方法。唯一且最终的 `grasp_handle` 段配置为
`subtask_term_signal=None`、offset `(0, 0)`；最终段由成功 episode 的结尾封闭，不额外
制造切段信号。环境仍保留 `grasp_handle` observation，供自动标注和验收。

这一阶段故意不注册 Gym task。下面四个 observation 以及真正的 scene/action/reset/
termination manager 尚未完成，因此当前状态是“可单测的官方接口壳”，不是可运行环境：

```text
policy/eef_pos                    (N, 3), base_footprint
policy/eef_quat                   (N, 4), wxyz, base_footprint
datagen_info/curling_handle_pose  (N, 7), xyz+wxyz, base_footprint
subtask_terms/grasp_handle        (N,), bool
```

S4 将冰壶接触传感和固定底盘碰撞绑定到成功判定，完成 100 次 deterministic reset、
60 Hz physics / 20 Hz action 的同步闭环后，才允许注册任务并开始录源示教。

## 第一版 action 和对象

- action：相对末端 6D pose delta + 1D gripper，共 7 维；
- action frame：`base_footprint`；
- object pose key：`curling_handle`，由冰壶刚体 pose 与已标定 handle fixed transform 得到；
- 唯一技能段：`grasp_handle`，对象参考为 `curling_handle`；
- success：采用 `01_task_scope.md` 的连续 10 步判定；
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
