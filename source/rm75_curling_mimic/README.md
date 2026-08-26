# RM75 冰壶把手 Mimic 环境壳与 S4 前置门禁

本目录是 Isaac Lab 2.3.2 官方 Mimic 接口的第一阶段实现（S3），任务固定为
`grasp_handle`：夹爪闭合并稳定抓住冰壶把手，不推动、不抬起冰壶。

## 已实现

- 环境 ID：`Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0`；
- 单末端 `rm75`、单对象 `curling_handle`、单段 `grasp_handle`；
- 7 维动作：基座坐标系中的相对末端位置 3 维、轴角 3 维、夹爪 1 维；
- `ManagerBasedRLMimicEnv` 要求的六个适配方法；
- 连续 10 个 action step 的框架无关抓持质量指标（不自动结束 episode）；
- 官方 `SubTaskConfig` 的单段生成配置；
- `reset → 3×physics → observation` 的同步单环境生命周期；
- Quest A 成功提交/B 放弃、保存失败保留的采集状态机；
- 官方 raw/annotated `EpisodeData`、demo attributes、临时 HDF5 重开和双相机 shape 校验。

最后一个也是唯一一个子任务将 `subtask_term_signal` 设为 `None`。它的终点就是成功
episode 的终点，不需要人为添加一个用于切段的尾部信号；环境仍必须在
`obs_buf["subtask_terms"]["grasp_handle"]` 提供成功状态，供自动标注、验收和调试读取。

## S4 当前边界

本目录仍不会注册 Gym 环境，避免把缺少正式场景 manager 的配置冒充可运行任务。
本机 v003 direct-PhysX 预检已经完成 100 次固定 seed reset，以及每个 action 严格推进
3 个 physics step；下面四个 observation 的 shape/四元数也已自动校验：

```text
obs_buf["policy"]["eef_pos"]                       # (N, 3), base_footprint
obs_buf["policy"]["eef_quat"]                      # (N, 4), wxyz, base_footprint
obs_buf["datagen_info"]["curling_handle_pose"]     # (N, 7), xyz+wxyz, base_footprint
obs_buf["subtask_terms"]["grasp_handle"]           # (N,), bool
```

正式 S4 仍要实现 Isaac Lab 2.3.2 scene/action/reset/observation manager、IK-relative
action term、接触传感、关节/底盘/地面碰撞检查、timeout、质量指标、Gym 注册和
RecorderManager adapter。录制、生成、回放必须直接调用同步 `env.step(action)`；ROS 2
只把 VR 操作者的目标送到示教入口，不能充当 Mimic 每一步的内部数据总线。

采集状态机和 HDF5 字段见 `docs/core/06_collection_state_and_dataset.md`。当前 84-byte
VRP1 已在右手块 `+33/+34` 携带 A/B 按下沿，C++ 发布成功/放弃 ROS 请求；
Quest live 与 RecorderManager runtime callback 仍未验收。

本机 `fasim-isaac:5.1.0-rm75-lab232` 已验证可以导入官方 Mimic/Recorder/Dataset/
DataGenerator 接口，并完成空场景 `SimulationContext reset + 1 physics step`。这只证明
运行栈可用，不改变上述 S4 边界；4090 镜像仍待部署。

## 本地门禁

```bash
PYTHONPATH=source/rm75_curling_mimic:. \
  python3 -m unittest discover -s tests -v
python3 scripts/validate_rm75_curling_mimic.py

mkdir -p .cache/isaaclab-runtime/{kit-cache,kit-logs,kit-data}
docker run --rm --gpus all --network host --user ubuntu \
  --env HOME=/home/ubuntu --env PYTHONUNBUFFERED=1 \
  --env ACCEPT_EULA=Y --env PRIVACY_CONSENT=Y \
  --volume "$PWD/.cache/isaaclab-runtime/kit-cache:/isaac-sim/kit/cache" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-logs:/isaac-sim/kit/logs" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-data:/isaac-sim/kit/data" \
  --entrypoint /isaac-sim/python.sh fasim-isaac:5.1.0-rm75-lab232 \
  /opt/rm75/scripts/test_rm75_isaaclab_runtime.py

docker run --rm --gpus all --network host --user ubuntu \
  --env HOME=/home/ubuntu --env ACCEPT_EULA=Y --env PRIVACY_CONSENT=Y \
  --volume "$PWD:/workspace/FaSim-Isaac:ro" \
  --entrypoint /isaac-sim/python.sh fasim-isaac:5.1.0 \
  /workspace/FaSim-Isaac/scripts/test_rm75_curling_s4_preflight.py \
  --scene /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

前两项不依赖 Isaac Lab；第三项证明官方运行栈和一个物理步可用；第四项证明 v003
direct-PhysX 生命周期可重复，但都不能证明正式 Isaac Lab task 已实例化。只有完整
manager/Gym/RecorderManager 测试通过后才算 S4。

## 官方基准

- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html)
- [Isaac Lab Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
