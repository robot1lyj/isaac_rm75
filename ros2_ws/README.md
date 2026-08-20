# RM75 ROS 2 workspace sources

这里保存项目自己的 ROS 2 包源代码，代码进入主仓库并通过 Git 同步；构建产物不入 Git。

当前包：

- `rm75_control_msgs`：仿真和真机共用的中性关节目标消息。

构建需要完整的 ROS 2/`colcon` 环境。当前 `fasim-isaac:5.1.0` 只有 Isaac Sim 内嵌
bridge runtime，没有 `ros2_control`/`controller_manager`，所以不能在当前镜像中把这份
workspace 当作已构建产品。FASIM 第一阶段继续使用 `control/rm75_controller_node.py`
和 `sensor_msgs/msg/JointState` 兼容话题；具备完整 ROS 2 环境后再在此 workspace 构建。
