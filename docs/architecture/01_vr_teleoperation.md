# 01 VR 遥操作架构

## 1. 设计边界

- `isaac_vr` 负责 Quest/WebXR 输入、坐标映射和 A/B 采集事件，不执行 IK 或写入机器人关节；
- `rm75_mink_ik` 保持为独立诊断组件，便于复用和隔离故障；
- Quest 采集由 Isaac Lab 环境统一处理 reset、action、PhysX step 和 Recorder；
- 协议沿用 84 字节 VRP1（项目使用的 84 字节 VR 输入帧格式），在预留字节中记录右手 A/B 按下沿序号，
  不传输证书或私钥；
- 连接管理保留最新 WebSocket 会话和输入帧；重连后重新执行 Grip 松开再按下。

OpenArm 复用范围见 `ros2_ws/src/isaac_vr/UPSTREAM.md`。

## 2. 数据流

```text
Quest Browser
  → HTTP :8080 / WebSocket :8443
  → isaac_vr_control_node（最新帧与坐标映射）
  → right_mapper_pose / gripper_position / A / B
  → rm75_vr_reset_runtime（reset、7D action、采集状态机）
  → Isaac Lab action manager
  → PhysX articulation
  → RecorderManager（60 Hz 同步记录）
```

普通控制诊断可使用：

```text
isaac_vr → Mink → target mux → target adapter → trajectory backend → PhysX
```

两条链不要同时运行。Quest 采集进程每秒检查 ROS 图；发现外部目标或 `/joint_command` 写入者
时停止。

## 3. ROS 2 接口

| 话题 | 类型与用途 |
| --- | --- |
| `/isaac_vr/right_vr_pose` | Quest 原始右手位姿 |
| `/isaac_vr/right_grip_active` | Grip 状态 |
| `/isaac_vr/right_mapper_pose` | `base_footprint` 坐标系下的映射位姿 |
| `/isaac_vr/right_gripper_position` | 采集运行时使用的夹爪目标 |
| `/isaac_vr/collection/commit_success` | A 键确认事件 |
| `/isaac_vr/collection/abort` | B 键放弃事件 |
| `/isaac_vr/debug/raw_frame` | 最新会话的协议调试帧，不进入训练数据 |
| `/isaac_vr/input_state` | 帧计数、输入年龄和本机处理耗时 |

`vr_signal_tool.py` 可记录和重放原始调试帧，用于区分 Quest 输入异常与 mapper、IK 或 PhysX
执行异常。诊断文件不进入 Recorder 或 HDF5。

## 4. 控制与安全约束

- 进入 XR 时以头部水平方向标定机器人 `+X`，不引入头部俯仰和侧倾；
- 第一次有效 Grip 按下使用当前末端位姿建立锚点，避免初始跳变；
- 平移和姿态目标最多领先实测末端 `0.08 m / 0.30 rad`；
- 输入超过 `0.25 s` 未更新时暂停并锁存末端目标，不自动 reset；
- Trigger 只更新夹爪目标，不刷新机械臂 watchdog；
- 60 Hz physics step 与 Recorder 记录保持同步，不对有状态速度 IK 轨迹离线降采样；
- A/B 只发布采集请求，VR 节点不修改 USD、不判断任务成功、不写 HDF5；
- B 事件后清除锚点，reset 完成且 Grip 重新武装后才能继续控制。

七轴 D-IK（differential inverse kinematics，微分逆运动学）以位置任务优先，并在零空间中
执行姿态与 `work_ready` 正则。关节增量先做有限值和软限位检查，再统一缩放，避免逐轴裁剪
改变末端运动方向。

## 5. 关键文件

- ROS 2 包：`ros2_ws/src/isaac_vr/`
- 控制节点：`ros2_ws/src/isaac_vr/src/isaac_vr_control_node.cpp`
- 启动文件：`ros2_ws/src/isaac_vr/launch/isaac_vr.launch.py`
- VR 配置：`ros2_ws/src/isaac_vr/config/`
- 采集运行时：`scripts/run_rm75_vr_reset_runtime.py`
- Quest 采集入口：`scripts/run_rm75_vr_collection.sh`

## 官方依据

- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Sim 5.1 ROS 2 Joint Control](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)
- [Isaac Sim 5.1 Articulation Controller](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html)
- [ROS 2 Jazzy Composition](https://docs.ros.org/en/jazzy/p/composition/)
