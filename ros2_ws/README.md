# RM75 ROS 2 工作区

本目录保存项目 ROS 2（Robot Operating System 2）包源码。构建产物由派生镜像生成，不进入 Git。

| 包 | 职责 |
| --- | --- |
| `isaac_vr` | Quest/WebXR 输入、VRP1 协议、坐标映射和 A/B 采集事件 |
| `rm75_control_msgs` | 上层 IK、夹爪与控制适配共用的关节目标消息 |
| `rm75_mink_ik` | Mink differential IK 的 ROS 2 参数和节点入口 |
| `rm75_ros2_control` | 标准 JointTrajectory、目标合并和仿真控制边界配置 |

派生镜像在 Jazzy 构建阶段编译工作区，并将 `/opt/ros/jazzy` 与合并安装目录复制到最终
Isaac Sim 容器。镜像包含 `isaac_vr`、`rm75_mink_ik` 运行节点和相关 Python 依赖。

Quest 数据采集只启动 `isaac_vr` 映射功能，由 Isaac Lab 环境写入机器人状态。Mink、目标
合并器和 trajectory backend 仅用于普通控制诊断，不要与 Quest 采集运行时同时启动。

关键配置：

- `src/isaac_vr/config/isaac_vr.yaml`
- `src/isaac_vr/config/rm75_teleop_control.yaml`
- `src/rm75_mink_ik/config/rm75_mink.yaml`
- `src/rm75_ros2_control/config/rm75_controllers.yaml`
- `src/rm75_ros2_control/config/rm75_target_mux.yaml`

统一运行方式见 [`docs/core/02_vr_collection.md`](../docs/core/02_vr_collection.md)，架构见
[`docs/architecture/01_vr_teleoperation.md`](../docs/architecture/01_vr_teleoperation.md)。
