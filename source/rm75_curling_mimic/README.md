# RM75 冰壶把手 Mimic 环境壳

本目录是 Isaac Lab 2.3.2 官方 Mimic 接口的第一阶段实现（S3），任务固定为
`grasp_handle`：夹爪闭合并稳定抓住冰壶把手，不推动、不抬起冰壶。

## 已实现

- 环境 ID：`Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0`；
- 单末端 `rm75`、单对象 `curling_handle`、单段 `grasp_handle`；
- 7 维动作：基座坐标系中的相对末端位置 3 维、轴角 3 维、夹爪 1 维；
- `ManagerBasedRLMimicEnv` 要求的六个适配方法；
- 连续 10 个 action step 的框架无关成功判定核心；
- 官方 `SubTaskConfig` 的单段生成配置。

最后一个也是唯一一个子任务将 `subtask_term_signal` 设为 `None`。它的终点就是成功
episode 的终点，不需要人为添加一个用于切段的尾部信号；环境仍必须在
`obs_buf["subtask_terms"]["grasp_handle"]` 提供成功状态，供自动标注、验收和调试读取。

## S4 必须补齐后才能运行

本目录目前不会注册 Gym 环境，避免把缺少场景、manager 和 reset 的配置冒充可运行
任务。下一阶段必须提供一个真正的 manager-based 配置，并保证每个物理步同步更新：

```text
obs_buf["policy"]["eef_pos"]                       # (N, 3), base_footprint
obs_buf["policy"]["eef_quat"]                      # (N, 4), wxyz, base_footprint
obs_buf["datagen_info"]["curling_handle_pose"]     # (N, 7), xyz+wxyz, base_footprint
obs_buf["subtask_terms"]["grasp_handle"]           # (N,), bool
```

同时要实现 USD 场景装载、20 Hz action/60 Hz physics、reset/settle、IK-relative action、
接触传感、关节/底盘/地面碰撞检查、timeout 和 episode success。录制、生成、回放必须
直接调用同步 `env.step(action)`；ROS 2 只把 VR 操作者的目标送到示教入口，不能充当
Mimic 每一步的内部数据总线。

## 本地门禁

```bash
PYTHONPATH=source/rm75_curling_mimic:. \
  python3 -m unittest discover -s tests \
  -p 'test_rm75_curling_mimic_contract.py'
python3 scripts/validate_rm75_curling_mimic.py
```

本地门禁不依赖 Isaac Lab；只有 S4 的 4090 容器测试才能证明环境可实例化并完成
PhysX 闭环。

## 官方基准

- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html)
- [Isaac Lab Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
