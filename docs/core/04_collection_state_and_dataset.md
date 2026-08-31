# 04 VR 采集状态机与数据格式

状态机与 HDF5 校验代码位于
`source/rm75_curling_mimic/rm75_curling_mimic/collection.py`。正式数据集只允许 Isaac Lab
2.3.2 `RecorderManager` 写入，ROS 2 节点只交付动作和人工事件。

## 输入与 episode 边界

| Quest 输入 | 语义 | ROS 2 事件 |
| --- | --- | --- |
| 第一次右 Grip | 建 VR 锚并开始 episode | runtime `start` |
| 松开右 Grip | 停止运动并清锚；不结束、不 reset | 无 |
| Trigger | 控制夹爪 | `/isaac_vr/right_gripper_position` (`Float64`) |
| 右 A | 人工确认成功 | `/isaac_vr/collection/commit_success` |
| 右 B | 放弃、丢弃并 reset | `/isaac_vr/collection/abort` |

A/B 是 VRP1 右手块 `+33/+34` 的 `uint8` 按下沿序号。mapper 负责首帧建基线、长按不重复和
`255→0`；runtime 把每条 ROS 消息当成一个新按下沿，序号只作诊断，因此重连后复用旧序号
不会吞掉第一个 B。同一步 A/B 冲突时 B 优先。抓持连续 10 步只作为质量指标和 Mimic signal，
不自动结束任务。

## 状态机

```text
RESETTING → READY → RECORDING → FINALIZING → RESETTING
                 \-- B/fault --> discard --/
FINALIZING -- write failed --> SAVE_ERROR -- retry --> FINALIZING
```

- 第一次 Grip 才创建 active episode；松 Grip 只暂停人工增量，Recorder 继续逐步记录 hold
  action/state，避免 replay 时间轴断裂；buffer 不切段。
- A 只请求 finalize。只有 export、flush、重开和字段校验全部成功后才 reset。
- 写盘失败保留场景和 buffer，允许重试；不得自动清场。
- B 在活动 episode 中丢弃 buffer；在 READY 中只执行一次干净 reset。reset 使用共享
  `rm75_curling_mimic.reset_profile`，支持 `fixed` 兼容模式；正式 `reachable_xy` 从完成的
  D2A production manifest 读取冻结的 3×3 source anchors。
- D1 兼容 profile 已声明并通过相对 stone 默认 root 的 3×3 XY 锚点；正式 production profile
  为 `Δx={-15,-7.5,+15} mm`、`Δy={-15,-7.5,0} mm`、`yaw=0`，与 scripted source 使用同一
  9 anchors。reset manifest 记录 production manifest、region、profile source、请求/实际
  stone pose 和 settle 后 handle pose。reset 后必须收到一帧新的 Grip release，再次 press 才能
  重新动作；旧输入或一直按住的 Grip 不能穿过 reset。

## 当前采集 runtime

`run_rm75_vr_reset_runtime.sh` 是采集链的唯一 Isaac 入口：自动加载 v003、自动 Play，环境
action manager 独占 articulation；它在 `env.reset()` 前安装 sampler sample，settle 后审计
requested→actual stone root 和当前 handle pose。`reachable_xy` 必须读取 D2A manifest，使用其中
9 个 source anchors，并把来源写入 reset manifest。`start_rm75_vr_reset_stack.sh` 只启动 Quest
mapper；若 ROS 图出现 Mink/trajectory/`/joint_command` writer，runtime 失败关闭。A 已接
RecorderManager 成功导出；B 丢弃内存 episode 后执行真实 `env.reset(seed=sample.seed)`。

D1 reset-only 自动门禁已连续发布 8 个 ROS B 事件，完成初始加后续共 9 次 reset；9 个锚点
均实际应用，位置误差最大 `0.720 mm`、旋转误差最大 `0.691 mrad`，机器人参考 EEF/关节
最大误差 `0.0175 mm/0.000205 rad`，单 writer 与 Grip release→re-press 门禁通过。该结果
不代替 Quest 按键 live 验收；legacy full audit 仍由上面的兼容命令单独覆盖。

D2A 脚本代理扫描已在同一 reset 契约下完成 ±30 mm 和一次允许的 ±15 mm 半包络各 25 点；正式
成功分别为 `14/25`、`15/25`。D2A-F 已从现有 manifest 按全部已测点成功率修正并冻结最大连续
合格矩形：`Δx=[-15,+15] mm、Δy=[-15,0] mm`，区域 `14/15`，boundary-covering source
anchors `9/9`。50 点物理结果不变，下一步可进入 D2B。
runtime 关闭所有自动 termination：松 Grip/断流只 PAUSE 并无限期持位，只有 B
触发 reset。15 cm ROS 下行、2 s 断流持位和相同序号的两次 B 已通过进程间 live 门禁。

## 正式 HDF5 契约

```text
data/                                      # attrs: total, env_args(JSON)
  demo_0/                                  # attrs: num_samples, seed, success
    initial_state/...
    initial_controller_state/...           # stateful velocity-IK replay state
    states/...
    actions                                # (T, 7), float
    processed_actions                      # (T, 7), optional
    obs/eef_pos                            # (T, 3)
    obs/eef_quat                           # (T, 4), wxyz
    obs/datagen_info/eef_pose/rm75         # (T, 4, 4), annotated
    obs/datagen_info/object_pose/curling_handle
                                             # (T, 4, 4), annotated
    target_eef_pose                       # (T, 4, 4), source absolute target
    obs/datagen_info/target_eef_pose/rm75  # (T, 4, 4), annotated
```

成功源数据均为 `success=true`；VR Recorder 当前启用 5 个 terms（initial state、actions、policy
observation、states、absolute target），并额外保存 reset 边界的
`reset_controller_state`；`target_eef_pose` 在每个录制 `env.step` 前设置并与 action 同步。
正式 live manifest 使用 `stage=vr_teleop_source`、`source_kind=vr_teleop`，逐条写出
`demo → reset_sample/offset/seed → HDF5` 映射。`--auto-record-steps` 只属于 synthetic
`runtime_reset_gate`，不能进入 VR source pipeline。`num_samples` 必须与逐步字段第一维一致，seed 必须存在，
所有浮点数 finite。action 是 `60 Hz` 的 7D relative pose + gripper，与 `60 Hz` PhysX
逐步对应。速度 IK 的 `q_ref/previous_target` 另存 `initial_controller_state`，回放在官方
`reset_to(initial_state)` 后恢复。操作原因和写盘错误写运行日志。

双相机扩展仍写在同一步 observation：

```text
obs/scene_rgb   (T, 720, 640, 3), uint8
obs/wrist_rgb   (T, 225, 225, 3), uint8
```

第一批先录 state-only 并通过回放；再启用双 RGB，不改变动作或 episode 语义。

## 一条示教的严格流程

1. reset 机器人、夹爪、冰壶、速度、IK/VR/Recorder，settle 后进入 READY。
2. Grip 建锚：保存 initial state、创建 buffer，进入 RECORDING。
3. 每周期取最新 7D action，只调用一次同步 `env.step(action)`，再记录该步 observation。
4. 操作者确认抓取质量后按 A；完成当前 step 后 export、flush、重开校验。
5. 校验成功才 reset 回 READY；B 丢弃当前 buffer 后 reset。Grip release、断流或等待时间
   只暂停，不结束、不丢弃、也不 reset；故障进入可审计错误路径，不能伪装成超时清场。
6. 每条成功示教立即用官方回放工具验证；累计至少 10 条全部通过才进入 Mimic。

当前已完成 A/B 协议、latch、状态机、RecorderManager adapter 和正式 HDF5 写盘重开门禁：
固定 reset 的 9 个 60 Hz 控制步得到 9 个 sample，包含 `(9,4,4)` absolute target stream；ROS A
导出 `demo_0`，第二个 episode 经 ROS B 放弃后文件仍只有一个 demo。production reset-only
从 D2A manifest 使用 9 anchors 并通过 9/9；仍待 Quest A live 与真实示教回放。

官方依据：

- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 record_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/tools/record_demos.py)
- [Isaac Lab 2.3.2 replay_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/tools/replay_demos.py)
- [HDF5DatasetFileHandler](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/source/isaaclab/isaaclab/utils/datasets/hdf5_dataset_file_handler.py)
