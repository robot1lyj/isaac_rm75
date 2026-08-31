# isaac_vr

`isaac_vr` 是 Quest 到 RM75 仿真控制链的 ROS 2 输入包。ROS 2（Robot Operating System 2）
在这里负责仿真消息传输；VRP1 是本项目固定的 84 字节 VR
输入帧格式；本包保留 OpenArm 的 WebXR、直接 WebSocket、最新帧处理和增量位姿映射，并在 VRP1 预留字节中
加入 Quest A/B episode 边界。

默认链路：

```text
Quest HTTP :8080 -> VRP1 WebSocket :8443
  -> /isaac_vr/right_mapper_pose -> rm75_mink_ik
  -> /rm75/joint_target -> mux -> adapter -> Isaac /joint_command
```

夹爪独立发布 `/rm75/gripper_target`，再由同一个 mux 合并；`isaac_vr` 和 Mink 都不直接
写 `/joint_command`。`/isaac_vr/input_state` 是 JSON 状态，包含接收/消费帧数、输入
年龄、A/B 事件计数和 WebSocket 接收到 mapper 发布的本机耗时。该耗时不包含 Quest 显示、DDS、IK、
PhysX 或渲染延迟，完整端到端数据必须在本机 4060 Ti live 测试中测量。

Quest 右手 A 的按下沿序号发布到
`/isaac_vr/collection/commit_success`；右手 B 发布到
`/isaac_vr/collection/abort`。两者都是 `std_msgs/msg/UInt8`；VR 节点不直接操作
RecorderManager 或仿真 reset。

统一启动命令和 Quest 设置见项目的 `docs/core/02_vr_collection.md`。
