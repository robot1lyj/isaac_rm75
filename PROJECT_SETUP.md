# 当前项目稳定配置

本文是场景路径、版本、稳定参数和可复制命令的唯一技术参考。用户阅读路线见
[`docs/core/README.md`](docs/core/README.md)，有效验证见 [`docs/run_log.md`](docs/run_log.md)，
问题记录见 [`docs/problem_log.md`](docs/problem_log.md)。本项目只做虚拟仿真，不提供真机后端。

## 1. 版本与本机基准

| 项目 | 固定值 |
| --- | --- |
| 工作区 | `/storage1t/isaac_sim` |
| GPU | RTX 4060 Ti，8 GB |
| Isaac 镜像 | `fasim-isaac:5.1.0-rm75-lab232` |
| Isaac Sim / Isaac Lab | 5.1.0 / 2.3.2 |
| Mimic / Robomimic | 1.0.16 / 0.4.0 |
| 容器用户 | `ubuntu`，`HOME=/home/ubuntu` |
| 容器项目根 | `/workspace/FaSim-Isaac`，只读挂载 |
| ROS 2 | 容器内 Jazzy，`ROS_LOCALHOST_ONLY=1` |

本机是唯一已验证运行基准。单环境 state-only headless manager 和官方 Mimic 的显存记录只用于
容量参考，不外推 GUI、双 RGB 或并行环境；不擅自重建基础镜像。

## 2. 产品、场景与任务契约

产品是固定 Scout Mini + RM75 七轴机械臂 + OmniPicker + D405 + 原尺寸冰壶。Scout 只作固定
底座；任务只闭合夹爪、接触并稳定保持把手，不驱动 Scout，不推动或抬起冰壶。

```text
源场景：/storage1t/isaac_sim/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
正式运行层：/storage1t/isaac_sim/scenes/rm75_curling_runtime.usda
容器运行层：/workspace/FaSim-Isaac/scenes/rm75_curling_runtime.usda
规划模型：/storage1t/isaac_sim/models/rm75_scout_planning/
```

稳定场景事实：

- root articulation 为 `/World/RM75Mount/RM75/root_joint`，15 DOF；RM75 相对 Scout 沿世界
  `+X` 偏移 `0.05 m`，USD、URDF 和 planning scene 必须一致；
- `work_ready = [-3, 20, 10, 50, -10, 80, 0] deg`，`joint7` 仿真校准值为 `0.115 m`；
- Scout 与 RM75 由 fixed joint 连接，冰壶为独立可动刚体，OmniPicker/D405 不得创建第二个
  articulation root；
- 正式运行层停用已确认阻挡下行的 link4 collider，源 USD 不在运行时回写或覆盖。

生成或恢复 v003 后，用当前版本门禁检查真实 USD：

```bash
cd /storage1t/isaac_sim
python3 scripts/validate_rm75_scout_curling_scene_v003.py \
  outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

## 3. 相机与像素验收

| 相机 | 分辨率 | 契约 |
| --- | --- | --- |
| `scene_camera_global_view` | `720×640` | 固定全局视角，覆盖 Scout、RM75、夹爪、把手和任务区 |
| wrist/D405 | `225×225` | 位于 link7 子树，固定外参，随末端运动，不动态 look-at |

验收必须查看真实 RGB，并用 global view 交叉确认夹爪、黄色把手和任务区域；Prim、位姿或非空
数组不能替代像素证据。截图写入 `outputs/screenshots/`，不进 Git。相机完整路径见
[`v003 相机参考`](docs/reference/rm75_scout_curling_v003_cameras.md)。

## 4. ROS 2 与互斥运行链

普通诊断可以使用 `isaac_vr → Mink/trajectory → /joint_command`；正式采集只允许
`isaac_vr mapper → reset runtime → Isaac Lab 7D action → PhysX`。采集时 Isaac Lab 环境是
唯一 articulation/action/reset/step writer，不能同时启动第二条控制链。

常用话题：`/clock`、`/joint_states`、`/rm75/ee_pose`、`/rm75/gripper_target`、
`/isaac_vr/right_gripper_position`、`/isaac_vr/input_state`、
`/isaac_vr/collection/commit_success` 和 `/isaac_vr/collection/abort`。Mimic 的
action/state/observation/相机在一次同步 `env.step()` 内记录，不通过 DDS 拼接时序。

VR 专用低延迟 profile 位于
`ros2_ws/src/isaac_vr/config/rm75_teleop_control.yaml`；需要调试手感时只修改该 VR profile，
不提高 stiffness 掩盖 mapper 或轨迹延迟。默认 mapper 平移/旋转比例为 `2.0`，目标领先窗口
为 `0.08 m / 0.30 rad`，速度 IK 维护连续 `q_ref` 并同时写 position/velocity target。

## 5. Reset 与 VR 采集语义

正式生产 reset 只读取
`outputs/datasets/rm75_mimic/d2a_reset_scan.json` 中冻结的 9 个 source anchors，区域为
`Δx=[-15,+15] mm、Δy=[-15,0] mm、yaw=0`。reset offset 相对冰壶默认世界位姿表达；manifest
必须保存 demo、reset sample/index/offset、seed 和 HDF5 的一一映射。

真人 Quest 语义：第一次右 Grip 建立当前 EEF 锚并开始 episode；松 Grip 只暂停增量运动并继续
记录同步 hold step；Trigger 控制夹爪；右 A 只有 Recorder export、flush、重开校验完成后才
reset；右 B 放弃 episode 并 reset。每次 reset 后必须先收到新的 Grip release，再 press 才能
动作；断流只 PAUSE 并锁存最后 EEF 目标，不自动 reset。

本机正式采集入口：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_vr_collection.sh --tag quest_<timestamp>
```

产物为 `outputs/datasets/rm75_vr_<tag>.hdf5/.json` 与同名 runtime/mapper 日志。Quest 页面和
WebSocket 默认为 `http://<RM75_QUEST_HOST>:8080`、`ws-direct://<RM75_QUEST_HOST>:8443`；完整
选项以 `./scripts/run_rm75_vr_collection.sh --help` 为准。自动 Recorder/reset 门禁可以验证
接口，但其 `runtime_reset_gate` provenance 不能冒充真人 `vr_teleop` source。

## 6. 两条 source→Mimic 入口

正式主线必须先完成真人 Quest source，再用同一对 HDF5/manifest 进入下游：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_vr_to_mimic.sh \
  --source outputs/datasets/rm75_vr_<tag>.hdf5 \
  --manifest outputs/datasets/rm75_vr_<tag>.json \
  --count 100 --resume
```

该入口在启动 Isaac/Docker 前要求 `stage=vr_teleop_source`、`source_kind=vr_teleop`，然后按
annotation → Mimic 1 → Mimic 10 → Mimic N → replay/video/verify 执行。

scripted 只作无人 smoke、回归和演示辅助路径，来源永远标记 `source_kind=scripted`：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_scripted_to_mimic.sh --tag scripted_<timestamp> --count 100 --resume
```

两条入口共用 `scripts/run_rm75_mimicgen_pipeline.sh`、annotation、官方 DataGenerator、merge、
replay、视频和 batch validator；不完整 artifact pair 会 fail closed，`--resume` 只复用完整
产物，不覆盖或猜测缺失文件。

已有正式产物只做只读复验，不启动生成：

```bash
ACCEPT_EULA=Y RM75_MIMIC_OUTPUT_TAG=d2b \
  ./scripts/run_rm75_mimicgen_pipeline.sh verify-all --resume
ACCEPT_EULA=Y RM75_MIMIC_OUTPUT_TAG=d2c \
  ./scripts/run_rm75_mimicgen_pipeline.sh verify-batch --resume
```

## 7. 最小验证与交付文件

代码/入口静态门禁：

```bash
cd /storage1t/isaac_sim
python3 -m unittest discover -s tests -p 'test_*.py'
bash -n scripts/run_rm75_vr_collection.sh scripts/run_rm75_vr_to_mimic.sh \
  scripts/run_rm75_scripted_to_mimic.sh scripts/run_rm75_mimicgen_pipeline.sh
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
git diff --check
git check-ignore outputs/
```

正式可复用输出只留在本机：v003 USD/资产、D2A manifest/anchors、D2B/D2C final HDF5/manifest/
replay/report、VR 回归 fixture、必要的真实像素证据和视频。输出、`.cache/`、数据集、视频、
截图、日志与权重不得加入 Git。

## 8. Git 与官方依据

唯一远程为 `ssh://git@172.31.10.10:2222/lyj/isaac-sim-rm75.git`，分支 `main`。提交摘要使用
中文，作者固定为 `linyongjia <991348580@qq.com>`，提交后推送 `origin/main`；不强推、不改写
历史，不上传完整 `outputs/`。

- [Isaac Sim 5.1 文档](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/index.html)
- [Isaac Sim 5.1 System Requirements](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Sim 5.1 Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Sim 5.1 Physics Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
