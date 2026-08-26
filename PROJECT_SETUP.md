# 固定 Scout Mini + RM75 + OmniPicker 冰壶仿真项目

当前项目默认在核心开发服务器复用 `fasim-isaac:5.1.0` 镜像，不重建 Isaac Sim 基础镜像。
RM75 Mink 的派生镜像定义在 `docker/Dockerfile.fasim-isaac-rm75`，标签固定为
`fasim-isaac:5.1.0-rm75`，只有显式构建并完成门禁后才切换运行入口。基础镜像内
`/isaac-sim/VERSION` 为 `5.1.0-rc.19+release.26219.9c81211b.gl`，Python 为
3.11.13，并包含 Humble/Jazzy bridge、`isaacsim.ros2.bridge` 和
`isaacsim.ros2.urdf`。内置 Humble/Jazzy `rclpy` 和常用消息实测可创建节点并发布消息，
第一阶段用单个 FASIM 容器完成 ROS 2 模型导入和控制；镜像不含 `ros2` CLI、
`robot_state_publisher`、`xacro`、RViz2 或 MoveIt 2。宿主机 Ubuntu 20.04 只有
ROS 1 Noetic，不作为 ROS 2 运行环境。ROS 2-first 重建路线见
`docs/reference/isaac_sim_5_1_ros2_first.md`。

2026-08-26 当前交付先以本机 RTX 4060 Ti 为基准。本机
`fasim-isaac:5.1.0-rm75-lab232` 固定 Isaac Lab v2.3.2、Mimic 1.0.16 和
Robomimic 0.4.0；镜像内安装版本已通过 v003 manager 100 reset + 2 step，采样显存峰值
约 4,617 MiB。该结论只覆盖单环境 state-only headless。派生标签未部署到 4090；服务器
默认运行镜像仍是 `fasim-isaac:5.1.0`。

## 4090 远端部署

项目核心开发服务器为 `manba@172.31.7.235`（Ubuntu 22.04.5、RTX 4090 D
49,140 MiB、91 GiB 内存）。Docker 29.5.2、NVIDIA Container Toolkit 1.19.1
和 `fasim-isaac:5.1.0` 已就绪；容器内 GPU smoke test 通过。服务器唯一代码根为
`/home/manba/lyj`，当前项目同步在 `/home/manba/lyj/isaac_sim`；不得在其他目录
初始化或复制代码仓库。`outputs/` 和 `.cache/` 不随代码同步。

本机 SSH 别名为 `isaac4090-manba`，私钥保存在
`/home/lyj/.ssh/isaacsim_4090_manba_ed25519`（服务器仅保存公钥）；代码只通过唯一
Git 远程同步，不用 SCP、rsync 或手工覆盖仓库文件。
NoMachine 9.8.2 已启用并监听 TCP 4000，SSH 监听 TCP 22；服务器图形目标和显示
管理器为 active。远端 NVIDIA 文档可访问，但 Docker Registry HTTPS 请求超时，
大型镜像和依赖优先在本机下载、校验后经 SSH 传输；不要把凭据写入仓库。

## 当前重启入口（唯一有效路线）

当前只维护冰壶任务，不保留旧水果抓放入口。先建立稳定 RM75 + OmniPicker
ROS 2 description，用镜像内嵌 `rclpy` parameter node 提供 `robot_description`，
再用 `isaacsim.ros2.urdf` 导入分层 USD，最后用 ROS 2 topic/service 控制和录制。
最终目标是 robomimic/MimicGen 环境接口和自动生成数据集，阶段门禁写在
`docs/architecture/ros2_mimicgen.md`。

当前第一阶段只把 Scout Mini 当作固定底座：不启用轮驱动、`cmd_vel`、底盘 articulation
 或 ROS 2 底盘运动。先完成底盘接地/碰撞、RM75、夹爪和腕部相机的稳定装配；底盘运动
 控制留到后续阶段单独设计和验收。

### 第一版总体规划模型（2026-08-20）

为让 Mink 知道小车高度并避开小车/支架，项目新增轻量规划资产：

```text
models/rm75_scout_planning/rm75_scout_planning.urdf
models/rm75_scout_planning/planning_scene.json
```

它不是完整 USD 的替代品，而是 `base_footprint → Scout → RM75 → 夹爪/相机` 的固定
运动学链和 primitive collision 场景。当前从 v002 USD 计算的稳定标定事实为：

- Scout base frame 高度：`0.181030472 m`；
- RM75 安装面高度：`0.250238710 m`；
- RM75 相对 Scout base frame：`0.069208238 m`；
- RM75 安装基座相对 Scout 沿世界 `+X`：`0.05 m`；
- RM75 `link7 → OmniPicker gripper_base`：`0.0735 m`；
- 当前 USD `joint7` 原点：`0.115 m`；RealMan 官方 Xacro 默认 Link7：`0.144 m`。

最后一项差异说明规划 URDF 仍需针对当前仿真 USD 完成坐标标定；项目不再以真机
URDF 一致性作为门禁。静态门禁：

```bash
python3 scripts/validate_rm75_scout_planning.py
```

总体规划模型、ROS 2 control 和仿真 USD 的分工及后续阶段见
`docs/decisions/2026-08-20-rm75-decoupled-control.md`。

ROS 2 control 阶段的第一层已经有一个不依赖 ROS/Isaac 的控制核心：
`control/rm75_controller_core.py`。它负责命名关节目标、限位钳制、速度/加速度斜率、
首次状态初始化、watchdog 和 soft-estop；`tests/test_rm75_controller_core.py` 是其宿主机
单元测试。它不是 PID，也不直接写 USD，后续只由 ROS 2 controller wrapper 和 Isaac
仿真适配器调用。

当前 FASIM 兼容适配器为 `control/rm75_controller_node.py`：临时使用
`sensor_msgs/msg/JointState` 接收 `/rm75/joint_target`，向 v002 发布 `/joint_command`，
并提供 `/rm75/controller/estop`。这只是验证控制语义和 Isaac topic 边界的桥接节点；
正式版本仍要替换为 `ros2_control` `ControllerInterface` + `SystemInterface`，不把该
节点当作最终 controller_manager 插件。

阶段 E 兼容轨迹后端为 `control/rm75_trajectory_backend_node.py`：它接收正式目标适配器
输出的 `/rm75_joint_trajectory_controller/joint_trajectory`（标准
`trajectory_msgs/msg/JointTrajectory`），在 ROS 2 侧做短时插值、超时保持，再唯一发布
Isaac `/joint_command`。它已经在 4090 的 v002 场景完成 joint1/夹爪 live 门禁，但仍是
过渡层；正式 `ros2_control/controller_manager` 和 `joint_trajectory_controller` 尚未
安装到 FASIM 镜像。

独占 headless 联调命令（必须先停止 WebRTC GUI，使用唯一 Isaac 进程）如下：

```bash
ROS_DISTRO=jazzy RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
PYTHONPATH=/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/rclpy:$PYTHONPATH \
LD_LIBRARY_PATH=/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/lib:$LD_LIBRARY_PATH \
/isaac-sim/python.sh scripts/test_rm75_target_pipeline_v002.py
```

容器命令还必须指定 `--entrypoint /isaac-sim/python.sh`；`Play` 后测试等待 PhysX
附着，再用共享 ROS 2 executor 驱动 backend 和测试节点。当前最终镜像为
`fasim-isaac:5.1.0-rm75`（4090 SHA-256 见 `docs/run_log.md`）。

### VR 输入层（阶段 D）

`ros2_ws/src/isaac_vr/` 是当前 RM75 单臂 Quest/WebXR 入口。它保留 OpenArm 的
HTTP `:8080`、直接 WebSocket `:8443`、84 字节 VRP1、最新帧和增量 mapper，并在原
预留字节加入右 A/B 按下沿。RM75 节点发布 `/isaac_vr/right_mapper_pose`、
`/rm75/gripper_target`、A 成功提交 `/isaac_vr/collection/commit_success` 和 B 放弃
`/isaac_vr/collection/abort`。右手 grip 首次按下时
使用 `/rm75/ee_pose` 建锚；Mink 从 `/joint_states` 和同步规划 URDF 做 FK 并发布该位姿。
Mink 消费 mapper pose 后输出 `/rm75/joint_target`，再由 mux 合并夹爪目标。VR 和 Mink
都不写 `/joint_command`，断流或松手会清锚。

派生 Dockerfile 已改为 Jazzy 多阶段构建，并把完整 overlay 装入唯一 FASIM 容器；
本机 `fasim-isaac:5.1.0-rm75-lab232` 已通过 overlay、Mink 与 Isaac Lab 空场景门禁；
4090 恢复后仍须通过 Git 同步代码、在服务器重建并完成 Quest/PhysX/真实像素门禁。统一入口是
`scripts/start_isaac_vr_stack.sh`，详情见 `docs/core/03_vr_teleop_readiness.md`。

### Mimic 环境层（S3 + S4 manager bootstrap）

Isaac Lab 2.3.2 的任务壳位于 `source/rm75_curling_mimic/`，环境 ID 固定为
`Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0`。当前已实现 7 维 IK-relative action、
官方 Mimic 六方法适配、连续 10 个 action step 的抓持质量指标、同步 lifecycle、A/B 人工
episode 状态机和 HDF5 shape/attributes 契约；派生 Dockerfile 会安装这个轻量包。本机 v003 已通过 100 次
同 seed direct-PhysX reset 和 `20 Hz action / 60 Hz physics` 前置门禁。Gym task、
manager-based scene、relative D-IK + binary gripper、reset、timeout、EEF/把手 observation、
冰壶掉落 termination 和双指 Stone-filtered ContactSensor 已接通；本机 GPU 已实际完成
task 实例化、100 次同 seed reset 和 2 次 step，并读取到两个 `(1, 1, 1, 3)` 接触张量。S4 仍需补
底盘/地面禁止碰撞传感器、真实抓持阈值/连续 10 步校准、RecorderManager adapter 和回放，
不能把当前 bootstrap 宣称成可录制环境。
详细字段和门禁见 `source/rm75_curling_mimic/README.md` 与
`docs/core/06_collection_state_and_dataset.md`。

单进程 Isaac+rclpy 闭环门禁为 `scripts/test_rm75_controller_v002.py`。它必须在
`ROS_DISTRO=jazzy` 和 FASIM Jazzy bridge 环境中运行；该测试将 `/rm75/joint_target`
送进控制桥，确认 v002 `/joint_command` → PhysX → `/joint_states` 能驱动 `joint1` 和
`gripper_joint`，不再把直接发布 `/joint_command` 的旧 smoke 当作控制器验收。

## 已选资产

- RM75：`robots/manipulators/Realman_RM75/Realman_RM75.usd`
- OmniPicker：`robots/grippers/OmniPicker/OmniPicker.usd`
- 组合机器人：`assets/rm75_omnipicker.usda`
- 当前任务输出：`outputs/gui_assembly/RM75_scout_curling_scene_v003.usd`
- 冰壶输入：`outputs/gui_assembly/curling_stone.usd`

`assets/rm75_omnipicker.usda` 只作为不含任务道具的机器人装配参考。当前任务场景由
v003 构建器在 v002 物理与 ROS 2 契约之上补充工作准备位和双相机；相机、法兰和夹爪
仍不得串成新的运动链。

## GUI 空 Stage 启动（当前建模入口）

先阅读并接受 NVIDIA Isaac Sim EULA，然后启动不加载任何场景的 GUI：

```bash
export ACCEPT_EULA=Y
export ISAACSIM_HOST=172.31.7.235
export ISAACSIM_LIVESTREAM_PORT=49100
./scripts/run_isaac_gui.sh
```

该脚本使用 `fasim-isaac:5.1.0` 的 WebRTC streaming 入口，项目挂载为只读，
仅 `outputs/gui_assembly/` 可写。进入 GUI 后从 `File > New Stage` 开始，
只 Reference RM75 和 OmniPicker；D405 外观来自 RM75 内部隐藏的
`link7/ee/ee_fb_405` 分支，先把普通 `link7/visuals` 隐藏再把该完整分支设为
`inherited`。不要另外 Reference `components/fb_d405/ee_fb.usd`、
`components/fb_d405/camera_stand_d405.usd` 或 `robots/sensors/d405.usd`，否则会
重复加载法兰、支架或 D405 外观；`robots/sensors/d405.usd` 也不是可发布图像的
USD `Camera`。不得从历史任务场景开始。
Mac/Windows/Linux 客户端填写 `172.31.7.235` 连接；服务器需监听 WebRTC 信令 TCP
`49100` 和媒体 UDP `47998`。等待日志出现 `Isaac Sim Full Streaming App is loaded.`
后再连接客户端；NoMachine TCP `4000` 只用于维护服务器桌面和终端。
组合 USD 在 GUI 中保存到：

```text
/workspace/FaSim-Isaac/outputs/gui_assembly/
```

对应宿主机目录为 `outputs/gui_assembly/`。

从空 Stage 导入、隐藏/显示末端分支、Robot Assembler 字段和保存路径的逐点击手册
见 [`docs/tutorials/rm75_omnipicker_gui_assembly.md`](docs/tutorials/rm75_omnipicker_gui_assembly.md)。

GUI 启动不自动加载任何历史任务场景。

## 当前腕部相机与 Physics Scene 基线（2026-08-14）

已在 4090 容器中从 `outputs/gui_assembly/Realman_RM75.usd` 生成只写输出副本：

```text
/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd
```

该文件保留 Default Prim `/Realman_RM75`，新增且仅新增一套基础物理/传感器基线：

- Physics Scene：`/physicsScene`；重力方向 `(0,0,-1)`、大小 `9.81 m/s²`、
  `physxScene:timeStepsPerSecond=60`、场景级 `physxScene:enableCCD=true`。
- 腕部相机：
  `/Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_camera`；
  局部平移 `(0.001,0,0)`，四元数 `(w=0,x=0.70710677,y=0,z=-0.70710677)`，
  焦距 `11 mm`、水平孔径 `20.955 mm`、裁剪范围 `0.01–10 m`。
- 该 USD `Camera` 只负责仿真成像；ROS 2 Render Product、`ROS 2 Camera Helper`、
  图像话题和 `camera_info` 尚未接入，下一阶段按 NVIDIA 5.1.0 ROS 2 Cameras
  教程配置。

可复现入口为 `scripts/prepare_rm75_camera_physics.py`。源 USD 不覆盖；如输出文件已
被 GUI 打开，先关闭它再使用 `--overwrite`。生成后必须在 GUI 中通过真实渲染像素确认
支架、夹爪和操作区，并用全局视角交叉检查，不能只凭 Prim 层级或数值结论验收。

## 最新 GUI USD 审计（2026-08-20）

当前要继续建模的最新 RM75 文件是：

```text
容器：/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd
服务器：/home/manba/lyj/isaac_sim/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd
```

它比 `Realman_RM75.usd` 更新，并且根层选择了
`EE=OmniPicker_physics_ready`；因此**已经带有 OmniPicker 夹爪变体**，打开它后不要
再次 Add Reference `OmniPicker_physics_ready.usd`，否则会出现两套夹爪。最终的 Scout
Mini 总装文件尚未生成，下一次必须先 `File > Save As...` 成新的输出文件，再添加底盘。

最新文件的相机 Prim 实际路径为：

```text
/Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera
```

静态层检查确认它有一个 `Camera` 和一个 `/physicsScene`，但当前 Camera 子 Prim 的
局部平移约为 `(288.31, -5.09, -3.89)`，且该文件尚未有 ROS 2 Camera Helper；这只能
标记为“结构已存在”，不能代替 GUI 的真实渲染像素验收。ROS 2 关节图中已 authored
`ROS2PublishJointState`（字段 `/joint_states`）、`ROS2SubscribeJointState`（字段
`/joint_command`，目标 `/Realman_RM75/root_joint`）和 Clock 节点；尚未完成播放状态
下的外部 ROS 2 发布/回读验收。

## Scout Mini 纯底盘资产（历史提取源，2026-08-14）

纯底盘最初从 [Donok53/isaac-sim_scout-mini](https://github.com/Donok53/isaac-sim_scout-mini)
`master@89da5fdec8b871a21038b3ac37be1260548ae3ff` 提取。完整源场景会解析 Isaac Sim 4.5
的 Warehouse、RealSense 和 Ouster 资产，实测会造成高 CPU/RSS 和 WebRTC 长时间无
画面，因此只保留自包含的 canonical 底盘：

```text
服务器：/home/manba/lyj/isaac_sim/outputs/gui_assembly/scout_mini_chassis_only.usd
容器：  /workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd
```

该文件的 Default Prim 为 `/ScoutMiniChassis`，只有 1 个 `/physicsScene`、8 个刚体和
7 个碰撞体，没有 `/Warehouse`、`/ActionGraph`、Camera、IMU 或外部资产依赖；文件仍约
16.8 MB，因为底盘网格本身被保留。该二进制必须用 `fasim-isaac:5.1.0` 容器内的
USD 0.24.5 生成；当前 canonical SHA-256 为
`654d632157455f6217fe7e23172f83df914a684bb4f2b75faba255e8c2fdc938`。生成脚本是
`scripts/extract_scout_chassis.py`。2026-08-25 清理 output 时，源仓库、完整
`scout_mini.usd` 和中间 wrapper 已移入系统回收站；它们不是 v003 的运行依赖，不再
保留或 Add Reference 到总装 Stage。

## 固定底盘 + RM75 + 原尺寸冰壶总装 v001（2026-08-20）

这是第一阶段组合层的历史契约；v001 产物已在 2026-08-25 output 清理中移入回收站，
当前不再打开或运行。源 USD 均保持不变：

```text
服务器：/home/manba/lyj/isaac_sim/outputs/gui_assembly/RM75_scout_curling_scene_v001.usd
容器：  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v001.usd
本机：  outputs/gui_assembly/RM75_scout_curling_scene_v001.usd
```

组合层的固定安装关系如下：

- `/World/ScoutMiniMount/ScoutMini` Reference 纯底盘；外层平移
  `Z=-0.410781698 m`，使四个轮子的最低点落在世界 `Z=0`。底盘的 8 个动态刚体均
  authored `physics:kinematicEnabled=true`，第一阶段不启用轮驱动、`cmd_vel` 或底盘
  articulation 控制。
- `/World/RM75Mount/RM75` Reference
  `Realman_RM75_camera_physics_ready.usd`，其 `EE=OmniPicker_physics_ready` 变体和
  D405 腕部相机一起保留。安装平移为 `Z=0.250238714 m`，RM75 `base_link` 底面与
  Scout `base_link` 顶面重合；`/World/RM75ScoutFixedJoint` 将两个 `base_link` 固定。
- `/World/CurlingStonePlacement` 的自身平移为 `(0.55, 0, 0)`；子 Reference
  `/World/CurlingStonePlacement/Stone` 保持原文件 `scale=1.0`，局部 `Z=0.057500001 m`
  用于让主体底部贴合世界 `Z=0`。原始 `19 kg`、直径 `0.29 m` 和原冰面摩擦先保留，
  尚未声明为适合 OmniPicker 抓取的最终物理参数。
- `/World/GroundPlane` 是世界 `Z=0` 的静态碰撞地面。唯一有效 Physics Scene 是
  `/World/physicsScene`（60 steps/s、重力 `9.81 m/s²`、CCD 开启）；Reference 内部的
  Physics Scene 已停用。
- `/World/Lighting/DomeLight`（强度 `600`、蓝灰环境色）提供可见背景和全局光；
  `/World/Lighting/DistantLight`（强度 `1200`）提供方向光。冰壶源文件本身没有灯光或
  背景，所以这里采用中性工作室背景，不把灯光写进冰壶资产。

该组合已在容器内通过结构审计和包围盒检查，SHA-256 为
`3d6c761f088e498507726a008433bbdc000cbdae0502f071065f7aef76551dbf`。尚未在 WebRTC
GUI 中通过真实渲染像素和 Play 状态验收；打开后必须检查机械臂、夹爪、D405、底盘和冰壶
是否同时可见，并确认冰壶/轮胎不穿过地面。

## 固定底盘 + RM75 + 原尺寸冰壶总装 v002（2026-08-20）

v002 定义“闭合夹爪抓住冰壶手柄并稳定保持”的物理与 ROS 2 契约；当前 v003 完整继承
该契约。独立 v002 产物已移入回收站，需要时可由构建脚本再生成，不再作为当前入口。
冰壶保持原尺寸
`scale=1.0`，没有缩小；RM75 安装基座默认沿世界 `+X` 前移 `0.05 m`；
在组合层新增手柄专用碰撞体和 ROS 2 图，源 RM75、OmniPicker 与冰壶 USD 均未修改：

```text
当前运行：outputs/gui_assembly/RM75_scout_curling_scene_v003.usd（产物不进 Git）
按需生成：outputs/gui_assembly/RM75_scout_curling_scene_v002.usd
构建：  scripts/build_rm75_scout_curling_scene_v002.py
校验：  scripts/validate_rm75_scout_curling_scene_v002.py
接口：  docs/reference/rm75_scout_curling_v002_ros2.md
```

### 手柄碰撞与夹爪接触材料

- `/World/CurlingStonePlacement/Stone/Collisions/HandleBar` 是沿 X 轴的 Capsule，
  半径 `0.014 m`、长度 `0.112 m`，中心平移 `(0.028, 0, 0.123) m`，对应视觉手柄横杆。
- `/World/CurlingStonePlacement/Stone/Collisions/HandleHub` 是沿 Z 轴的 Cylinder，
  半径 `0.016 m`、长度 `0.05 m`，中心平移 `(-0.028, 0, 0.096) m`，防止指尖从手柄根部穿过。
- 两个碰撞体绑定 `/World/CurlingStonePlacement/Stone/Physics/HandleContact`：
  `staticFriction=0.60`、`dynamicFriction=0.45`、`restitution=0.0`。这不是外观材质，
  而是 PhysX 接触求解器使用的摩擦/恢复参数；它只作用于手柄碰撞体。
- 已配置夹爪输出里的 `/World/RM75Mount/RM75/OmniPicker_physics_ready/PhysicsMaterial`
  仍保留在各刚体上（静摩擦 `1.0`、动摩擦 `0.8`）。v002 另外把四个运动指 link
  （`narrow2/3_Link`、`wide2/3_Link`）绑定到
  `/World/RM75Mount/RM75/OmniPickerFingerContact`（静摩擦 `0.80`、动摩擦 `0.60`、
  恢复 `0.0`）。因此“接触材料”是给夹爪碰撞刚体的物理材料，不是给可见 mesh 上色；
  以前源 `OmniPicker.usd` 没有显式材料，v002 已补齐夹爪指尖和手柄两侧的绑定。
- 物理材料不等于“绝对不会穿模”。手柄碰撞体是简化代理，场景 Physics Scene 开启 CCD；
  仍需在 GUI Play 时用低速推手柄并查看真实像素/接触结果，不能只凭 Stage 树宣称通过。

### 组合 articulation 与 ROS 2 接口

Robot Assembler 的装配层停用了夹爪源 `/OmniPicker_physics_ready/root_joint`，把夹爪
通过 `gripper_base/AssemblerFixedJoint` 固定到 RM75 `link7`，所以最终只有一个
articulation root：`/World/RM75Mount/RM75/root_joint`，PhysX 暴露 15 个 DOF：RM75
七轴加 `gripper_joint` 和七个 mimic 关节。ROS 2 的两个图都控制这个同一 root，不要在
程序里再创建独立的夹爪 articulation。

v002 顶层图和话题为：

| 图 | 发布 | 订阅 | targetPrim | Clock/Service |
| --- | --- | --- | --- | --- |
| `/Graph/ROS_JointStates` | `/joint_states` | `/joint_command` | `/World/RM75Mount/RM75/root_joint` | 开启 |
| `/GraphGripper/ROS_JointStates` | `/gripper/joint_states` | `/gripper/joint_command` | 同一 root | 关闭，避免重复 `/clock` |

两个图的 `nodeNamespace` 为空，话题就是表中根话题，不会隐式变成 `/isaac/...`。图节点
只有在 Isaac Sim `Play` 后运行；程序端发送 `sensor_msgs/msg/JointState` 时，机械臂
可发送完整 15 维名称/位置，夹爪图也可发送只含 `gripper_joint` 的名称/位置，mimic
关节由 PhysX 跟随。底盘仍是固定 kinematic，不提供 `cmd_vel`。

4090 容器内的最小实测环境使用 Isaac Sim 内置 Jazzy bridge（同一容器，不跨 DDS 容器）：

```bash
ROS_DISTRO=jazzy
RMW_IMPLEMENTATION=rmw_fastrtps_cpp
PYTHONPATH=/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/rclpy:$PYTHONPATH
LD_LIBRARY_PATH=/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/lib:$LD_LIBRARY_PATH
```

先运行 `scripts/validate_rm75_scout_curling_scene_v002.py` 做静态门禁，再用
`scripts/test_rm75_curling_ros2.py` 做唯一 Isaac Sim 进程的 live 测试。2026-08-20 测试
已收到 `/joint_states` 和 `/gripper/joint_states`，RM75 `joint1` 位移约 `0.07997 rad`，
`gripper_joint` 位移约 `0.09582 rad`，输出 `ROS2_LIVE_TEST_OK`。这证明接口能动；尚未
把“推手柄”的接触力/不穿模验收与运动测试混为一谈。

官方依据：[ROS 2 Joint Control 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)、
[ROS 2 Reference Architecture 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)、
[Physics Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)、
[Robot Assembler 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)。

## 工作准备位与双相机总装 v003（2026-08-25）

v003 是当前默认打开和采集的场景。它不改变 v002 的碰撞、材料、articulation 或 ROS 2
话题，只新增可重复的 `work_ready`、修正 D405 腕部相机外参，并增加固定场景相机：

```text
本机产物：outputs/gui_assembly/RM75_scout_curling_scene_v003.usd（不进 Git）
构建脚本：scripts/build_rm75_scout_curling_scene_v003.py
静态校验：scripts/validate_rm75_scout_curling_scene_v003.py
像素采集：scripts/capture_rm75_v003_cameras.py
详细契约：docs/reference/rm75_scout_curling_v003_cameras.md
```

- `work_ready` 七轴角度依次为 `[-3, 20, 10, 50, -10, 80, 0]°`。构建器同时写入
  articulation 初始 state 和 drive target，防止开始播放后立即回到零位。
- 场景相机是 `/World/Sensors/scene_camera`，RenderProduct 分辨率为 `720×640`。
- 腕部相机是
  `/World/RM75Mount/RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera`，
  RenderProduct 分辨率为 `225×225`。固定外参写在 `wrist_cam`，Camera 子 Prim 保持
  identity-local；它随 link7/D405 运动，运行时不追踪冰壶。
- 2026-08-25 本机使用 `fasim-isaac:5.1.0` 完成真实 RGB 采集并人工查看。全局图同时
  可见 Scout、RM75、OmniPicker 和冰壶；腕部图可见夹爪与位于中央前方的把手，无黑屏、
  近裁剪或异常滚转。截图写入 `outputs/screenshots/`，不进入 Git。
- 同日 direct-PhysX S4 前置门禁通过 100 次同 seed reset 和 100 次 action step；每个
  action 严格推进 3 个 physics step，EEF/把手重复误差为 0，关节最大回差约
  `0.000993 rad`，冰壶位置最大回差约 `3e-8 m`。这不是正式 Isaac Lab manager 验收。
- `outputs/` 已按 v003 依赖闭包清理到约 17 MB，只保留 v003、它的 5 个 USD 依赖和
  两张已验收截图；其余旧场景/日志/数据集/中间资产均移入系统回收站，可恢复但不运行。

相机 Prim、分辨率和 RenderProduct 的设置遵循 NVIDIA 5.1.0
[Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)
与 [Add Camera and Sensors to a Robot](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup_tutorials/tutorial_gui_camera_sensors.html)。
ROS 2 Camera Helper/图像话题尚未作为本阶段门禁，后续单独按
[ROS 2 Cameras](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)
接入，不能把 USD RenderProduct 等同于 ROS 2 已发布图像。

## 4090 WebRTC 当前状态（2026-08-21）

核心服务器上的 `fasim-isaac:5.1.0-rm75` GUI 容器由 `scripts/run_isaac_gui.sh` 启动，保持
空白 Stage，不自动加载场景。启动成功的判据是日志出现 `Streaming server started`、
`app ready` 和 `Isaac Sim Full Streaming App is loaded.`，并且 TCP `49100` 正在监听。
Mac 客户端填写 `172.31.7.235` 即可连接，媒体端口按 NVIDIA 5.1.0 文档使用 UDP
`47998`。当前只允许一个 Isaac Sim GUI 实例，不要重复启动容器；若客户端空白，先在
客户端 View > Reload，不要再开第二个 Sim。

## Git

主仓库使用本地身份：

- `user.name=linyongjia`
- `user.email=991348580@qq.com`

本机与核心 4090 服务器的代码唯一通过 Git 同步，固定远程为：

```text
ssh://git@172.31.10.10:2222/lyj/isaac-sim-rm75.git
```

两端仓库路径和分支：

```text
本机：/storage1t/isaac_sim       main
4090：/home/manba/lyj/isaac_sim  main
```

每次完成一个独立提交后执行：

```bash
# 提交端
git push origin main

# 另一端
git pull --ff-only origin main
git rev-parse HEAD
```

两端 `HEAD` 必须一致后才能继续工作。禁止使用 SCP、rsync、手工复制或压缩包覆盖
仓库代码；`outputs/`、`.cache/`、数据集和权重不通过 Git 同步。发现分叉时先停止
同步，不使用 `push --force` 或改写历史。

`robots/` 与 `environment/fiveages_env/` 都由主仓库以固定提交的 Git 子模块管理。私有的
`environment/fa-project-usd/` 尚未初始化；当前冰壶 v003 场景不依赖它。
