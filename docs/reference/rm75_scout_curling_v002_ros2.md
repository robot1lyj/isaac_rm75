# RM75 + OmniPicker + Scout Mini + 冰壶 v002 场景与 ROS 2 接口

状态：v003 继承的物理/ROS 2 契约；独立 v002 中间产物不再保留（2026-08-25）
适用镜像：`fasim-isaac:5.1.0`（Isaac Sim `5.1.0-rc.19`）
核心服务器：`manba@172.31.7.235`，仓库 `/home/manba/lyj/isaac_sim`

本文记录 v002 建立、现由 v003 完整继承的接口契约。独立 v002 USD 已移入系统回收站；
当前运行/GUI/测试使用 v003。如需审计生成过程，仍可用 v002 构建器按需重建。

## 1. 产物和输入

v002 是组合层，源资产保持不变；冰壶不缩放，保持 `scale=1.0`。

| 角色 | 4090 宿主机 | Isaac Sim 容器内 |
| --- | --- | --- |
| 当前场景 | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd` |
| RM75 输入 | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` |
| 固定底盘输入 | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/scout_mini_chassis_only.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd` |
| 冰壶输入 | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/curling_stone.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/curling_stone.usd` |

历史 v002 SHA-256：

```text
cbe02efe83fa1d1f2bc2e839b31d1e6d45458d558db90d190224ef9cf727c52d
```

构建与校验入口：

```text
scripts/build_rm75_scout_curling_scene_v002.py
scripts/validate_rm75_scout_curling_scene_v002.py
scripts/test_rm75_curling_ros2.py
```

`outputs/` 是生成产物目录，不提交 Git；代码仍通过项目唯一的 `origin/main` 在本机和
4090 间同步。

## 2. 场景层级和固定关系

```text
/World
├── physicsScene
├── GroundPlane
├── Lighting
│   ├── DomeLight
│   └── DistantLight
├── ScoutMiniMount/ScoutMini
├── RM75Mount/RM75
│   ├── root_joint                    # 唯一有效 articulation root
│   ├── base_link
│   ├── link1 ... link7
│   └── OmniPicker_physics_ready
│       ├── gripper_base
│       ├── joints/...
│       └── root_joint                 # 源 root，组合层停用
│   └── OmniPickerFingerContact        # 指 link 的 physics material
├── RM75ScoutFixedJoint
├── CurlingStonePlacement/Stone
│   ├── Collisions/HandleBar
│   ├── Collisions/HandleHub
│   └── Physics/HandleContact
├── Graph/ROS_JointStates
└── GraphGripper/ROS_JointStates
```

`/World/RM75Mount` 的组合层 translation 为 `(0.05, 0, rm_mount_z) m`。这是机械臂
安装基座相对固定 Scout 的真实位姿，不是末端控制补偿；规划 URDF 的
`scout_to_rm75_mount` fixed joint 使用同一个 X 偏移。USD fixed joint 同时显式作者化
body0/body1 local anchor，保证开始 Play 时保留该相对安装位姿。

关键安装关系：

- Scout Mini 是固定底座；底盘刚体 `physics:kinematicEnabled=true`，第一阶段不提供
  轮驱动、`cmd_vel` 或底盘 articulation 控制。
- `/World/RM75ScoutFixedJoint` 固定 Scout `base_link` 与 RM75 `base_link`。
- RM75 安装高度为 `Z=0.250238714 m`；Scout 最低点和冰壶最低点均对齐世界 `Z=0`。
- `/World/CurlingStonePlacement` 的平面位置为 `(0.55, 0, 0) m`；冰壶局部落地偏移
  为 `Z=0.057500001 m`。
- 有效物理场景只有 `/World/physicsScene`：60 steps/s、重力 `9.81 m/s²`、CCD 开启；
  输入 Reference 内部的 Physics Scene 已停用。

## 3. 冰壶手柄碰撞与接触材料

手柄视觉几何来自 `curling_stone.usd`，v002 在组合层增加简化碰撞代理：

| Prim | 形状 | 局部参数/位姿 | 物理材料 |
| --- | --- | --- | --- |
| `/World/CurlingStonePlacement/Stone/Collisions/HandleBar` | Capsule，轴 X | 半径 `0.014 m`，长度 `0.112 m`，平移 `(0.028, 0, 0.123) m` | `HandleContact` |
| `/World/CurlingStonePlacement/Stone/Collisions/HandleHub` | Cylinder，轴 Z | 半径 `0.016 m`，长度 `0.05 m`，平移 `(-0.028, 0, 0.096) m` | `HandleContact` |

`HandleContact` 的 PhysX 参数：

```text
/World/CurlingStonePlacement/Stone/Physics/HandleContact
physics:staticFriction  = 0.60
physics:dynamicFriction = 0.45
physics:restitution     = 0.0
```

接触材料是 PhysX 的静摩擦、动摩擦和恢复系数，不是 render 材质，也不会给 mesh 上色。
冰壶主体原有的 `IceContact`（静/动摩擦 `0.0095/0.0095`）仍只负责冰壶主体与地面
接触，不能替代手柄材料。

夹爪侧有两层材料：

1. `OmniPicker_physics_ready/PhysicsMaterial` 是输出资产已有的通用刚体材料，静/动摩擦
   为 `1.0/0.8`。
2. v002 对四个运动指 link 直接绑定
   `/World/RM75Mount/RM75/OmniPickerFingerContact`，静/动摩擦为 `0.80/0.60`，
   恢复为 `0.0`。绑定 link 为 `narrow2_Link`、`narrow3_Link`、`wide2_Link`、
   `wide3_Link`。

因此，当前 USD 已经有“碰撞体 + 接触材料”两侧的基础配置；这不是已经完成真实推力
标定的声明。手柄低速推动的接触力、滑移和视觉穿模仍要在 GUI Play 中单独验收。

## 4. Articulation 与自由度

组合层停用：

```text
/World/RM75Mount/RM75/OmniPicker_physics_ready/root_joint
```

唯一控制根为：

```text
/World/RM75Mount/RM75/root_joint
```

PhysX 实测暴露 15 个 DOF，顺序为：

```text
joint1, joint2, joint3, joint4, joint5, joint6, joint7,
gripper_joint, narrow_loop_joint, wide1_joint, wide_loop_joint,
narrow2_joint, wide2_joint, narrow3_joint, wide3_joint
```

程序端不要按 `/OmniPicker_physics_ready/root_joint` 创建第二个 `Articulation`；夹爪
通过 `gripper_base/AssemblerFixedJoint` 固定到 RM75 `link7`，mimic 关节由同一 PhysX
articulation 跟随。

## 5. ROS 2 图和话题契约

两个图都使用同一个 target articulation：

| Graph | 状态发布 | 命令订阅 | `targetPrim` | Clock/Service |
| --- | --- | --- | --- | --- |
| `/Graph/ROS_JointStates` | `/joint_states` | `/joint_command` | `/World/RM75Mount/RM75/root_joint` | 开启 |
| `/GraphGripper/ROS_JointStates` | `/gripper/joint_states` | `/gripper/joint_command` | `/World/RM75Mount/RM75/root_joint` | 关闭 |

两个图的 `inputs:nodeNamespace` 都是空字符串，所以实际话题就是表中的根话题，不会
自动变成 `/isaac/...`。每个图的主要节点为：

```text
OnPlaybackTick
Isaac Read Simulation Time
ROS2 Context
ROS2 Publish Joint State
ROS2 Subscribe Joint State
Articulation Controller
ROS2 Clock / ROS2 Service（夹爪图停用）
```

图节点只有在 Isaac Sim 时间线 `Play` 后才会执行；停止时间线时不会继续产生有效的
控制闭环。

### 消息类型和命令格式

状态与命令均使用：

```text
sensor_msgs/msg/JointState
```

机械臂命令的已验证格式是完整 15 个关节名称和对应 `position`；`velocity`、`effort`
可以不填。夹爪命令已验证可以只发送主驱动关节：

```python
from sensor_msgs.msg import JointState

arm = JointState()
arm.name = [
    "joint1", "joint2", "joint3", "joint4", "joint5", "joint6", "joint7",
    "gripper_joint", "narrow_loop_joint", "wide1_joint", "wide_loop_joint",
    "narrow2_joint", "wide2_joint", "narrow3_joint", "wide3_joint",
]
arm.position = [...]  # 与 name 等长，单位为弧度

gripper = JointState()
gripper.name = ["gripper_joint"]
gripper.position = [0.30]  # 单位为弧度；mimic 关节由 PhysX 跟随
```

发布端：

```text
/joint_command          sensor_msgs/msg/JointState
/gripper/joint_command  sensor_msgs/msg/JointState
```

读取端：

```text
/joint_states           sensor_msgs/msg/JointState
/gripper/joint_states   sensor_msgs/msg/JointState
```

当前接口只承诺关节状态/位置命令；`/tf`、D405 RGB/depth 和 MimicGen reset/step 接口属于
后续里程碑，不能从本文推断为已完成。

阶段 E 兼容后端的上游入口是标准
`/rm75_joint_trajectory_controller/joint_trajectory`（`trajectory_msgs/msg/JointTrajectory`）。
它在 ROS 2 侧插值并超时保持，再唯一转发到本节的 `/joint_command`；正式
`controller_manager`/`joint_trajectory_controller` 运行门禁尚未完成。

## 6. ROS 2 运行环境和验证

ROS 2、Isaac Sim 和测试节点在同一个 FASIM 容器内运行，不启动额外 DDS 容器。当前
live 测试使用镜像内 Jazzy：

```bash
ROS_DISTRO=jazzy
RMW_IMPLEMENTATION=rmw_fastrtps_cpp
PYTHONPATH=/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/rclpy:$PYTHONPATH
LD_LIBRARY_PATH=/isaac-sim/exts/isaacsim.ros2.bridge/jazzy/lib:$LD_LIBRARY_PATH
```

在容器内运行静态校验：

```bash
/isaac-sim/python.sh \
  /workspace/FaSim-Isaac/scripts/validate_rm75_scout_curling_scene_v003.py \
  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

运行 live ROS 2 闭环测试：

```bash
/isaac-sim/python.sh \
  /workspace/FaSim-Isaac/scripts/test_rm75_curling_ros2.py \
  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

验证通过的关键标记：

```text
V002_SCENE_OK
ROS2_RECEIVED_STATUS arm=True gripper=True
ROS2_LIVE_TEST_OK
```

2026-08-20 实测中，RM75 `joint1` 位移约 `0.079968 rad`，`gripper_joint` 位移约
`0.095816 rad`。这证明 ROS 2 话题能够真实回读并驱动关节；它不替代手柄接触力和
穿模的 GUI 验收。

## 7. GUI 打开方式

4090 WebRTC 服务地址为 `172.31.7.235`，信令 TCP `49100`，媒体 UDP `47998`。Mac
客户端连接后，在 Isaac Sim 执行：

```text
File > Open
/workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

检查碰撞时可在 Stage 树定位 `Stone/Collisions/HandleBar` 和 `HandleHub`；不要把
Physics Collider 的灰色代理误认为额外视觉零件。首次接触测试应使用小幅、低速的
`joint1`/`gripper_joint` 命令，并用全局视角同时观察夹爪、手柄、冰壶主体和底盘。

## 8. 官方依据

- [ROS 2 Joint Control 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)
- [ROS 2 Reference Architecture 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Physics Simulation Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Robot Assembler 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)

官方文档说明了 ROS 2 joint-state publisher/subscriber 与 articulation controller 的
连接方式、Action Graph 在播放状态下的执行条件、Physics Scene/碰撞配置和 Robot
Assembler 的固定装配关系；本文中的 Prim 路径、参数、话题和测试数值则是本项目 v002
USD 的本地实测事实。
