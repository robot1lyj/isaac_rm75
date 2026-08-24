# RM75 `ros2_control` bringup contract

这是 RM75 + 固定 Scout 规划链的正式 `ros2_control` 配置边界。它不复制 Isaac
USD，也不把 Mink/VR 写进仿真；它只定义标准硬件接口、控制器参数和 ROS 话题。

## 分层

```text
rm75_vr_teleop / rm75_mink_ik
        │ rm75_control_msgs/msg/JointTarget
        ▼
rm75_target_mux（臂部新鲜心跳；夹爪只缓存不单独续命）
        │ /rm75/joint_target_merged
        ▼
rm75_target_adapter（限位、斜率、watchdog、soft-estop）
        │ trajectory_msgs/msg/JointTrajectory
        ▼
joint_trajectory_controller（标准 ros2_control 控制器）
        │ position command interface
        ▼
joint_state_topic_hardware_interface/JointStateTopicSystem
        ├── /joint_command  → Isaac Sim Action Graph
        └── /joint_states   ← Isaac Sim ROS 2 joint state publisher
```

当前 FASIM 兼容路径在缺少 `controller_manager` 时由
`rm75_trajectory_backend_node` 临时接在 JTC 话题之后：它只做标准
`JointTrajectory` 的短时插值和超时保持，再发布 `/joint_command`。这层不是正式
`joint_trajectory_controller`，完整 Jazzy workspace 准备好后应替换为上图的标准
Controller Manager；上游目标、限位和单写入者语义不变。

`JointStateTopicSystem` 只是硬件传输适配器；它不做 IK，也不替代上游 RM75
目标整形器。`JointTrajectoryController` 是第一版正式底层控制器，负责按时间插值并
通过标准 position interface 写入 Isaac 仿真适配器。本项目不实现真机 SystemInterface。

## 当前接口

- 控制关节：`joint1..joint7`、`gripper_joint`；Scout 轮子不在控制链中。
- 硬件状态：`/joint_states`，`sensor_msgs/msg/JointState`。
- 硬件命令：`/joint_command`，`sensor_msgs/msg/JointState`。
- Mink 臂部目标：`/rm75/joint_target`，`rm75_control_msgs/msg/JointTarget`。
- VR 夹爪目标：`/rm75/gripper_target`，仅由 `rm75_target_mux` 缓存。
- 合并目标：`/rm75/joint_target_merged`，下游目标适配器的唯一输入。
- JTC 轨迹输入：`/rm75_joint_trajectory_controller/joint_trajectory`，
  `trajectory_msgs/msg/JointTrajectory`。

## 使用前提

当前 `fasim-isaac:5.1.0` 只带 Isaac Sim 内嵌 ROS 2 bridge，实测没有
`ros2_control`、`controller_manager`、`colcon` 和 `xacro`，因此本包在当前容器中
只能做源代码/配置门禁，不能宣称已经构建运行。具备完整 ROS 2 Jazzy workspace 后：

1. 安装 `joint_state_topic_hardware_interface`、`controller_manager`、
   `joint_state_broadcaster`、`joint_trajectory_controller` 和 `xacro`。
2. 在总体规划 URDF 的 `<robot>` 内 include `description/rm75_ros2_control.xacro`，
   调用 `rm75_ros2_control` 宏；不要把这段标签直接写进 Isaac USD。
3. 使用 `config/rm75_controllers.yaml` 启动 controller manager，并只启动一个
   `rm75_joint_trajectory_controller` 写入 RM75 articulation。
4. 在启动控制器之前，确认 Isaac 已经在发布 `/joint_states`；硬件接口必须从首次
   状态初始化，防止上电/仿真启动跳动。

当前 FASIM smoke 仍使用 `control/rm75_controller_node.py` 直接输出兼容
`/joint_command`；它和这里的消息/限位语义一致，但不是正式 plugin。目标适配器核心
和 ROS 节点壳已落在 `control/rm75_target_adapter_core.py` 与
`control/rm75_target_adapter_node.py`，会把同一纯 Python 核心的输出转成 JTC 的完整
短轨迹点；它尚未在当前镜像构建安装，下一步用 fake hardware 做 Controller Manager
门禁，再将节点收编到独立 ROS 2 包。

`control/rm75_target_mux_core.py` 与 `control/rm75_target_mux_node.py` 位于目标适配器
上游。它只在收到新鲜 Mink 臂部目标时发布合并消息；VR 的夹爪消息不会单独刷新臂部
watchdog。完整 ROS 2 bringup 时，`control/rm75_target_adapter_node.py` 默认订阅
`/rm75/joint_target_merged`（可用参数显式改回其它测试话题）。

当前单容器兼容闭环的后端入口是
`control/rm75_trajectory_backend_node.py`，订阅
`/rm75_joint_trajectory_controller/joint_trajectory`，发布 `/joint_command`；可用
`scripts/test_rm75_target_pipeline_v002.py` 对 v002 场景做 Isaac+ROS 2 单进程 smoke。

## 来源

- [ROS 2 control Jazzy controller API](https://control.ros.org/jazzy/doc/api/classcontroller__interface_1_1ControllerInterfaceBase.html)
- [Jazzy Joint Trajectory Controller](https://control.ros.org/jazzy/doc/ros2_controllers/joint_trajectory_controller/doc/userdoc.html)
- [Jazzy topic-based hardware](https://control.ros.org/jazzy/doc/topic_based_hardware_interfaces/doc/index.html)
- [Jazzy hardware component API](https://control.ros.org/jazzy/doc/api/classhardware__interface_1_1SystemInterface.html)
