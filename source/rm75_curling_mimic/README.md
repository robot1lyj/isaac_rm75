# RM75 冰壶把手 Mimic 单环境

本目录是 Isaac Lab 2.3.2 官方 Mimic 接口的第一阶段实现（S4），任务固定为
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
- 官方 raw/annotated `EpisodeData`、demo attributes、正式 HDF5 重开和双相机 shape 校验；
- 60 Hz 控制逐步 Recorder、ROS A 导出、ROS B 丢弃和 controller-state 回放闭环。

脚本 source 的多位置 D2A 扫描入口为仓库根目录的
`scripts/scan_rm75_reset_region.py`；它只用于物理可达性和数据链路预检，结果必须保持
`source_kind=scripted`。当前 50 点扫描已完成，D2A-F 已从现有 manifest 删除错误的中心 3×3
前置门禁并冻结最大连续合格矩形 `[-15,+15]×[-15,0] mm`（区域 `14/15`、source anchors
`9/9`）；D2B 已完成 source/annotation/Mimic 1→10、10/10 physical replay 和 host 验收，下一步
为 D2C 100 条批量。脚本结果不能写成 `vr_teleop`。

最后一个也是唯一一个子任务将 `subtask_term_signal` 设为 `None`。它的终点就是成功
episode 的终点，不需要人为添加一个用于切段的尾部信号；环境仍必须在
`obs_buf["subtask_terms"]["grasp_handle"]` 提供成功状态，供自动标注、验收和调试读取。

## S4 当前状态

环境已注册为 Gym task，并以 Isaac Lab 2.3.2 的 `ManagerBasedRLMimicEnv` 实际加载
受 Git 管理的 runtime layer（引用 v003 并替换错误的 link4 collider）。当前 manager 已包含
单环境 scene、带 `work_ready` 零空间姿态正则的 7D relative
D-IK + binary gripper action、
reset、timeout、state observation 和冰壶掉落 termination。双指 ContactSensor 分别绑定
`narrow3_Link`、`wide3_Link`，只过滤冰壶 Stone；抓持质量信号要求双指接触、闭合、
末端处于把手区、石体位移/倾角和关节限位均通过，并连续保持 10 个 action step。

本机 v003 direct-PhysX 预检已经完成 100 次固定 seed reset；正式 manager runtime 又完成
Gym 实例化、100 次同 seed reset 和 2 次 action step，并确认两个过滤接触张量均为
`(1, 1, 1, 3)`。
下面四个 observation 已由真实 manager 自动校验：

```text
obs_buf["policy"]["eef_pos"]                       # (N, 3), base_footprint
obs_buf["policy"]["eef_quat"]                      # (N, 4), wxyz, base_footprint
obs_buf["datagen_info"]["curling_handle_pose"]     # (N, 7), xyz+wxyz, base_footprint
obs_buf["subtask_terms"]["grasp_handle"]           # (N,), bool
```

S4 还没有全部放行：双指真实夹持力阈值、抓持连续 10 步和禁止碰撞需要下午 live
校准；底盘/地面禁止碰撞传感器尚未接入，当前这两个条件 fail-open 为 false；
RecorderManager adapter 与真实 HDF5 导出已实现，正式示教回放尚未完成。录制、生成、回放必须直接调用
同步 `env.step(action)`；ROS 2 只把 VR 操作者的目标送到示教入口，不能充当 Mimic 每一步
的内部数据总线。

采集状态机和 HDF5 字段见 `docs/core/02_vr_collection.md` 与 `docs/core/04_mimic_pipeline.md`。
当前 84-byte
VRP1 已在右手块 `+33/+34` 携带 A/B 按下沿，C++ 发布成功/放弃 ROS 请求；
15 cm 下行、断流无限持位及重复序号 B 已通过 ROS live；Recorder runtime callback 已通过
合成 ROS A/B live 门禁，Quest A 按键仍待验收。

本机 `fasim-isaac:5.1.0-rm75-lab232` 已验证官方 Mimic/Recorder/Dataset/DataGenerator
接口、空场景物理步和上述 v003 manager 闭环。Quest A、正式回放和真实抓持仍待 live 验收。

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
  --env HOME=/home/ubuntu --env PYTHONUNBUFFERED=1 \
  --env ACCEPT_EULA=Y --env PRIVACY_CONSENT=Y \
  --env PYTHONPATH=/workspace/FaSim-Isaac/source/rm75_curling_mimic:/workspace/FaSim-Isaac \
  --volume "$PWD:/workspace/FaSim-Isaac:ro" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-cache:/isaac-sim/kit/cache" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-logs:/isaac-sim/kit/logs" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-data:/isaac-sim/kit/data" \
  --entrypoint /isaac-sim/python.sh fasim-isaac:5.1.0-rm75-lab232 \
  /workspace/FaSim-Isaac/scripts/test_rm75_curling_manager_env.py \
  --scene /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd \
  --steps 2
```

前两项是宿主机单测和静态门禁；第三项验证官方运行栈；第四项是真实 v003
manager/Gym/reset/step/observation/ContactSensor 门禁。Recorder 自动门禁命令见
`PROJECT_SETUP.md`；正式示教回放和 live 抓持校准通过后才算 S4 全部放行。

## 官方基准

- [Isaac Lab 2.3.2 Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Create a manager-based environment](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/tutorials/03_envs/create_manager_base_env.html)
- [ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html)
- [Isaac Lab Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
