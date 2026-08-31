# RM75 冰壶手柄 Mimic 任务包

本包实现 Isaac Lab 2.3.2 的单环境冰壶手柄抓取任务，环境 ID 为
`Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0`。任务只包含接近、闭合夹爪和连续稳定
保持，不推动或搬运冰壶。

## 功能组成

- 单末端 `rm75`、单对象 `curling_handle`、单子任务 `grasp_handle`；
- 7 维相对动作：位置 3 维、轴角 3 维和夹爪 1 维；
- `ManagerBasedRLMimicEnv` 所需的对象位姿、末端位姿和目标转换接口；
- 基于双指接触、夹爪闭合、末端区域、冰壶位移与姿态的成功判定；
- reset、同步 physics step、观测和终止条件；
- 60 Hz Recorder，记录初始状态、action、policy observation、末端目标和结果状态；
- A 键保存、B 键放弃、写盘后重开校验和来源 manifest；
- Quest 遥操作和自动轨迹采集共用的 reset 与数据契约。

单子任务的 `subtask_term_signal` 为 `None`，成功 episode 的末端即为该子任务末端。环境仍在
`obs_buf["subtask_terms"]["grasp_handle"]` 中提供成功状态，用于标注和验证。

## 关键观测

```text
obs_buf["policy"]["eef_pos"]                    # (N, 3)，base_footprint
obs_buf["policy"]["eef_quat"]                   # (N, 4)，wxyz
obs_buf["datagen_info"]["curling_handle_pose"]  # (N, 7)，xyz+wxyz
obs_buf["subtask_terms"]["grasp_handle"]        # (N,)，bool
```

所有 action、state、观测与末端目标都通过同一个同步 `env.step(action)` 记录。ROS 2 只提供
Quest 在线目标和采集事件，不作为 Mimic 内部数据总线。

## Reset 与来源约束

生产 reset 配置（记录冰壶初始位置及可达范围的 JSON 文件）位于
`assets/rm75_curling/d2a_reset_scan.json`。其中 `D2A` 是本项目内部的历史阶段编号，含义是
“reset 区域扫描与冻结”；文件名中的 `d2a` 为兼容既有脚本保留，不是使用者需要执行的阶段。
该配置包含 9 个已验证锚点，区域为 `Δx=[-15,+15] mm`、
`Δy=[-15,0] mm`。Quest 遥操作数据标记为 `vr_teleop`，自动轨迹数据标记
为 `scripted`，自动 Recorder 接口测试标记为 `runtime_reset_gate`；三者不可互换。

## 验证

```bash
cd /storage1t/isaac_sim
PYTHONPATH=source/rm75_curling_mimic:. \
  python3 -m unittest discover -s tests -p 'test_*.py'
python3 scripts/validate_rm75_curling_mimic.py
ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh
```

运行入口见 [`docs/core/README.md`](../../docs/core/README.md)，稳定配置见
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md)。

## 官方依据

- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Create a Manager-Based Environment](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/tutorials/03_envs/create_manager_base_env.html)
- [Isaac Lab 2.3.2 Mimic Data Generation API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
