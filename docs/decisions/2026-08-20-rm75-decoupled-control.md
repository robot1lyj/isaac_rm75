# RM75 解耦控制适配方案

> 2026-08-25 更新：本文中的旧 `rm75_vr_teleop` 文件名和 `/rm75/ee_target` 已由正式
> C++ 包 `isaac_vr` 与 `/isaac_vr/right_mapper_pose` 取代；分层、单写入者和 IK 解耦
> 决策保持不变。当前接口以 `docs/architecture/vr_teleop.md` 为准。

日期：2026-08-20

状态：部分被取代。2026-08-24 起项目只做 Isaac Sim；本文关于真机后端、sim/real
切换和真机标定的内容仅保留为历史背景，不再进入实施计划。阶段 A 的静态描述/规划基线已完成，但 USD 的 joint7 与末端外参
标定尚未闭合。阶段 B 的无 ROS 依赖控制核心、目标适配器和正式 `ros2_control`
bringup 契约已落地，阶段 C 的 Mink 模型/配置/ROS shell 已落地，阶段 D 的
VRP1/WebSocket/握把锚定输入层及臂部/夹爪目标合并已落地。阶段 E 的 FASIM 兼容轨迹
后端和 v002 Isaac+ROS 2 live 门禁已完成；正式 Controller Manager/fake hardware、
VR+Mink 实际 ROS 闭环、真机后端接线和 MimicGen 数据链尚未完成。

## 1. 决策摘要

RM75 的 VR 遥操作、运动学 IK 和底层控制器必须放在 ROS 2 侧；Isaac Sim 只作为
ROS 2 的仿真执行端。这样同一套 VR 映射、Mink 和控制语义可以在仿真端与真机端
复用，差异只落在最后一层硬件适配器。

“三部分”应准确理解为三个核心模块，再加两类适配层：

```text
核心模块：VR 遥操作  →  Mink 微分 IK  →  连续底层控制器
适配层：  RM75 独立 URDF/消息契约     →  仿真或真机硬件接口
```

最终链路：

```text
Quest/WebXR
    │ VRP1/WebSocket，最新帧消费
    ▼
rm75_vr_teleop
    │ 末端目标 PoseStamped + 夹爪目标
    ▼
rm75_mink_ik
    │ q、可选 qdot、关节目标消息
    ▼
rm75_target_mux → rm75_controller（ROS 2，固定周期）
    │ 限位、速度/加速度斜率、目标保持、看门狗、急停
    ├──────── 仿真适配器：ros2_control topic-based SystemInterface
    │                         → /joint_command → Isaac Articulation Controller
    │                         ← /joint_states  ← PhysX drive
    └──────── 真机适配器：RealMan RM75 驱动/硬件接口
```

底盘 Scout Mini 在第一阶段仍是固定底座，不进入这条受控关节链；但它的高度、安装座、
支架和保守碰撞盒必须进入 Mink 的总体规划模型，否则“够地面冰壶”的 FK/避障坐标会错。

## 1.1 总体规划模型与仿真模型分离

不要把完整 USD 机械地转换成 URDF。当前实现采用三层资产：

```text
Isaac USD                 视觉、PhysX、材质、传感器、ROS Graph
规划 URDF                 base_footprint → Scout → RM75 → 夹爪/相机固定链
planning_scene.json       底盘/支架/地面/冰壶手柄的简化碰撞几何和允许接触对
```

阶段 A 的第一版文件位于 `models/rm75_scout_planning/`：

- `rm75_scout_planning.urdf`：只用 primitive collision 的固定底盘总体模型；
- `planning_scene.json`：碰撞盒、手柄 Capsule/Cylinder、关节顺序和标定记录；
- `scripts/validate_rm75_scout_planning.py`：不依赖 ROS 2 的静态门禁。

这份模型使用当前 v002 USD 计算出的 `0.181030472 m` Scout base frame 高度、
`0.250238710 m` RM75 安装面高度以及 `0.0735 m` link7→夹爪固定偏移。当前 USD 的
joint7 原点为 `0.115 m`，而 RealMan 官方公开 Xacro 默认 Link7 为 `0.144 m`，所以
模型状态仍是 `usd_derived_pending_physical_calibration`；在完成真实 USD/真机标定前，
不能把它当作最终真机 URDF。

Mink 的碰撞限制可以在这些 primitive geom 之间做局部距离规避；冰壶手柄是任务的
预期接触目标，必须显式允许夹爪/工具与手柄接触，不能用全局禁碰撞代替规划。Mink
本身仍是局部微分 IK，不替代复杂环境的全局路径规划器。

## 2. 当前 Isaac Sim 控制能力的边界

当前 v002 场景：

- PhysX 唯一 articulation root 是
  `/World/RM75Mount/RM75/root_joint`，共 15 个 DOF；
- `/Graph/ROS_JointStates` 每个播放帧执行 ROS 2 joint-state 发布、joint-state
  订阅和 Articulation Controller；
- `/joint_command` 的位置目标写入 PhysX 关节 drive，drive 在每个物理步连续作用，
  并保持上一次目标；
- live smoke test 已证明 ROS 2 命令能被回读并让 `joint1`、`gripper_joint` 产生
  位移。

因此当前仿真**有一个可用的连续位置驱动执行器**，但**没有完整的 ROS 2 底层控制器**。
它还没有 ROS 侧的目标插值、速度/加速度限制、命令新鲜度、急停服务、控制器状态、
重力补偿或可配置的 Kp/Kd/effort 语义。VR 或 IK 直接把跳变目标发布到当前图上，不能
称为真机等价的控制链。

NVIDIA 5.1.0 的官方 joint-control 教程也是“On Playback Tick → ROS 2 Subscribe
Joint State → Articulation Controller”，而且明确指出位置控制需要合适的 stiffness/
damping；它把 Articulation Controller 当作仿真执行端，不是完整的 ros2_control 控制器：

- [ROS2 Joint Control 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)
- [ROS 2 Reference Architecture 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)

## 3. 真机控制链路的对照

`/home/lyj/openarm_ros2_docker` 的 `MitModeController` 是一个标准
`controller_interface::ControllerInterface`。它在 `update()` 中每个 ros2_control 周期：

1. 读取关节位置、速度和 effort；
2. 保持最新 `JointTarget` 的位置和可选速度；
3. 在 position-PD 模式写入 position、velocity、effort、Kp、Kd 五类命令接口；
4. 进入 soft-estop 时把参考位置切到当前测量值、速度和增益清零；
5. 收到目标时按名称重排、校验长度、执行 URDF 关节限位钳制。

这正是我们需要复用的“连续控制器语义”。但它直接面向 OpenArm 的 DM-MC02 硬件和
OpenArm 动力学模型，不能原样拿来控制 RM75，也不能把 DM-MC02 SDK 代码放进 Isaac
容器。

## 4. `arms_ros2_control` 参考结论

参考源：

- 仓库：[fiveages-sim/arms_ros2_control](https://github.com/fiveages-sim/arms_ros2_control)
- 本地完整主分支工作树：`/home/lyj/reference/arms_ros2_control_full`
- 参考提交：`fe44c9daccbb64370abb599e1b539b6c266f0e94`
- 主要实现：
  `hardwares/topic_based_ros2_control/src/topic_based_system.cpp`

该仓库的关键分层是：

```text
JointTrajectoryController / OCS2 controller
        │ ros2_control command interfaces
        ▼
topic_based_ros2_control::TopicBasedSystem
        │ sensor_msgs/msg/JointState
        ├── publish joint_commands_topic
        └── subscribe joint_states_topic
```

它值得采用的机制：

- `initialize_commands_from_state=true`：首次收到实测位置后初始化命令，防止启动跳动；
- `trigger_joint_command_threshold`：避免没有变化时刷屏，也可设为 `-1` 强制每周期发送；
- `sum_wrapped_joint_states=true`：处理 Isaac 关节角在 `-2π..2π` 间回绕的问题；
- `joint_name_prefix`：解决 ROS 模型与 USD 关节命名空间不同的问题；
- `mimic` 和 `multiplier`：在硬件接口层处理平行夹爪的从动关节；
- 统一的 `read()`/`write()` 周期：上层控制器只操作标准 position/velocity/effort
  interface，不知道底层是 Isaac、Gazebo 还是实体机械臂。

需要明确：这个仓库的 `TopicBasedSystem` 是**硬件接口**，不是 IK；它本身也不等于
RM75 的真机驱动。仓库中的 `JointTrajectoryController`、`BasicJointController` 和
可选 OCS2 控制器才负责目标插值或上层控制。OCS2、各种厂商子模块和 OpenArm/Agibot
描述不作为本项目的直接依赖。

## 5. 我们的控制器应如何实现

### 5.1 推荐的正式形态

正式控制器采用 `ros2_control` 语义，控制器与硬件接口分离：

- `rm75_target_mux`：缓存 VR 的夹爪目标，但只由新鲜 Mink 臂部目标触发合并发布，
  防止夹爪支路刷新臂部 watchdog；
- `rm75_target_adapter`：固定频率运行，接收合并后的关节目标，复用已测试的纯 Python
  核心，输出带时间点的 `JointTrajectory`，负责限位、速度/加速度斜率、watchdog 和
  soft-estop；
- `joint_trajectory_controller`：正式第一版 ROS 2 控制器，负责标准轨迹插值并写
  position command interface；
- `joint_state_topic_hardware_interface/JointStateTopicSystem`：仿真阶段把标准接口
  映射到当前 Isaac 的 `/joint_command` 和 `/joint_states`；
- `rm75_real_system`：真机阶段替换为 RealMan RM75 的硬件/驱动适配器；
- VR 和 Mink 不依赖上述两个 system 的具体实现。

不要在 ROS 控制器外再叠一层未经辨识的 PID 去和 PhysX drive 竞争。第一版让 ROS 的
目标适配器和标准 JTC 负责“目标生成、连续轨迹、安全”，让 PhysX drive 负责仿真的内环执行；先用阶跃
响应调好 drive，再决定是否需要仿真 effort/阻抗接口。

### 5.2 控制器的最小行为契约

每个控制周期都要：

1. 读取最新 `/rm75/joint_states`；
2. 对目标做有限值检查、按名称映射和关节限位钳制；
3. 按每关节最大速度/加速度限制生成下一目标；
4. 在没有新消息时保持最后安全目标；超过 watchdog 时间则锁定到当前测量位置；
5. 急停时目标切换为当前测量位置，停止速度/effort 命令并锁存故障，只有显式清除
   才能恢复；
6. 输出完整的 RM75 七轴加夹爪主关节目标，mimic 关节由描述/后端展开；
7. 发布控制器状态、目标时间戳、限位/看门狗/急停原因。

控制器不做 IK，也不依赖 Isaac 的 `/tf`。Mink 用同一份 RM75 URDF 做 FK/差分 IK，
因此 VR 锚定和离线 IK 测试不需要启动 Isaac。

## 6. 模型和 ROS 接口契约（提案）

### 6.1 独立运动学模型

不把完整 USD 场景转换成 IK URDF。USD 包含渲染、组合、物理和 Action Graph；规划
URDF 需要 RM75 的 7 个旋转关节、关节轴/原点、限位、末端 frame，以及固定 Scout
安装高度和简化碰撞体。冰壶属于可变的环境场景，不写死为机器人 link。

长期以 RealMan 官方 ROS 2 description 的 `rm_75.urdf.xacro`/展开 URDF 为真机参考；
阶段 A 先用当前 USD 的关节原点和安装高度构成可复现的规划模型，再通过标定决定官方
模型和当前资产的差异是 joint7 变体还是固定 tool transform。Mink 不应读取完整 USD，
也不应因为视觉 mesh 的路径变化而改变运动学链。

- [RealMan ROS2 `rm_description` 说明](https://develop.realman-robotics.com/robot4th/ros2/description/)
- [RealMan 官方 `rm_75.urdf.xacro`](https://raw.githubusercontent.com/RealManRobot/ros2_rm_robot/humble/rm_description/urdf/rm_75.urdf.xacro)

### 6.2 稳定的上层接口

最终使用 RM75 中性命名空间；当前 v002 的 `/joint_command`、`/joint_states` 只作为
仿真后端兼容接口：

| 方向 | 话题 | 类型 | 责任 |
| --- | --- | --- | --- |
| VR → IK | `/rm75/ee_target` | `geometry_msgs/msg/PoseStamped` | 末端目标和 frame |
| 状态 → IK/控制器 | `/rm75/joint_states` | `sensor_msgs/msg/JointState` | 七轴+夹爪测量状态 |
| IK → 控制器 | `/rm75/joint_target` | `rm75_control_msgs/msg/JointTarget` | 位置、可选速度/加速度、最短持续时间 |
| 控制器 → 仿真适配器 | `/joint_command` | `sensor_msgs/msg/JointState` | v002 Isaac 后端，唯一写入者 |
| 仿真适配器 → 控制器 | `/joint_states` | `sensor_msgs/msg/JointState` | v002 Isaac 后端状态 |
| 控制器 → gripper | 同一 `JointTarget` 的 `gripper_joint` | — | 避免独立节点抢写同一 articulation |

`rm75_control_msgs/msg/JointTarget` 的字段先保持与 OpenArm 的
`JointTarget` 一致（`joint_names`、`position`、可选 `velocity`/`acceleration`、
`minimum_duration`），但消息包名不再绑定 OpenArm。迁移初期可以写一个兼容转换器，
从 `openarm_interfaces/msg/JointTarget` 转为 RM75 中性消息；VR、Mink 和仿真都不直接
依赖 OpenArm 包名。

消息源代码已经落在 `ros2_ws/src/rm75_control_msgs/`；标准控制器和 topic hardware
契约已经落在 `ros2_ws/src/rm75_ros2_control/`。当前 FASIM 没有 `colcon`/完整 ROS 2
workspace，因此只完成源包门禁，尚未宣称它已在镜像内构建。

当前 v002 的 `GraphGripper` 与主图指向同一 articulation。正式控制时只保留一个 ROS
控制器作为写入者，避免 `/joint_command` 和 `/gripper/joint_command` 同时驱动同一
root；夹爪独立图暂保留为兼容 smoke test，后续标记为 legacy。

## 7. 分阶段适配计划与验收门

截至 2026-08-21，A 的静态基线以及 B/C/D 的纯 Python 核心、源包契约和宿主机门禁
已经落地；这不等于完整 ROS 2 runtime 已构建。下一执行阶段是 E，先补齐完整 Jazzy
workspace 的 Controller Manager/fake hardware 门禁，再接入当前 Isaac v002 后端。

### 阶段 A：接口、总体描述和标定（静态完成，标定未闭合）

- 固定 RealMan RM75 官方 URDF/Xacro 作为真机参考；
- 保留 `models/rm75_scout_planning/` 的 USD-derived planning URDF 和碰撞场景；
- 校验 7 个关节顺序、限位、速度、底盘高度、夹爪固定偏移和末端 frame；
- 在当前 USD home 姿态和后续真机基准姿态分别标定 joint7/tool 外参；
- 建 `rm75_description`、`rm75_control_msgs` 和 `rm75_ros2_control` 的 ROS 2 包边界，
  但暂不接 VR 或 Mink 生产节点。

验收：静态 URDF/JSON 门禁通过；离线 FK 可重复；`joint1..joint7` 与 USD/真机映射表
唯一；底盘碰撞盒和手柄允许接触对明确记录；joint7 差异未标定时保持阻塞状态。

### 阶段 B：连续控制器（第二步）

- 已落地 `control/rm75_controller_core.py`：纯 Python 的命名目标映射、限位钳制、
  速度/加速度斜率、首次状态初始化、watchdog、soft-estop 和 gripper 主关节支持；
  `tests/test_rm75_controller_core.py` 先在宿主机验证，不依赖 FASIM 镜像的缺失组件。
- 已新增 `control/rm75_controller_node.py` 作为 FASIM 第一阶段兼容适配器：用
  `sensor_msgs/msg/JointState` 临时承载 `/rm75/joint_target`，输出 v002 的
  `/joint_command`，并提供 `/rm75/controller/estop`；它调用同一个纯 Python 核心，
  不是最终的 `controller_manager` plugin，也不改变长期采用 `ros2_control` 的决定。
- 新增 `scripts/test_rm75_controller_v002.py` 作为单进程 Isaac+rclpy 闭环门禁；它会
  让控制桥接收 v002 `/joint_states`，由 `/rm75/joint_target` 生成 `/joint_command`，
  再检查 RM75 `joint1` 和 `gripper_joint` 的实测回读位移。
- 已新增 `ros2_ws/src/rm75_ros2_control/`：用标准
  `joint_trajectory_controller` 加官方 Jazzy
  `joint_state_topic_hardware_interface/JointStateTopicSystem` 形成正式 bringup
  配置，固定 200 Hz、position command、position/velocity state、命令超时和单一
  八关节控制资源；`scripts/validate_rm75_ros2_control.py` 可在没有 ROS 2 的宿主机上
  做 YAML/XML/package 静态门禁；
- 已新增 `control/rm75_target_adapter_core.py` 与
  `control/rm75_target_adapter_node.py`：接收中性的 `JointTarget`，每个周期输出
  完整八关节 `JointTrajectory` 点，复用同一限位/斜率/watchdog/soft-estop 核心；
  4 项适配器单元测试和原有 6 项控制核心测试均通过；
- `rm75_control_msgs`、`rm75_ros2_control` 和 `rm75_mink_ik` 已形成独立源包边界；
  目标适配器仍由纯 Python 核心和 ROS shell组成，待完整 Jazzy 工作区后用 fake
  state/hardware 做 Controller Manager 门禁，再接运行中的 Isaac v002；
- 复用 `arms_ros2_control` 的限位、初始化、回绕、mimic 和 topic hardware 设计；
- 在固定基础 FASIM 镜像缺少 `ros2_control`/`controller_manager`/Mink 的事实下，不覆盖基础镜像，
  先以同一语义的轻量 rclpy 适配器完成单容器 smoke；
- 已新增 `docker/Dockerfile.fasim-isaac-rm75` 和固定依赖清单，将控制核心、规划 URDF、
  三个 ROS 2 源包及 `mujoco==3.3.6`、`mink==1.1.0` 放入派生镜像；基础
  `fasim-isaac:5.1.0` 不被覆盖，本机和 4090 的实际构建/运行门禁已通过；
- 具备完整 ROS2 workspace 后，先用 `rm75_ros2_control` 的标准 JTC + topic hardware
  运行 fake-state 门禁，再让仿真和真机只替换 SystemInterface。

验收：90/200 Hz 固定周期、目标插值、限位、watchdog、急停、恢复、夹爪主关节和
`/joint_states` 闭环全部有自动测试；目标突变不能直接穿透到后端。

### 阶段 C：Mink IK（第三步）

- 已新增 `control/rm75_mink_ik.py`：单臂、可配置 base/ee frame 的 MuJoCo/Mink
  differential-IK 核心，使用 `FrameTask + PostureTask + ConfigurationLimit +
  VelocityLimit`，不导入 Isaac Sim 或厂商 SDK；
- 已新增 `control/rm75_mink_ik_node.py` 与 `ros2_ws/src/rm75_mink_ik/`：使用
  `/joint_states` 做种子，接收 `/rm75/ee_target`，输出 `/rm75/joint_target`，
  目标超时和 frame 校验在 ROS shell 中完成；
- 规划 URDF 的固定 Scout/base 链和 `tool0` 在 MuJoCo 中折叠，因此 ROS 的
  `base_footprint` 是目标语义 frame、MuJoCo 根 body 是 `world`，任务 frame 固定为
  `link7`；通过 `tool_offset_xyz=[0,0,0.0735]` 将 tool pose 转换为 link7 pose；
  夹爪 DOF 被强制从 IK 速度中清零；
- 已通过 MuJoCo 模型、坐标、配置和 4 项 Mink contract 单元门禁；固定基础 FASIM 没有
  `mink`，派生镜像已经通过一次零误差 QP smoke，但仍要补齐 FK 误差、奇异性、碰撞
  和连续性实测。

验收：目标 Pose → q → FK 的误差、限位和速度连续性有离线测试；不启动 Isaac 也能跑。
模型门禁已通过，实际求解门禁待 Mink 依赖进入完整 ROS 2 工作区后执行。

### 阶段 D：VR 遥操作（第四步）

- 已迁移到 `control/rm75_vr_teleop_core.py` 与 `control/rm75_vr_teleop_node.py`：
  WebXR/VRP1/WebSocket、最新帧消费、握把锚定、平滑/异常帧限步、输入断流保护和
  trigger 夹爪映射；源包入口是 `ros2_ws/src/rm75_vr_teleop/`。
- 单臂 RM75 默认消费右手控制器，不迁移 OpenArm authority、DM-MC02、Piper/CAN 或
  真机硬件代码；当前夹爪目标使用单独的 `/rm75/gripper_target` 中性支路，等待后续
  单写入者 mux 合并到控制器。
- VR 输出 `/rm75/ee_target` PoseStamped，不直接发布 Isaac `/joint_command`；
  `ee_pose_topic=/rm75/ee_pose` 由 sim/real 后端提供锚点时刻的末端测量位姿。

为防止夹爪消息刷新过期的七轴目标，新增 `control/rm75_target_mux_core.py` 和
`control/rm75_target_mux_node.py`（随 `rm75_ros2_control` 源包安装）：它缓存
`/rm75/gripper_target`，但只有收到新鲜 `/rm75/joint_target` 臂部心跳时才发布
`/rm75/joint_target_merged`。目标适配器下游只订阅合并话题，保持单一安全写入流。

宿主机已通过 VRP1 解码、乱序帧过滤、锚定增量、释放 debounce 和 WebSocket RFC
accept 单元门禁；仍需在完整 ROS 2 工作区启动节点并接入 Isaac/Mink 做端到端验收。

验收：无 Isaac 时能看到稳定 Pose/输入状态；接入 Mink 后能连续输出 q target；
松手、断线、急停都进入安全状态。

### 阶段 E：仿真/真机双后端（第五步，兼容后端子步已完成）

- 已新增 `control/rm75_trajectory_backend_core.py` 与
  `control/rm75_trajectory_backend_node.py`：在 FASIM 缺少 Controller Manager 时，
  接收目标适配器生成的标准 `JointTrajectory`，做短时插值/超时保持，并唯一发布
  Isaac `/joint_command`；它是兼容后端，不冒充正式 `joint_trajectory_controller`。
- 兼容仿真后端已在当前 v002 完成 15-DOF articulation 的 joint1/夹爪运动 live 门禁；
  手柄接触力、滑移和视觉穿模仍需单独物理验收。
- 下一步是把同一上游契约切换到正式 `controller_manager`/fake hardware，并补充
  VR+Mink→trajectory→Isaac 的完整 ROS 进程门禁；
- 再接 RealMan 官方 ROS2 驱动/硬件适配器，保持上层话题和 Mink 不变；
- 最后增加 TF、D405 图像、reset/step 和 MimicGen recorder。

验收：同一条 VR→Mink→Controller 录制链路可以切换 sim/real backend；仿真能复现
目标、状态、停止和成功信号，才进入 MimicGen 数据集生成。

## 8. 明确不采用的方案

- 不把 USD 全场景转换成 URDF 作为 IK 模型；
- 不把 Isaac 的 Articulation Controller 当作真机等价的底层控制器；
- 不让 VR 或 IK 节点直接写 `/joint_command`；
- 不把 OpenArm 的 `MitModeController`、DM-MC02 SDK 或 OCS2 依赖原样复制到 FASIM；
- 不在当前 FASIM 镜像里擅自重建镜像或安装一套未经验证的 ros2_control；
- 不让两个 ROS 图同时写同一个 RM75 articulation。

## 9. 参考与现状入口

- 当前场景和 v002 ROS 2 话题：[rm75_scout_curling_v002_ros2.md](../reference/rm75_scout_curling_v002_ros2.md)
- 项目重启总架构：[ros2_mimicgen.md](../architecture/ros2_mimicgen.md)
- `arms_ros2_control` 的 topic hardware 原实现：
  [topic_based_system.cpp](https://github.com/fiveages-sim/arms_ros2_control/blob/main/hardwares/topic_based_ros2_control/src/topic_based_system.cpp)
- topic hardware 参数和 mimic 说明：
  [user.md](https://github.com/fiveages-sim/arms_ros2_control/blob/main/hardwares/topic_based_ros2_control/doc/user.md)
- ROS 2 control Jazzy controller API：
  [ControllerInterfaceBase](https://control.ros.org/jazzy/doc/api/classcontroller__interface_1_1ControllerInterfaceBase.html)
- ROS 2 control Jazzy 标准轨迹控制器：
  [JointTrajectoryController](https://control.ros.org/jazzy/doc/ros2_controllers/joint_trajectory_controller/doc/userdoc.html)
- ROS 2 control Jazzy topic hardware：
  [topic_based_hardware_interfaces](https://control.ros.org/jazzy/doc/topic_based_hardware_interfaces/doc/index.html)
- Mink Getting Started：
  [quickstart](https://kevinzakka.github.io/mink/tutorial/quickstart.html)
- Mink inverse kinematics API：
  [solve_ik](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)
- Mink tasks/limits example：
  [tasks_and_limits.py](https://github.com/kevinzakka/mink/blob/main/examples/docs/tasks_and_limits.py)
