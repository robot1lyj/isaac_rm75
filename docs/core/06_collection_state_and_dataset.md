# 06 VR 采集状态机与数据格式

本文冻结第一阶段示教采集的 episode 边界和数据契约。状态机代码位于
`source/rm75_curling_mimic/rm75_curling_mimic/collection.py`；Isaac Lab 的
`RecorderManager` 仍是正式 HDF5 的唯一写入者，不在 ROS 2 节点里另写一套数据集。

## 状态机

```text
RESETTING --reset_complete--> READY --start--> RECORDING
    ^                                  |  ^
    |                                  |  `--start-- PAUSED
    |                                  `-----stop---->
    |
    +-- success: export_success → reset
    +-- failure/timeout/reset: discard → reset
```

| 当前状态 | 事件 | 结果 |
| --- | --- | --- |
| `RESETTING` | `reset_complete` | 机器人、冰壶和 recorder settle 完成，进入 `READY` |
| `READY` | `start` | 创建本轮 buffer，进入 `RECORDING` |
| `RECORDING` | `stop` | 暂停写帧，保持场景，不 reset |
| `PAUSED` | `start` | 恢复同一个 episode，不新增 attempt |
| `RECORDING` | 连续 10 步 `success` | 只导出成功 episode，再 reset 到 `work_ready` |
| `RECORDING/PAUSED` | `failure` / `timeout` / `reset` | 丢弃当前 buffer，再 reset |
| `READY` | `reset` | 不产生空 episode，只重置场景 |

`grip` 是机械臂运动的 deadman，不是 episode 结束键。第一次有效 grip 可以由 runtime
转换为 `start`；松 grip 只停止增量控制、清 VR 锚点，不自动回 `work_ready`，否则同一条
示教无法重新握持手柄继续操作。主动 reset 后才回 `work_ready`。

计划把 Quest 右手 A 键映射为 `reset`。当前自定义 VRP1 84 字节帧只有 pose、grip 和
trigger，没有 A 键字段，因此现在只能由键盘 `R`、采集 UI 或未来 ROS 请求产生 reset。
在协议实际扩展并 live 验收前，不把“A 键可用”标成完成。

## HDF5 唯一格式

使用 Isaac Lab 2.3.2 `HDF5DatasetFileHandler`/`EpisodeData`，根布局固定为：

```text
data/                                      # attrs: total, env_args(JSON)
  demo_0/                                  # attrs: num_samples, seed, success
    initial_state/...                      # reset 后的相对场景状态
    states/...                             # (T, ...)，每个 step 后的场景状态
    actions                                # (T, 7), float，env.step 原始动作
    processed_actions                      # (T, 7), float，可选诊断字段
    obs/policy/eef_pos                     # (T, 3), base_footprint
    obs/policy/eef_quat                    # (T, 4), wxyz
    obs/datagen_info/eef_pose/rm75         # (T, 4, 4)，标注后必需
    obs/datagen_info/object_pose/curling_handle
                                              # (T, 4, 4)，标注后必需
    obs/datagen_info/target_eef_pose/rm75  # (T, 4, 4)，标注后必需
    obs/datagen_info/subtask_term_signals/ # 最终单段允许为空
```

动作频率固定 `20 Hz`，每个 action 对应严格 3 个 `60 Hz` PhysX step。`T` 是 action step
数量，所有逐步字段的第一维必须等于 `T`。四元数统一 `wxyz`；成功 episode 的
`success=true`，失败或人工 reset 的 buffer 不写入正式源数据集。Isaac Lab 2.3.2 标准
recorder 不产生 `next_obs`，本阶段不私自增加不被官方 Mimic 消费的并行 schema。

第一版 Mimic 源数据是 state-only。双相机 visuomotor 扩展沿用同一 episode，在
`obs/policy` 下成对加入：

```text
scene_rgb   (T, 720, 640, 3), uint8
wrist_rgb   (T, 225, 225, 3), uint8
```

两路图像必须来自同一个 `env.step` 的 observation 时刻，不能由 ROS 2 异步 topic 再拼。
图片会显著增加 HDF5 体积，所以先用 state-only 完成录制、回放和 Mimic 小批生成，之后
再打开两路 RGB；这不改变动作和状态字段。

## Runtime 接线顺序

1. `RESET_ENVIRONMENT`：停止目标输入，reset USD，恢复 `work_ready` 和冰壶初始状态，
   清 recorder/IK/成功计数，settle 后发 `reset_complete`。
2. `BEGIN_EPISODE`：设置 seed 和初始状态，再让 RecorderManager 开始接受同步 step。
3. 每次 `RECORDING`：取得一个 7D action，调用一次 `env.step(action)`，由 recorder 在
   pre-step/post-step 钩子写 action、observation 和 state。
4. 连续成功 10 步：先 `record_pre_reset`、标记 success、export，再 reset；顺序不能反。
5. reset、碰撞、IK 故障或 timeout：丢弃 buffer，不得写入成功数据集。
6. 每条源示教导出后立即用官方 `replay_demos.py` 回放，至少 10 条全部通过才进入生成。

## 当前验收边界

- 已完成：纯 Python 状态迁移、成功导出/失败丢弃顺序、raw/annotated episode shape、
  双 RGB 尺寸和 dtype 自动测试。
- 未完成：VRP1 A 键字段、状态机到 RecorderManager 的正式 adapter、真实 HDF5 写入/
  回放、接触 success manager 和双相机同步 HDF5 live 门禁。

官方依据：

- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 record_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/tools/record_demos.py)
- [Isaac Lab 2.3.2 HDF5DatasetFileHandler](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/source/isaaclab/isaaclab/utils/datasets/hdf5_dataset_file_handler.py)
- [Isaac Lab 2.3.2 EpisodeData](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/source/isaaclab/isaaclab/utils/datasets/episode_data.py)
- [Isaac Lab 2.3.2 DataGenInfoPool](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/source/isaaclab_mimic/isaaclab_mimic/datagen/datagen_info_pool.py)
