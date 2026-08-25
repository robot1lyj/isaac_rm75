# 06 VR 人工采集状态机与数据格式

本文冻结与具体任务无关的 episode 边界。状态机、异步按键 latch 和 HDF5 校验位于
`source/rm75_curling_mimic/rm75_curling_mimic/collection.py`；Isaac Lab 2.3.2
`RecorderManager` 仍是正式数据集的唯一写入者，ROS 2 节点不得另写一套 HDF5。

## 固定输入语义

| Quest 输入 | 语义 | ROS 2 事件 |
| --- | --- | --- |
| 第一次右 Grip | 建 VR 锚并开始 episode | runtime 转为 `start` |
| 松开右 Grip | 停止增量运动并清锚；不结束、不 reset | 无采集事件 |
| Trigger | 控制夹爪 | `/rm75/gripper_target` |
| 右 A | 操作者确认整条 episode 成功 | `/isaac_vr/collection/commit_success` (`UInt8`) |
| 右 B | 操作者放弃；丢弃并 reset | `/isaac_vr/collection/abort` (`UInt8`) |

A/B 使用 VRP1 右手块 `+33/+34` 的 `uint8` 按下沿序号，包长仍为 84 bytes。C++
接收端首帧只建基线、长按不重复、支持 `255 → 0`，并把浏览器重载造成的大幅倒退当作
新基线。`OperatorEventLatch` 在完整 `env.step()` 边界消费 ROS 事件；同一步 A/B 冲突时
B 优先，避免错误示教被保存。

## 状态机

```text
RESETTING --reset_complete--> READY --first_grip/start--> RECORDING
    ^                            |                         |
    |                            `--B/abort----------------'
    |                                                      |
    |                      A/commit_success                 |
    |                                                      v
    `--export_complete-- FINALIZING <---retry_export--- SAVE_ERROR
              ^              |
              |              `---export_failed--------------'
              |
    RECORDING/PAUSED --B/reset/timeout/fault--> discard --> RESETTING
```

- `commit_success` 只进入 `FINALIZING` 并请求导出，不能同时 reset。
- 只有 HDF5 flush、重开和字段校验完成后，runtime 才发 `export_complete` 并 reset。
- `export_failed` 进入 `SAVE_ERROR`，保留场景和 buffer；可重试，不能自动清场。
- B 在 `READY` 只重新 reset/randomize，不产生空 episode；在活动 episode 中先丢弃。
- `PAUSED` 只给显式 UI/断流恢复使用；普通 Grip 松开不会切换采集状态。
- 原连续 10 步抓持检测保留为任务质量指标和 Mimic subtask signal，不再终止 episode。

## 正式 HDF5 唯一格式

沿用 Isaac Lab 2.3.2 `HDF5DatasetFileHandler`/`EpisodeData`：

```text
data/                                      # attrs: total, env_args(JSON)
  demo_0/                                  # attrs: num_samples, seed, success
    initial_state/...                      # reset 后的场景状态
    states/...                             # (T, ...)，每个同步 step 后状态
    actions                                # (T, 7), float
    processed_actions                      # (T, 7), float，可选诊断
    obs/policy/eef_pos                     # (T, 3), base_footprint
    obs/policy/eef_quat                    # (T, 4), wxyz
    obs/datagen_info/eef_pose/rm75         # (T, 4, 4)，标注后必需
    obs/datagen_info/object_pose/curling_handle
                                              # (T, 4, 4)，标注后必需
    obs/datagen_info/target_eef_pose/rm75  # (T, 4, 4)，标注后必需
    obs/datagen_info/subtask_term_signals/ # 最终单段允许为空
```

正式源数据只接收 A 提交的 episode，因此 `success=true`。`num_samples` 必须等于所有
逐步字段的第一维 `T`，`seed` 必须存在；action 固定 `20 Hz`，每个 action 严格对应 3 个
`60 Hz` PhysX step。四元数统一 `wxyz`，浮点字段必须 finite。

不向官方 demo group 私加 `termination_reason` 或 A/B 序号。操作原因、序号、写盘错误和
计数写入 runtime 审计日志；正式 HDF5 保持 Isaac Lab 工具可直接读取的字段。当前单测会
真实创建、flush、重开临时 HDF5，并验证 `data/demo_0` 的官方属性和数据 shape；这不是
正式 RecorderManager 的替代实现。

双相机 visuomotor 扩展仍在同一 episode 的 `obs/policy` 下成对加入：

```text
scene_rgb   (T, 720, 640, 3), uint8
wrist_rgb   (T, 225, 225, 3), uint8
```

两路图像必须来自同一个 `env.step` observation 时刻。第一批先录 state-only；真实
RecorderManager 回放通过后再开启 RGB，不改变 episode 边界和动作格式。

## Runtime 严格顺序

1. 启动时 reset 机器人、夹爪、任务物体、速度、IK/VR/Recorder 状态，settle 后进入
   `READY`。
2. 第一次 Grip：记录 `initial_state`、创建 buffer、进入 `RECORDING`。
3. 每个录制周期：取最新 7D action，执行一次 `env.step(action)`，同步写 action、state、
   observation；Grip 松开只产生零运动/离合，不结束 episode。
4. A：在当前 step 完成后 `record_pre_reset`、设置 success、export、flush、重开验证；
   成功后发 `export_complete`，然后 reset。
5. B/reset/timeout/fault：丢弃活动 buffer，不写正式源数据集，然后 reset。
6. 保存失败：发 `export_failed`，保持场景和 buffer，人工重试或明确 B 放弃。
7. 每条成功源示教立即用官方 `replay_demos.py` 回放；至少 10 条全部通过才进入生成。

## 当前验收边界

- 已完成：A/B WebXR 按下沿、84-byte VRP1 编解码、C++ 去重、两个 ROS 2 事件 publisher、
  异步事件 latch、人工提交/保存失败状态机、raw/annotated/RGB shape 和临时 HDF5 重开测试。
- 未完成：Quest live 按键验收、ROS topic 到正式 Isaac Lab runtime callback、
  RecorderManager 真写/回放、manager scene/action/reset/observation 和双相机 HDF5 live。

官方依据：

- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 record_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/tools/record_demos.py)
- [Isaac Lab 2.3.2 HDF5DatasetFileHandler](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/source/isaaclab/isaaclab/utils/datasets/hdf5_dataset_file_handler.py)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
