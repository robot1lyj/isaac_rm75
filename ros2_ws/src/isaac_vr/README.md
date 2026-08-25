# isaac_vr

`isaac_vr` 是 Quest 到 RM75 仿真控制链的 ROS 2 输入包。它原样复用 OpenArm 的 WebXR、
84 字节 VRP1、直接 WebSocket、最新帧处理和增量位姿映射，只用一个 C++ 薄节点完成
RM75 单臂话题适配。

默认链路：

```text
Quest HTTP :8080 -> VRP1 WebSocket :8443
  -> /isaac_vr/right_mapper_pose -> rm75_mink_ik
  -> /rm75/joint_target -> mux -> adapter -> Isaac /joint_command
```

夹爪独立发布 `/rm75/gripper_target`，再由同一个 mux 合并；`isaac_vr` 和 Mink 都不直接
写 `/joint_command`。`/isaac_vr/input_state` 是 JSON 状态，包含接收/消费帧数、输入
年龄和 WebSocket 接收到 mapper 发布的本机耗时。该耗时不包含 Quest 显示、DDS、IK、
PhysX 或渲染延迟，完整端到端数据必须在 4090 live 测试中测量。

统一启动命令和 Quest 设置见项目的 `docs/core/03_vr_teleop_readiness.md`。
