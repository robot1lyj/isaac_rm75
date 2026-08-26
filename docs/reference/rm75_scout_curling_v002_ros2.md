# v003 继承的物理与 ROS 2 契约

本文保存 v002 建立、由当前 v003 完整继承的物理和 ROS 2 事实。独立 v002 不是运行入口；
当前场景是 `outputs/gui_assembly/RM75_scout_curling_scene_v003.usd`。

## 资产路径

| 角色 | 本机 | 容器内 |
| --- | --- | --- |
| 当前场景 | `/storage1t/isaac_sim/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd` |
| RM75 输入 | `/storage1t/isaac_sim/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` |
| Scout 输入 | `/storage1t/isaac_sim/outputs/gui_assembly/scout_mini_chassis_only.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd` |
| 冰壶输入 | `/storage1t/isaac_sim/outputs/gui_assembly/curling_stone.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/curling_stone.usd` |

`outputs/` 不进 Git；构建和校验入口是
`build_rm75_scout_curling_scene_v002.py`、`validate_rm75_scout_curling_scene_v002.py` 和
`test_rm75_curling_ros2.py`。

## 场景与固定关系

- 唯一 articulation root：`/World/RM75Mount/RM75/root_joint`。
- OmniPicker 源 root 在组合层停用，通过 `AssemblerFixedJoint` 固定到 link7。
- RM75 基座相对固定 Scout：`X=0.05 m`，`Z=0.250238714 m`。
- Scout 是 kinematic 固定底座，不提供轮驱动或 `cmd_vel`。
- 冰壶平面位置 `(0.55, 0, 0) m`，不缩放，质量 `19 kg`。
- 唯一 Physics Scene：60 steps/s、重力 `9.81 m/s²`、CCD 开启。

## 冰壶手柄和夹爪接触

| Prim | 代理 | 参数 |
| --- | --- | --- |
| `Stone/Collisions/HandleBar` | X 轴 Capsule | radius `0.014 m`，length `0.112 m`，translation `(0.028,0,0.123)` |
| `Stone/Collisions/HandleHub` | Z 轴 Cylinder | radius `0.016 m`，length `0.05 m`，translation `(-0.028,0,0.096)` |

手柄材料 `HandleContact`：static friction `0.60`、dynamic friction `0.45`、restitution `0.0`。
冰壶主体 `IceContact` 的静/动摩擦均为 `0.0095`，不能替代手柄材料。四个运动指 link
绑定 `OmniPickerFingerContact`：static `0.80`、dynamic `0.60`、restitution `0.0`。

这些值只证明碰撞和材料已作者化，不证明抓取阈值或穿模已经 live 标定。正式采集前必须
用低速真实接触、双指 ContactSensor 和全局像素再次验收。

## 关节与话题

PhysX articulation 的 15 DOF：

```text
joint1..joint7, gripper_joint, narrow_loop_joint, wide1_joint,
wide_loop_joint, narrow2_joint, wide2_joint, narrow3_joint, wide3_joint
```

| Graph | 状态 | 命令 | targetPrim |
| --- | --- | --- | --- |
| `/Graph/ROS_JointStates` | `/joint_states` | `/joint_command` | RM75 root joint |
| `/GraphGripper/ROS_JointStates` | `/gripper/joint_states` | `/gripper/joint_command` | 同一 root joint |

消息均是 `sensor_msgs/msg/JointState`。完整机械臂命令使用 15 个 name/position；夹爪可只
发送 `gripper_joint`，其余 mimic joints 由 PhysX 机构跟随。Action Graph 只在 Timeline
Play 时执行。上游标准入口是
`/rm75_joint_trajectory_controller/joint_trajectory`，compatibility backend 插值后唯一
写 `/joint_command`。

## 验证

```bash
/isaac-sim/python.sh /workspace/FaSim-Isaac/scripts/validate_rm75_scout_curling_scene_v003.py \
  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd

/isaac-sim/python.sh /workspace/FaSim-Isaac/scripts/test_rm75_curling_ros2.py \
  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

ROS 2 与 Isaac 位于同一容器；不增加 DDS 容器。话题闭环不能替代抓持接触、碰撞和像素
验收。

官方依据：

- [ROS 2 Joint Control](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)
- [Physics Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)
