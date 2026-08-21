# `rm75_vr_teleop`

这是 RM75 的 ROS 2-first VR 输入层，迁移自真机仓库的 VRP1/WebXR 传输和握把锚定
语义，但不迁移 OpenArm authority、DM-MC02、Piper/CAN 或硬件控制代码。

```text
Quest/WebXR --84-byte VRP1/binary WebSocket--> rm75_vr_teleop
    ├── /rm75/ee_target       geometry_msgs/msg/PoseStamped
    │                              ↓ rm75_mink_ik
    │                         /rm75/joint_target
    └── /rm75/gripper_target  rm75_control_msgs/msg/JointTarget (gripper_joint only)
```

## 输入边界

- WebSocket 默认监听 `0.0.0.0:8443`，只接受未分片、带 mask 的二进制 WebSocket 帧；
  payload 必须是 84 字节 `VRP1`。
- `ee_pose_topic`（默认 `/rm75/ee_pose`）由仿真或真机后端提供当前末端位姿；它是
  握把锚点的测量输入，不是 VR 节点自己做 FK；超过 `ee_pose_timeout_sec` 的旧位姿
  不会被用来建立新锚点。
- `controller_side` 默认 `right`，RM75 单臂阶段只消费一个控制器。
- 第一次按住 grip 会把当前手柄位姿锚定到当前 `ee_pose`；之后只发布增量目标。松手
  经过 debounce 或输入超过 `input_timeout_sec` 后清除锚点并停止发布位姿。
- trigger 在 0.05 以下映射为开爪 `0.85`，0.50 以上 snap 为闭爪 `0.0`，中间线性
  插值；小变化限频，大幅闭合立即发送。

VR 节点只发布中性 ROS 2 目标，不发布 Isaac `/joint_command`。`/rm75/gripper_target`
是为后续单写入者 mux 保留的夹爪支路；接入正式 JTC 前不能启动第二个节点直接抢写
`/joint_command`。

## 启动

```bash
source /opt/ros/jazzy/setup.bash
source /opt/rm75/ros2_ws/install/setup.bash
ros2 launch rm75_vr_teleop rm75_vr.launch.py
```

在 Quest 浏览器打开安装后的 `web/index.html`（或由任意静态服务器提供），将直连地址
设置为 `ws://<4090-IP>:8443`。浏览器页面只负责采集 WebXR 手柄并发送 VRP1；IK、
控制器和 Isaac 适配器仍在 ROS 2 中运行。

## 与当前 Mink/控制器的关系

`/rm75/ee_target` 由 `rm75_mink_ik` 消费，Mink 输出 `/rm75/joint_target` 后再进入
`rm75_target_adapter`/标准 JTC。VR 层与 Mink、PhysX drive 和 RealMan SDK 解耦，便于
切换仿真/真机后端及后续 MimicGen 录制。
