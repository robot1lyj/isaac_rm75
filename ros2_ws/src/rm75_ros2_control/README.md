# RM75 ROS 2 控制边界

本包定义 RM75 仿真控制的具名关节目标、目标合并、轨迹适配和标准 `ros2_control`（ROS 2 控制框架）配置。
它不复制 Isaac USD，不实现真实机器人硬件接口，也不作为 Mimic 同步数据总线。

## 当前兼容链

```text
rm75_mink_ik / VR gripper
  → rm75_target_mux
  → rm75_target_adapter
  → trajectory_msgs/JointTrajectory
  → rm75_trajectory_backend
  → /joint_command
  → Isaac Sim Action Graph
```

`rm75_target_mux` 只有收到新的机械臂目标时才刷新机械臂心跳；夹爪消息可单独立即输出，但
不会延长过期的机械臂目标。`rm75_target_adapter` 负责关节限位、斜率、watchdog（目标超时检测）
和软急停。
兼容 trajectory backend 对单点轨迹执行短时插值，并发布 Isaac 当前使用的具名
`sensor_msgs/msg/JointState` 命令。

## 标准控制器配置

`config/rm75_controllers.yaml` 和 `description/rm75_ros2_control.xacro` 保留标准
`joint_trajectory_controller` 与 topic-based hardware 的接口定义。当前派生镜像未安装完整
Controller Manager 运行依赖，因此运行时使用上述兼容 backend；这不影响正式 VR 采集，
因为采集由 Isaac Lab 环境直接执行 7D action 并独占 articulation。

## 主要接口

| 接口 | 类型 | 用途 |
| --- | --- | --- |
| `/joint_states` | `sensor_msgs/JointState` | Isaac 仿真关节状态 |
| `/joint_command` | `sensor_msgs/JointState` | Isaac Action Graph 关节命令 |
| `/rm75/joint_target` | `rm75_control_msgs/JointTarget` | Mink 七轴目标 |
| `/rm75/gripper_target` | `rm75_control_msgs/JointTarget` | VR 夹爪目标 |
| `/rm75/joint_target_merged` | `rm75_control_msgs/JointTarget` | 合并后的唯一适配器输入 |
| `/rm75_joint_trajectory_controller/joint_trajectory` | `trajectory_msgs/JointTrajectory` | 标准轨迹边界 |

控制关节为 `joint1..joint7` 与 `gripper_joint`；Scout 轮子不在控制链中。

## 验证

```bash
python3 scripts/validate_rm75_ros2_control.py
python3 -m unittest discover -s tests -p 'test_rm75_*core.py'
```

需要 Isaac 与 ROS 2 的兼容链测试由 `scripts/test_rm75_target_pipeline.py` 执行。正式采集时
不得启动本包的 mux、adapter 或 trajectory backend。

## 参考资料

- [ROS 2 Control Jazzy Controller API](https://control.ros.org/jazzy/doc/api/classcontroller__interface_1_1ControllerInterfaceBase.html)
- [Jazzy Joint Trajectory Controller](https://control.ros.org/jazzy/doc/ros2_controllers/joint_trajectory_controller/doc/userdoc.html)
- [Jazzy Topic-Based Hardware](https://control.ros.org/jazzy/doc/topic_based_hardware_interfaces/doc/index.html)
