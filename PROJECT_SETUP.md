# 当前项目稳定配置

本文是场景路径、版本、参数和运行命令的唯一技术真相。计划进度见 `docs/core/`，故障和
验证分别见 `docs/problem_log.md`、`docs/run_log.md`。

## 1. 版本与本机基准

| 项目 | 固定值 |
| --- | --- |
| 工作区 | `/storage1t/isaac_sim` |
| GPU | RTX 4060 Ti，8 GB |
| Isaac 镜像 | `fasim-isaac:5.1.0-rm75-lab232` |
| Isaac Sim | 5.1.0（5.1.0-rc.19 构建） |
| Isaac Lab | 2.3.2 |
| Mimic / Robomimic | 1.0.16 / 0.4.0 |
| 容器用户 | `ubuntu`，`HOME=/home/ubuntu` |
| 容器项目根 | `/workspace/FaSim-Isaac`，只读 |
| ROS 2 | 容器内 Jazzy，`ROS_LOCALHOST_ONLY=1` |

当前实测的单环境 state-only headless manager 峰值约 4,617 MiB；同镜像、单环境、state-only
官方 Mimic DataGenerator 的 200 ms `nvidia-smi` 采样峰值为 3,393 MiB / 8,188 MiB，未见
OOM 或 NVRM Xid。该结果不外推本机 GUI + 双 RGB 或并行环境的显存余量。

## 2. 产品和场景

第一阶段产品为固定 Scout Mini + RM75 七轴机械臂 + OmniPicker + D405 + 原尺寸冰壶。
Scout 只作底座，不启用轮驱动；任务只闭合夹爪抓住把手并保持，不推动或抬起冰壶。

源场景与正式运行层：

```text
源场景：/storage1t/isaac_sim/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
运行层：/storage1t/isaac_sim/scenes/rm75_curling_runtime.usda
容器运行层：/workspace/FaSim-Isaac/scenes/rm75_curling_runtime.usda
```

`outputs/` 不进 Git。v003 必须由当前提交的脚本生成；受 Git 管理的运行层引用 v003，停用
错误阻挡下行的 link4 mesh collider，并换成小型 Capsule 代理。生成源场景后执行：

```bash
python3 scripts/validate_rm75_scout_curling_scene_v002.py \
  outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

稳定场景契约：

- root articulation：`/World/RM75Mount/RM75/root_joint`，15 DOF；
- RM75 安装基座相对 Scout 沿世界 `+X` 平移 `0.05 m`；
- `work_ready = [-3, 20, 10, 50, -10, 80, 0] deg`；
- `joint7` 仿真校准值 `0.115 m`；
- Scout 与机械臂由 fixed joint 连接；冰壶与地面是独立物理对象；
- 冰壶是可动刚体，`kinematicEnabled=false`、质量 `19.0 kg`；壶体冰面材料 static/dynamic
  friction 均为 `0.0095`，并非固定或高摩擦物体；
- 把手碰撞材料 static/dynamic friction 为 `0.60/0.45`，四个活动夹指材料为 `0.80/0.60`；
- OmniPicker 与 D405 支架属于末端组件，不能创建第二个 articulation root。
- 采集 runtime 按肩/肘/腕覆盖 stiffness/damping 为 `3000/50`、`2000/35`、`1200/12`，
  PhysX 关节速度上限为 `2.0/2.0/2.5 rad/s`，并保留 USD 的 `10~60 N·m` effort limits；
  源 USD 仍是 `600000/60000`，不要在 GUI 中回写该覆盖值。

规划模型位于 `models/rm75_scout_planning/`。USD、URDF 的
`scout_to_rm75_mount` 和 `planning_scene.json` 必须同步表达 `+0.05 m`；底盘/支架使用
primitive collision，视觉 mesh 不参与 Mink 求解。

## 3. 相机

| 相机 | 分辨率 | 约束 |
| --- | --- | --- |
| 场景相机 | `720×640` | 固定全局视角，覆盖机器人、夹爪、冰壶和任务区 |
| 腕部相机 | `225×225` | 位于 D405 子树，固定外参并随 link7 运动 |

腕部相机禁止运行时按冰壶动态 look-at。相机验收必须同时查看两张真实 RGB，并用全局图
确认腕部画面中的夹爪和冰壶身份；非空数组、Prim 路径和外参矩阵都不是充分证据。截图写入
`outputs/screenshots/`，不进 Git。相机路径与构图契约见
`docs/reference/rm75_scout_curling_v003_cameras.md`。

## 4. ROS 2 与互斥控制链

存在两个互斥模式。普通控制诊断可使用 `isaac_vr → Mink → trajectory → /joint_command`；
采集模式只使用 `isaac_vr mapper → reset runtime → Isaac Lab 7D action → PhysX`。采集时环境
进程独占 articulation，检测到 `/rm75/joint_target`、trajectory 或 `/joint_command` publisher
会立即失败关闭，不能同时运行两条链。

关键观测和事件：

- `/clock`：仿真时间；ROS 节点使用 sim time 时由它驱动。
- `/joint_states`：关节位置/速度/力；控制、IK 和记录器的状态反馈。
- `/rm75/ee_pose`：`base_footprint` 下的末端位姿。
- `/rm75/gripper_target`：夹爪目标。
- `/isaac_vr/right_gripper_position`：采集 runtime 使用的标准 `Float64` 夹爪位置。
- `/isaac_vr/input_state`：会话、帧计数和超时诊断。
- `/isaac_vr/debug/raw_frame`：最新有效 WebSocket 会话的原始 84-byte VRP1 帧，仅用于输入
  录制、抖动诊断和确定性回放，不属于训练 observation。
- `/isaac_vr/collection/commit_success`：右 A 单次成功提交事件。
- `/isaac_vr/collection/abort`：右 B 单次放弃事件。

VR 在线目标走 ROS 2；Mimic 的 action/state/observation/相机必须在一次同步 `env.step()` 内
记录，不通过 DDS 拼时间戳。详细设计见 `docs/architecture/ros2_mimicgen.md`。

VR 使用独立低延迟 profile `ros2_ws/src/isaac_vr/config/rm75_teleop_control.yaml`，不修改
非 VR 控制默认值：mapper 位置/旋转平滑时间常数为 `6/8 ms`，Trigger 小变化最小发送间隔
`30 ms`，target adapter 轨迹时域 `10 ms`；七轴加速度上限为
`[24,24,32,32,32,32,32] rad/s²`，夹爪为 `48 rad/s²`。关节位置、速度限制、`0.20 s`
watchdog、soft-estop 和 PhysX position drive 仍然生效。需要调手感时只改该 profile，不用
提高 stiffness 掩盖上层目标延迟。

## 5. 本机采集入口与可选 WebRTC

正式采集/reset 验收从本机图形桌面终端启动；它自动加载 v003、自动启动 physics timeline，
并在 `work_ready` 边界应用共享 reset profile，不允许手工打开 USD 或点 Play：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_rm75_vr_reset_runtime.sh
```

local 模式复用宿主 `DISPLAY`、Xauthority 和 X socket，不使用 `xhost +`。窗口默认
`1280×720`，可用 `ISAACSIM_GUI_WIDTH/HEIGHT` 修改；这不会改数据相机分辨率。

通用空 Stage 装配/诊断仍保留远程 Streaming Client 选项：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP> \
  ./scripts/run_isaac_gui.sh
```

WebRTC 默认信令端口 `49100`。它和采集 runtime 共用容器名，不能同时运行；本机 4060 Ti
采集默认使用 local。已有同名容器时先检查，不要直接删除。

另开终端启动同容器 ROS 栈：

```bash
cd /storage1t/isaac_sim
./scripts/start_rm75_vr_reset_stack.sh
```

Quest Browser：

```text
页面：http://<HOST_LAN_IP>:8080
WebSocket：ws-direct://<HOST_LAN_IP>:8443
```

项目按参考实现保持 HTTP，不生成 `crt`/`key`。若 WebXR 需要安全上下文，只对该精确 HTTP
origin 配置 Quest 浏览器可信例外。

## 6. VR 与采集语义

- 第一次右 Grip：当前 EEF 与手柄建立锚点并开始 episode。
- 松 Grip：清锚、停止增量运动；不 reset、不结束 episode，Recorder 继续写同步 hold step。
- Trigger：开合 OmniPicker。
- 坐标：进入 VR 时面对机器人 `+X`；向前/向右/向上分别映射为机器人
  `+X/-Y/+Z`。退出再进入 VR 会重新标定 yaw。
- 超时/未连接：锁存最后末端目标并进入 PAUSED，不 reset；不用测量值连续反写目标。七轴
  速度 IK 维护连续 `q_ref`，冗余自由度通过真实 Jacobian 零空间趋向 `work_ready`，不能用
  相对零动作代替持位。
- 响应：mapper 平移/旋转 scale 均为 `2.0`，正常帧不做 EMA；每次 Grip 以实测 EEF 重锚，
  目标领先窗口为 `0.08 m / 0.30 rad`。窗口随 EEF 移动，不是固定工作球；超出物理跟随能力
  的增量不会积累成远端不可达目标。为防长期下压穿过冰面，仅保留任务地面净空下限
  `EEF z >= -0.055 m`（`base_footprint`），它不是球形工作区。
- 回放与 live 输入都不主动降速；完整状态诊断为 5 Hz，避免 GPU 逐项读回拖慢每步控制。
  当前正式回放门禁取已录轨迹前 50 s，后段极端下压不纳入。
- 右 A：人工确认成功；Recorder export、flush、重开校验通过后自动 reset。
- 右 B：丢弃当前 episode 并 reset。
- 每次 reset：清除 mapper 锚点并锁住动作；只有收到 reset 之后的新 Grip 松开帧，再重新
  按下 Grip，才允许机械臂和夹爪继续动作。
- 同一步 A/B 冲突：B 优先；连接超时 `0.25 s` 后旧目标不得重放，也不得自动 reset。
- 采集 runtime 已关闭 `time_out` 和石体掉落自动 termination，没有 READY 或 episode
  时限。B 丢弃并 reset；A 只在已有采样的 RECORDING/PAUSED episode 中导出。

动作是 `base_footprint` 下的相对末端 6D + 1D gripper；60 Hz action 与 60 Hz PhysX
逐步对应。速度 IK 有内部参考状态，不能事后丢掉两个控制步伪装成 20 Hz。正式 HDF5 由
RecorderManager 写入，具体字段见
`docs/core/04_mimic_pipeline.md`；VR episode/HDF5 细节见 `docs/core/02_vr_collection.md`。

## 7. 测试命令

仓库静态与单元门禁：

```bash
cd /storage1t/isaac_sim
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
python3 -m unittest discover -s tests -p 'test_*.py'
git diff --check
```

manager runtime 使用镜像内入口；运行前确认 v003 已生成：

```bash
docker run --rm --gpus all --network host --user ubuntu \
  -e HOME=/home/ubuntu -e ACCEPT_EULA=Y \
  -v /storage1t/isaac_sim/outputs/gui_assembly:/workspace/FaSim-Isaac/outputs/gui_assembly:ro \
  --entrypoint /isaac-sim/python.sh \
  fasim-isaac:5.1.0-rm75-lab232 \
  /opt/rm75/scripts/test_rm75_curling_manager_env.py \
  --scene /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd \
  --resets 100 --steps 2
```

采集入口的自动加载/自动 Play、单写入者、ROS B reset 和 Grip 重武装门禁（legacy full audit）：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless RM75_AUTO_RESET_COUNT=10 \
  ./scripts/run_rm75_vr_reset_runtime.sh
```

放行标志是 `RM75_VR_RESET_RUNTIME_OK`；当前基线为 10 个 B reset、累计 11 次 reset audit，
EEF、冰壶和 15 个关节的最大误差均为 0；另包含下行后 35 s 仿真保持且不自动 reset。

D1 统一 reset profile 的 9 点 headless 门禁（初始 reset 加 8 个 synthetic B）使用
`reachable_xy`；`RM75_RESET_ONLY=1` 只验证 reset 边界、实际 stone/handle pose、机器人保持、
单 writer、A/B 和 Grip 重武装，不混入 legacy 下行响应审计：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless \
  RM75_RESET_MODE=reachable_xy RM75_RESET_SEED=20260826 RM75_RESET_ONLY=1 \
  RM75_AUTO_RESET_COUNT=8 \
  RM75_PRODUCTION_MANIFEST_HOST=outputs/datasets/rm75_mimic/d2a_reset_scan.json \
  RM75_RESET_MANIFEST_HOST=outputs/datasets/rm75_vr_reset_d1_<timestamp>.json \
  ./scripts/run_rm75_vr_reset_runtime.sh
```

`RM75_AUTO_RESET_COUNT` 表示 synthetic B 次数，因此上述命令产生 9 个 reset sample；每次
成功或放弃都会推进 sampler。production 模式从 D2A manifest 的冻结 `source_anchor_offsets`
读取同一组 9 个 source anchors，并在输出 manifest 中记录 `production_manifest`、region 和
`reset_profile_source`；`RM75_RESET_MODE=fixed` 保留固定零偏移兼容回归。所有 runtime manifest
必须写到 `outputs/` 下的新 JSON，不能覆盖已有结果。

D2A 可达区域扫描使用同一 reset profile；每个候选点启动一个独立 Isaac Sim 进程，运行一次正式
脚本抓取并保存请求/实际 reset pose、settle 后把手 pose、双指接触、formal success、失败原因和
运行时长。该门禁先扫描 `±30 mm` 的 5×5 网格；无合格连续矩形时只允许自动再扫一次 `±15 mm`
半包络：

```bash
ACCEPT_EULA=Y PRIVACY_CONSENT=Y \
  python3 scripts/scan_rm75_reset_region.py --seed 20260831
```

中断后使用 `--resume`；清单固定写入
`outputs/datasets/rm75_mimic/d2a_reset_scan.json`，逐点 source 产物写入同目录。当前 seed
`20260831` 的两轮结果为 `14/25`、`15/25`。D2A-F 已通过 `--select-only` 从现有 manifest
按连续网格矩形内成功率 `>=8/9` 重算，未重跑 50 个 Isaac 点；唯一 production region 为
`Δx=[-15,+15] mm、Δy=[-15,0] mm`，区域成功 `14/15`，boundary-covering source anchors
为 `9/9`。后续 D2B 才可启动 Mimic source/target，脚本数据仍必须标记 `source_kind=scripted`。

冻结器修正的最小重算命令（只读 50 点证据并更新冻结元数据，不启动 Isaac Sim）：

```bash
python3 scripts/scan_rm75_reset_region.py \
  --select-only --manifest-file outputs/datasets/rm75_mimic/d2a_reset_scan.json
```

D2B 当前 scripted fallback 使用已冻结的 production region 完成 source→annotation→Mimic
1→10；它是多位置工程验证，不是 `vr_teleop` 数据采集：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y PRIVACY_CONSENT=Y
export RM75_MIMIC_OUTPUT_TAG=d2b
export RM75_MIMIC_TARGET_SEED=30260830
./scripts/run_rm75_mimicgen_pipeline.sh all --resume
```

该命令固定使用 D2A 的 `[-15,+15] mm × [-15,0] mm` region 和 `9/9` source anchors；source
与 annotation 各为 10 条成功，Mimic-one 为 `1` 条（`2` 次尝试、`1` 次失败），Mimic-ten 为
`10` 条（`24` 次尝试、`14` 次失败），10 个 target XY 均为连续采样且互不相同。生成回放从
各自 reset 重新执行并要求 formal physical success；generated replay 的 stateful IK 状态不
要求逐元素复现，因此入口使用显式 `--physical-success-only`，source replay 仍为严格状态/速度
门禁。`all --resume` 最后执行 host `verify-all`，不覆盖已有产物。

主要 D2B 产物（均在 `outputs/`，不进 Git）：

```text
outputs/datasets/rm75_mimic/pipeline_source_one_d2b.hdf5(.json/.replay.json)
outputs/datasets/rm75_mimic/pipeline_source_ten_d2b.hdf5(.json/.replay.json)
outputs/datasets/rm75_mimic/pipeline_annotated_ten_d2b.hdf5(.json)
outputs/datasets/rm75_mimic/pipeline_generated_one_d2b.hdf5(.json/.replay.json)
outputs/datasets/rm75_mimic/pipeline_generated_ten_d2b.hdf5(.json/.replay.json)
```

`pipeline_generated_one_d2b.replay.json` 负责已通过的 scene/global/wrist 真实像素门禁；D2C
再对两个不同 target 录制视频。D2B 全部仍标记 `source_kind=scripted`，不能写成 VR source 或 L2。

Recorder A/B 与正式 HDF5 重开门禁：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless RM75_AUTO_RECORD_STEPS=9 \
  ./scripts/run_rm75_vr_reset_runtime.sh
```

放行标志是 `RM75_COLLECTION_RUNTIME_OK`：9 个 60 Hz 控制步必须写成 9 个 sample，并包含
同步的 `(9,4,4)` absolute `target_eef_pose` stream；A 导出成功且重开校验通过，随后 B 放弃的
第二个 episode 不得增加 demo。正式文件默认写到
`outputs/datasets/rm75_curling_state_<timestamp>.hdf5`；可用 `RM75_DATASET_HOST` 指定
`outputs/` 下尚不存在的新文件，绝不覆盖旧数据集。

确定性回放刚生成的数据集：

```bash
ACCEPT_EULA=Y ./scripts/replay_rm75_collection.sh \
  outputs/datasets/<file>.hdf5
```

放行标志是 `RM75_COLLECTION_REPLAY_OK`；逐步 pose/position 最大误差阈值 `0.01`，速度状态
阈值 `0.02`。回放会恢复自定义速度 IK 的内部 controller state，不只恢复 PhysX scene。

local runtime 运行后，可在同一容器用真实 ROS 话题验证 15 cm 下行、断流保持和重复 B：

```bash
docker exec rm75-isaac-sim bash -lc \
  'source /opt/ros/jazzy/setup.bash && ROS_LOCALHOST_ONLY=1 python3 \
  /workspace/FaSim-Isaac/scripts/test_rm75_vr_live_ros.py --down-m 0.15 --drive-s 5.0'
```

Quest 输入抖动使用原始信号录制/分析/回放，不先改关节刚度：

```bash
./scripts/run_vr_signal_tool.sh record \
  --output outputs/vr_signals/quest_shake_001.jsonl --duration 20
./scripts/run_vr_signal_tool.sh analyze \
  --input outputs/vr_signals/quest_shake_001.jsonl
./scripts/run_vr_signal_tool.sh replay \
  --input outputs/vr_signals/quest_shake_001.jsonl
```

回放默认清除 A/B，避免误提交或 reset；只有显式加 `--include-buttons` 才回放按钮。回放连接
会成为最新控制会话，完成后需要在 Quest 页面刷新或重连，才能重新取得控制权。录制文件在
`outputs/vr_signals/`，不进 Git。新录制会同时保存 mapped pose 与每步 EEF；`analyze` 的
`follow_latency.best_lag_ms` 和 `window_lag_p50/p95_ms` 是时延门禁。旧文件没有这两路轨迹
时明确返回 0 个样本，不能用 5 Hz status 代替。

VR runtime 直接使用速度 IK，不提供 position/velocity 模式开关。目标 twist 的线/角速度
上限为 `0.50 m/s / 1.6 rad/s`，position-priority damping 为 `0.02`，七轴 `qdot` 限速
`1.5 rad/s`；腕部 `q_ref-q_measured` 最大领先误差为 `0.0055 rad`，每步积分 `q_ref` 并
同时写 position 与 velocity target。姿态任务在位置落后时仍保留部分响应，但会随完整
Jacobian 接近奇异位或任一关节靠近软限位而连续退让；DLS 每步返回有限近似解，不把退让
误报成“本帧没有 IK 解”。旧的
`12 mm/0.08 rad` 位置 IK 步裁剪已由既有 `0.08 m/0.30 rad` 目标领先边界取代。GUI 每 4 个
physics step 渲染一次；保持 USD 力矩上限和正常分组 drive gains，不使用会持续触发力矩
上限的 `600000/50000` 高增益。回退只通过 Git，以 `f732842` 为改造前基线。

单进程 ROS Bridge → PhysX 执行端门禁（脚本会在需要时用 Isaac 内置 Jazzy 环境自重启；
不要手工 source 系统 `/opt/ros/jazzy`）：

```bash
docker run --rm --gpus all --network host --ipc host --user ubuntu \
  -e HOME=/home/ubuntu -e ACCEPT_EULA=Y -e ROS_LOCALHOST_ONLY=1 \
  -v /storage1t/isaac_sim:/workspace/FaSim-Isaac:ro \
  --entrypoint /isaac-sim/python.sh \
  fasim-isaac:5.1.0-rm75-lab232 \
  /workspace/FaSim-Isaac/scripts/test_rm75_target_pipeline_v002.py \
  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

进入测试阶段后按 `docs/core/02_vr_collection.md` 逐项记录：本机 GUI、ROS 话题、Grip
锚定、Trigger、A/B、断流、真实 RGB、显存峰值和控制周期。任何一级 OOM 或黑屏都停止
叠加功能并写 `docs/problem_log.md`。

## 8. 一键入口与底层 MimicGen 诊断

首选编号文档和一键入口，不要在正式路线中手工拼接多个底层阶段：

```bash
# 真人 Quest：采集一条可交接的 vr_teleop source
./scripts/run_rm75_vr_collection.sh --tag quest_<timestamp>

# 真人 VR source → annotation → Mimic → replay/verify
./scripts/run_rm75_vr_to_mimic.sh \
  --source outputs/datasets/<vr_source>.hdf5 \
  --manifest outputs/datasets/<vr_source>.json \
  --count 10 --tag vr_<timestamp> --resume

# scripted fallback：不需要真人 Quest，source_kind 固定为 scripted
./scripts/run_rm75_scripted_to_mimic.sh --tag scripted_<timestamp> --count 100 --resume
```

正式流程、产物和门禁见 `docs/core/02_vr_collection.md`、`03_scripted_collection.md`、
`04_mimic_pipeline.md`、`05_validation_delivery.md`。下方保留底层命令，仅用于已有 smoke
产物的诊断复验，不改变正式入口或把 scripted 数据伪装成 VR source。

在真人 Quest 复验不可用期间，S5A 使用仿真内实际把手位姿生成脚本源示教；数据明确标记
`source_kind=scripted`，不等同于真人示教。`s5c` 已证明工程链路能运行，但 2026-08-31
审计确认其十条生成数据使用同一 reset 且只有 3 个唯一 action payload，因此以下命令只复现
smoke 基线，不能作为 Mimic 数据增强有效性验收：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export RM75_MIMIC_OUTPUT_TAG=s5c
./scripts/run_rm75_mimicgen_pipeline.sh source-one
./scripts/run_rm75_mimicgen_pipeline.sh source-ten
./scripts/run_rm75_mimicgen_pipeline.sh annotate
./scripts/run_rm75_mimicgen_pipeline.sh mimic-one
./scripts/run_rm75_mimicgen_pipeline.sh mimic-ten
./scripts/run_rm75_mimicgen_pipeline.sh verify-all
```

已有完整产物时必须显式加 `--resume`。入口固定使用本机 RTX 4060 Ti、
`fasim-isaac:5.1.0-rm75-lab232`、ubuntu、只读项目挂载和独立可写 `outputs/.cache`；十条
source、annotation、Mimic generation 和 replay 均逐 demo 独立启动 Isaac Sim 进程，再只复制
已验证 HDF5 group 合并，避免本场景 PhysX 接触历史跨 demo 污染。最终 tag `s5c` 产物为：

```text
outputs/datasets/rm75_mimic/pipeline_source_one_s5c.hdf5(.json/.replay.json)
outputs/datasets/rm75_mimic/pipeline_source_ten_s5c.hdf5(.json/.replay.json)
outputs/datasets/rm75_mimic/pipeline_annotated_ten_s5c.hdf5(.json)
outputs/datasets/rm75_mimic/pipeline_generated_one_s5c.hdf5(.json/.replay.json)
outputs/datasets/rm75_mimic/pipeline_generated_ten_s5c.hdf5(.json/.replay.json)
```

主验证入口为 `python3 scripts/validate_rm75_mimic_pipeline.py --stage all ...`，并由上述
`verify-all` 检查 HDF5 重开、canonical datagen fields、官方 API provenance、冻结 region、
source anchor、连续 target 覆盖、逐 demo replay 和对应误差/physical-success 门槛。D2B 已通过
10 个不同 target XY；generated-one 的真实 scene/global/wrist 像素负责单条视觉证据，D2C 再补
两个不同 target 的视频。该路径仍是 scripted fallback，不能替代 VR source。

`replay_rm75_mimic_dataset.py` 支持对单条回放附加：

```text
--demo-name demo_0 --video-file <outputs/...mp4> --video-camera scene --video-fps 10
```

视频模式把原有 simulation step 同拍渲染，不增加物理 step，输出报告继续包含 formal success
和逐步状态/速度误差。2026-08-31 的 source/generated H.264 复核视频位于
`outputs/videos/rm75_mimic/`；这些可再生产物不进 Git。

## 9. Git 与产物

唯一远程：

```text
origin = ssh://git@172.31.10.10:2222/lyj/isaac-sim-rm75.git
branch = main
```

提交后 push `origin/main`。代码同步只通过 Git；`outputs/`、`.cache/`、数据集、截图和权重
不得提交。提交作者固定为 `linyongjia <991348580@qq.com>`。

## 10. 官方依据

- [Isaac Sim 5.1 文档](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/index.html)
- [System Requirements](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)
- [ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 annotate_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/imitation_learning/isaaclab_mimic/annotate_demos.py)
- [Isaac Lab 2.3.2 generate_dataset.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/imitation_learning/isaaclab_mimic/generate_dataset.py)
- [Isaac Lab 2.3.2 replay_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/tools/replay_demos.py)
- [Isaac Sim 5.1.0 Articulation Controller](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html)
