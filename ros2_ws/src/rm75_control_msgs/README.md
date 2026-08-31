# rm75_control_msgs

`JointTarget.msg` 是 RM75 上层 IK、VR、MimicGen 和 ROS 2 control controller 共用的
中性目标接口：

```text
std_msgs/Header header
string[] joint_names
float64[] position
float64[] velocity
float64[] acceleration
builtin_interfaces/Duration minimum_duration
```

消息只描述目标，不绑定 Isaac、RealMan SDK 或 OpenArm。仿真兼容阶段可以由
`sensor_msgs/msg/JointState` 转换；Quest 采集之外的控制链由 `rm75_controller` 直接订阅它。

构建验证（需要完整 ROS 2 环境）：

```bash
cd ros2_ws
source /opt/ros/<distro>/setup.bash
colcon build --packages-select rm75_control_msgs
```
