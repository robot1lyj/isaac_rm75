# RM75 冰壶 VR 遥操作架构

状态：Quest 方向、Trigger、静止保持、低延迟手感和 B 已通过操作者验收；同一原始轨迹的
前 50 s 回放已通过，RecorderManager 自动门禁已接入，等待 Quest A live 复验；后 30 s 极端下压
不再作为当前遥操作门禁。

## 决策

- VR 是独立 C++ ROS 2 包 `isaac_vr`；Mink 保持独立包 `rm75_mink_ik`。
- 沿用 OpenArm 的 HTTP `:8080`、直接 WebSocket `:8443`、84 字节 VRP1、最新帧处理和
  增量 mapper；在原预留字节中加入 Quest 右手 A/B 按下沿序号，不改包长，不加入
  HTTPS、WSS、证书或私钥。
- 第一阶段只用 Quest 右手柄。VR 不含 IK，不发布 `/joint_command`。
- 每次进入 XR 时以头部水平前方标定会话 yaw；随后固定采用 WebXR Y-up 到
  `base_footprint` Z-up 的轴映射，不使用上一台设备的绝对朝向。
- `teleop` 只有 trajectory backend 能写 `/joint_command`；Mimic 的
  `record/generate/replay` 后续改为环境 action term 单写，二者不并发。
- 采集 launch 不启动 Mink/trajectory；Isaac Lab runtime 自动加载场景、自动 Play，使用共享
  reset profile 在 episode 边界采样冰壶，并把 mapped pose 转成同步 7D action。
- 同时存在旧、新 Quest 页面时，只有最新 WebSocket 会话能写控制帧；会话切换立即清空
  mapper/button 状态并要求一次 Grip release，旧连接只保留到自行关闭，不能混流。

复用范围和来源提交见
`ros2_ws/src/isaac_vr/UPSTREAM.md` 与 `scripts/validate_isaac_vr.py`。

## 运行数据流

```text
Quest Browser: http://<HOST_LAN_IP>:8080
  │ ws-direct://<HOST_LAN_IP>:8443，VRP1 pose/grip/trigger/A-seq/B-seq
  ▼
isaac_vr_control_node（C++，90 Hz，最新帧）
  ├─ /isaac_vr/right_vr_pose       原始 Quest 位姿
  ├─ /isaac_vr/right_grip_active   grip 状态
  ├─ /isaac_vr/right_mapper_pose   PoseStamped(base_footprint)
  ├─ /rm75/gripper_target          JointTarget(gripper_joint)
  ├─ /isaac_vr/right_gripper_position Float64，采集 runtime 使用
  ├─ /isaac_vr/collection/commit_success  UInt8，A 成功提交
  ├─ /isaac_vr/collection/abort           UInt8，B 放弃重置
  ├─ /isaac_vr/debug/raw_frame            UInt8MultiArray，最新会话原始 VRP1 调试流
  └─ /isaac_vr/input_state         帧计数、年龄、局部耗时
          │
          ├─ mapper pose → rm75_mink_ik → /rm75/joint_target
          └─ gripper target ───────────────────────────────┐
                                                          ▼
                                                  rm75_target_mux
                                                          │
                                              /rm75/joint_target_merged
                                                          ▼
                                              rm75_target_adapter
                                                          │ JointTrajectory
                                                          ▼
                                      rm75_trajectory_backend（唯一写入者）
                                                          │ /joint_command
                                                          ▼
                                                  Isaac PhysX drive
                                                          │ /joint_states
                                                          └─ Mink FK → /rm75/ee_pose
```

上图是普通控制诊断链。正式采集用
`right_mapper_pose/right_gripper_position/A/B → rm75_vr_reset_runtime → Isaac Lab action`
分支，不启动图中的 Mink、mux、adapter 和 trajectory backend。

`raw_frame` 在协议校验且最新会话筛选之后、mapper 之前发布。`vr_signal_tool.py` 把该流和
本机单调到达时间写成 JSONL，并可按同一时间轴从 WebSocket 入口重放，所以一次复现可把
“Quest 原始输入尖峰”和“同一输入在 mapper/IK/PhysX 中抖动”分开。该文件只用于诊断，
不进入 RecorderManager/HDF5，也不成为训练数据。回放默认清除 A/B；回放会暂时取得最新
会话控制权，Quest 需要刷新/重连后再继续人工遥操作。

## 为什么 IK 不塞进 `isaac_vr`

参考项目本身就是 VR mapper 与 Mink IK 两个节点串接。把它们分包不会自动产生明显延迟；
真正影响延迟的是进程切换、DDS 序列化、排队、IK 求解和控制周期。当前分开有三个收益：

1. 同一个 Mink 可接受 VR、脚本或后续 Mimic 目标；
2. VR 协议/网页升级不会改运动学；
3. 可分别测量 WebSocket → mapper、mapper → IK 和 IK → PhysX，故障边界清楚。

第一版保持参考项目的分进程拓扑。`/isaac_vr/input_state` 只报告 WebSocket 接收到 mapper
发布之间的本机耗时，不冒充 Quest 到真实像素的端到端延迟。live 基线超标后，才评估
C++ IK 或 ROS 2 composition；当前 Python Mink 不能直接做 C++ intra-process 通信。

2026-08-27 live 已测得 Quest 输入年龄约 `5.5 ms`、WebSocket 到 mapper 的本机处理最大约
`11.2 ms`，因此“动作方向正确但不跟手”的主要来源不是 DDS 分包，而是原控制 profile 的
`6~12 rad/s²` 保守加速度、mapper 平滑和第二层 `20 ms` 轨迹插值。当前 VR 专用 profile：

- mapper 位置/旋转平滑 `6/8 ms`，Trigger 小变化发送间隔 `30 ms`；
- target adapter/backend 保持 `200 Hz` 计划周期，轨迹时域缩短为 `10 ms`；
- 七轴加速度 `24/24/32/32/32/32/32 rad/s²`，夹爪 `48 rad/s²`；
- 位置/速度边界、逐关节 `0.20 s` watchdog、soft-estop 和 PhysX drive 不变。

该 profile 位于 `config/rm75_teleop_control.yaml`，只由 VR launch 注入，不改变脚本/Mimic
使用的通用控制默认值。官方 Gain Tuner 将 stiffness/damping 归为 articulation drive 的
内环参数；当前静止保持已通过，所以本轮不靠增大 stiffness 处理上层响应慢。

## 安全语义

- 进入 VR 时操作者面对希望定义为机器人 `+X` 的方向。浏览器先把该头部水平前方旋到
  WebXR 标准 `-Z`，再应用 `vr_to_world_rpy_deg=[90,0,-90]`：手柄向前对应机器人 `+X`，
  向右对应机器人 `-Y`，向上对应机器人 `+Z`。只消除 yaw，不把头部俯仰/侧倾带入机器人。
- 第一次按 grip 时用最新 `/rm75/ee_pose` 建锚，第一帧等于当前末端位姿，不跳变；runtime
  只积分后续 mapper 增量，平移/姿态目标最多领先实测末端 `0.08 m / 0.30 rad`，超出的高速
  输入丢弃，避免继续追逐不可达的历史绝对目标。该跟踪窗口随末端移动，不是固定工作球，
  不设置人为 Cartesian 半径或 Z 边界。
- 松 grip 或输入超过 `0.25 s` 后清锚；末端 FK 超过 `0.25 s` 不允许建锚。
- 采集 runtime 对 stale 输入只 PAUSE 并锁存末端目标，关闭自动 episode termination；等待
  任意时长都不 reset，只有新的 B 事件会 reset。
- trigger 只更新夹爪目标，不能单独刷新臂部 watchdog。
- 夹爪单独目标立即穿过 mux；机械臂或夹爪目标超时后，控制器保持最后一次已发送位置，
  不再用受重力/接触影响的测量值反写目标，避免位置驱动目标逐步漂移。
- 只消费最新帧，不在网络恢复后重放积压动作。
- VR action 在 60 Hz physics 上执行，Recorder 逐控制步保留 60 Hz action/state；不能对
  有状态速度 IK 事后每三步抽一帧。viewport 仍可低频渲染，不影响 state-only 同步链。
- 完整运行状态诊断降为 5 Hz，避免逐项 GPU 读回拖慢控制；它只用于回放指标，不改变每个
  physics step 的 action。当前 4060 Ti 本机 GUI 实测约 43 Hz，回放始终保持 `speed=1.0`。
- D-IK 先解平移，再只在平移零空间内解姿态；位置误差大或完整 Jacobian 接近奇异时姿态
  权重可降到零，位置收敛且远离奇异后恢复。`work_ready` 正则使用同一加权任务 Jacobian，
  因而位置优先时能利用七轴多出的冗余远离极限；伪逆使用阻尼形式，避免秩变化时跳变。
  七轴联合增量先做有限值和 soft-limit，再按统一比例缩放到肩
  `(0.015,0.015)`、肘 `(0.012,0.012)`、腕 `(0.006,0.006,0.006) rad/step`，不能逐轴剪切后
  改变末端方向。
- `base_footprint` 的 ROS/Mimic 增量在进入 articulation-root D-IK 前显式变换，导出目标时
  反向变换；当前场景两帧同向，但接口不再依赖这一偶然条件。
- 右 A/B 只在 `未按→按下` 时增加 `uint8` 序号；首帧只建基线，长按不重复，
  `255→0` 可观测，浏览器重载序号回零不会触发幽灵事件。
- runtime 不跨会话按数值去重序号；mapper 已保证一条 ROS 消息对应一个按下沿，因此重连
  后即使第一个 B 恰好复用旧序号也必须生效。
- A/B 只发布中性采集请求；VR 包不 reset USD、不判断任务成功、不写 HDF5。
- B 发布后 mapper 立即清锚；必须观察到新的 Grip release，下一次 press 才能重新建锚。
- 人工 B reset 的机器人参考误差只告警、不退出 Isaac；自动 reset 门禁仍严格比较请求 stone
  root 与实际 root，避免把接触后的 settling 或跨位置 handle pose 变化误判成程序崩溃。
- Grip 第一次有效按下由 runtime 开始 episode；松开只停运动/清锚，不自动 reset。
- 接近冰壶前必须先完成静止、小位移、旋转、松手、断流和软急停门禁。

## 文件入口

- 包：`ros2_ws/src/isaac_vr/`
- RM75 薄适配：`ros2_ws/src/isaac_vr/src/isaac_vr_control_node.cpp`
- 统一 launch：`ros2_ws/src/isaac_vr/launch/isaac_vr.launch.py`
- VR 低延迟参数：`ros2_ws/src/isaac_vr/config/isaac_vr.yaml`、
  `ros2_ws/src/isaac_vr/config/rm75_teleop_control.yaml`
- Mink：`control/rm75_mink_ik.py`、`control/rm75_mink_ik_node.py`
- 目标合并/执行：`control/rm75_target_mux_*`、`rm75_target_adapter_*`、
  `rm75_trajectory_backend_*`
- 实测顺序：`docs/core/03_vr_teleop_readiness.md`
- 原始输入录制/分析/回放：`scripts/vr_signal_tool.py`、`scripts/run_vr_signal_tool.sh`

## 官方依据

- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Sim 5.1 ROS 2 Joint Control](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)
- [Isaac Sim 5.1 Articulation Controller](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html)
- [Isaac Sim 5.1 Gain Tuner](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/ext_isaacsim_robot_setup_gain_tuner.html)
- [NVIDIA Isaac ROS Teleop](https://github.com/NVIDIA-ISAAC-ROS/isaac_ros_teleop)
- [ROS 2 Jazzy Composition](https://docs.ros.org/en/jazzy/p/composition/)
