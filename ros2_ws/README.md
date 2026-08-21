# RM75 ROS 2 workspace sources

这里保存项目自己的 ROS 2 包源代码，代码进入主仓库并通过 Git 同步；构建产物不入 Git。

当前包：

- `rm75_control_msgs`：仿真和真机共用的中性关节目标消息。
- `rm75_ros2_control`：正式 `ros2_control` bringup 契约；使用标准
  `joint_trajectory_controller` 加官方 Jazzy topic hardware，把控制接口映射到
  Isaac 的 `/joint_command` 与 `/joint_states`；同时安装目标合并器，把 Mink 臂部
  目标与 VR 夹爪目标合并成唯一的 `/rm75/joint_target_merged` 输入，并提供当前
  FASIM 缺少 Controller Manager 时使用的 trajectory backend 兼容节点。
- `rm75_mink_ik`：独立于 Isaac Sim/硬件的 Mink differential-IK 参数和 ROS 2 接口；
  求解器代码在 `control/rm75_mink_ik.py`，节点 shell 在
  `control/rm75_mink_ik_node.py`，输出中性的 `/rm75/joint_target`。
- `rm75_vr_teleop`：Quest/WebXR 的 84 字节 VRP1/WebSocket 输入层；输出
  `/rm75/ee_target` 和 `/rm75/gripper_target`，不直接写 Isaac `/joint_command`。

构建需要完整的 ROS 2/`colcon` 环境。当前 `fasim-isaac:5.1.0` 只有 Isaac Sim 内嵌
bridge runtime，没有 `ros2_control`/`controller_manager`，所以不能在当前镜像中把这份
workspace 当作已构建产品。FASIM 第一阶段继续使用 `control/rm75_controller_node.py`
和 `sensor_msgs/msg/JointState` 兼容话题；具备完整 ROS 2 环境后再在此 workspace 构建。

正式配置入口：`src/rm75_ros2_control/config/rm75_controllers.yaml` 和
`src/rm75_ros2_control/description/rm75_ros2_control.xacro`。本阶段只完成源包和静态
门禁，尚未把当前 FASIM 兼容桥宣称为 `controller_manager` plugin。

Mink 配置入口：`src/rm75_mink_ik/config/rm75_mink.yaml`。固定基础镜像没有
`mink`/`mujoco` 运行依赖；派生镜像定义在
`docker/Dockerfile.fasim-isaac-rm75`，已完成模型、坐标和配置门禁，但在派生镜像实际
构建并通过运行门禁前，不把 Mink 求解运行写成已验证结果。
