# RM75 速度 IK 改造计划

状态：V1~V4 已完成，V5 Quest 人工验收待执行。用户决定不提供运行时模式切换，只通过
Git 管理回退。

改造前稳定基线：`f732842 修复：提升VR跟随与夹爪接触稳定性`。速度 IK 直接替换当前
position D-IK；需要回退时对速度 IK 的独立提交执行 `git revert`，不增加运行参数或双实现。

## 1. 要解决的问题

当前链路每个物理步都根据“末端目标和实测末端的位姿误差”求一个关节位置步进，再用
`(q_target-q_measured)/dt` 生成受限的速度前馈。它已经稳定，但仍有两类滞后：

1. 关节速度来自位置步进的结果，不是直接根据手柄运动速度求解，启动和换向会晚一拍；
2. 每步都从实测关节位置重新生成位置目标，PhysX 尚未追上的部分会影响下一次求解，容易把
   任务空间速度压小。

本计划把臂部控制改成闭环速度 IK：从 VR 目标轨迹得到期望末端 twist，求出七轴 `qdot`，
再以固定物理步长积分成连续 `q_ref`。这不是把机械臂改成无位置保持的“纯速度电机”。

## 2. 固定边界

- Quest/ROS mapper、1.5 倍平移和旋转比例、Grip 重锚、Trigger、A/B 语义不变。
- `0.08 m / 0.30 rad` 移动领先窗口和 `EEF z >= -0.055 m` 地面净空不变。
- Isaac Lab 对外 action 继续是 7D relative EEF pose + gripper，Recorder/Mimic 数据格式不变。
- 60 Hz physics/control 和单一 articulation writer 不变；源示教按 60 Hz 原样记录，避免
  丢失有状态速度 IK 的中间控制步。
- 夹爪继续用现有 BinaryJointPositionAction；速度 IK 只改 RM75 的 `joint1..joint7`。
- 第一版不改 USD、碰撞、质量、摩擦、effort limit 和现有 drive gains。
- 不增加固定工作球，不追逐已被领先窗口丢弃的历史手柄位移。

## 3. 推荐控制结构

```text
Quest 90 Hz mapped pose
  -> IncrementalPoseServo：生成有界末端目标 T_ref
  -> 目标轨迹差分：V_ff = delta(T_ref) / dt
  -> 位姿闭环：V_cmd = V_ff + Kp * pose_error(T_measured, T_ref)
  -> 平移优先的阻尼速度 IK：qdot_task
  -> 七轴零空间 work_ready + 关节限位速度屏障
  -> 保持方向的统一速度缩放：qdot_cmd
  -> q_ref[k+1] = q_ref[k] + qdot_cmd * physics_dt
  -> PhysX position target = q_ref，velocity target = qdot_cmd
```

这里保留 position target 是有意的。Isaac Sim 5.1 的隐式 drive 同时根据位置误差和速度误差
产生作用力；如果把 stiffness 设为零才会成为纯速度 drive。纯速度 drive 对静止抗重力、夹住
把手后的保持和断流持位更不利，因此不作为第一版方案。

## 4. 速度 IK 数学约定

### 4.1 末端速度命令

- 平移前馈：由连续两个 `T_ref` 的位置差除以实际 physics `dt` 得到，不使用写死的 60 Hz
  假时间。
- 旋转前馈：用连续目标旋转的相对旋转取 axis-angle，再除以 `dt`；先做最短旋转和有限值检查。
- 闭环校正：位置误差和旋转误差分别乘独立增益，并分别限制最大线速度和角速度。
- Grip 首帧、reset 后首帧、输入 stale 后重新按下的首帧，前馈强制为零，避免差分尖峰。
- 松 Grip 或输入 stale 时，手柄前馈立即清零，但 `T_ref` 和 `q_ref` 保持；机械臂只完成已经
  接受的短距离闭环收敛，不自动 reset。

初始候选范围只用于首轮扫参，不在计划阶段冻结最终数字：

| 参数 | 初始候选 | 作用 |
| --- | --- | --- |
| 最大线速度 | `0.25~0.40 m/s` | 限制末端平移命令 |
| 最大角速度 | `0.8~1.5 rad/s` | 改善腕部旋转但避免突然翻腕 |
| 位置闭环增益 | `4~8 s^-1` | 消除目标与实测位置误差 |
| 旋转闭环增益 | `3~6 s^-1` | 消除姿态误差 |
| 目标速度低通 | `15~25 Hz` 或关闭 | 只抑制差分噪声，不平滑正常位姿 |

### 4.2 七轴分层求解

沿用当前已经通过回放的“平移优先”原则，而不是一次性对 6D Jacobian 做逐轴裁剪：

1. 用阻尼最小二乘求 `qdot_position = Jp# * v_position`；
2. 在平移零空间中求姿态速度，位置误差大或 Jacobian 接近奇异时连续降低姿态权重；
3. 在最终任务 Jacobian 的零空间中加入 `work_ready` 姿态速度；
4. 在接近 soft joint limit 时加入远离限位的连续速度屏障，不在越界后才硬裁剪；
5. 对合成后的七轴速度按同一个比例缩放到各关节速度上限，保持 IK 方向；禁止逐轴独立截断
   后改变末端运动方向。

求解器继续使用阻尼伪逆。首版不引入 PINK/QP、碰撞梯度或新的 URDF 依赖，避免同时改变
求解器、模型和执行器三个变量。以后如需底盘避障，再在通过验收的速度控制核上单独增加约束。

### 4.3 关节参考积分

- `q_ref` 在 reset 时从实测关节位置初始化，在 action term reset 时清空所有速度历史。
- 每步用真实 `physics_dt` 积分，不从 wall-clock 或 ROS 消息间隔积分。
- 积分前限制 `qdot`，积分后校验 `q_ref` 位于带 margin 的 soft limit 内。
- 若 `q_ref-q_measured` 超过按关节配置的最大跟踪误差，只暂停继续拉远，不能把整个未完成目标
  永久积压；恢复后从当前安全参考继续。
- 若 Jacobian、pose error、`qdot` 或 `q_ref` 出现非有限值，本步命令速度为零并保持上一个安全
  `q_ref`，同时给出可读错误原因。
- 位置和速度目标必须在同一 physics step 写入；禁止另一个 ROS/Graph writer 同时写关节。

## 5. 代码落点与兼容策略

速度求解核心保持纯 Torch，现有 action term 直接改造成速度积分实现：

| 文件 | 计划改动 |
| --- | --- |
| `action_codec.py` | 新增纯张量的 target-twist、速度分层 IK、统一限速和积分函数 |
| `posture_ik_action.py` | 原 action term 直接维护 `T_ref`、`q_ref`、上一目标和诊断状态 |
| `env_cfg.py` | 直接使用速度 IK 参数，不保留 position/velocity 双配置 |
| `run_rm75_vr_reset_runtime.py` | 直接覆盖当前唯一速度 IK 参数，不增加模式参数 |
| `vr_signal_tool.py` | 增加目标/实际末端速度的时延、换向和停止响应指标 |
| `tests/` | 数学、状态切换、限位、奇异位、积分和回退测试 |

action term 对 Recorder 仍暴露同一 7D action。速度前馈来自环境同步接收到的目标序列，不把
ROS 时间戳或 Quest 原始帧写入策略 action，所以旧示教、回放和后续 Mimic 不需要改字段。

## 6. 分阶段实施与门禁

### V0：冻结基线和轻量测量

- 固定 `f732842` 为改造前基线，保留其配置和前 50 s 原始 VRP1 轨迹。
- 默认 live 状态降到轻量低频；验收模式在 GPU 上缓存每 physics step 的目标/实测 EEF、
  `q/qdot/q_ref/qdot_cmd`，结束时一次性读回，避免逐步 GPU→CPU 同步拖慢控制。
- 用同一前 50 s 轨迹先测出 position D-IK 的任务空间时延、停止响应和换向响应，作为 A/B
  对照；不把当前 5 Hz 状态话题当作毫秒级延迟真值。

门禁：不改变控制输出；基线轨迹结果和 `f732842` 的稳定结论一致。

### V1：纯数学速度 IK（已完成，`fd844f3`）

- 实现目标 pose 差分、闭环 twist、平移优先 DLS、姿态权重、零空间姿态、关节限位屏障、
  统一限速和 `q_ref` 积分。
- 所有函数不依赖 Isaac runtime，先用 CPU tensor 单测，再覆盖 CUDA tensor 的形状和批量语义。

门禁：零输入严格为零；恒速输入方向正确；奇异 Jacobian 无 NaN/突跳；限位附近速度只朝安全
方向；七轴统一缩放保持任务方向；60 Hz 积分结果可重复。

### V2：接入唯一 action term（已完成）

- 用速度 IK 直接替换现有 action term，保持类入口和 7D action 契约不变。
- 先通过静态导入、reset-only headless 和无输入保持，排除 frame、关节顺序、quaternion
  方向及 `dt` 错误；失败就 revert 本阶段提交。

门禁：所有输出有限；关节顺序固定为 `joint1..joint7`；末端速度与目标速度主要同向；
reset、Grip 重锚、松手和 stale 都不产生首帧尖峰。

### V3：无接触执行门禁（已完成）

- 使用唯一 runtime 入口启动新的速度 IK action term。
- 依次测试：静止 10 s、小幅 `+/-X`、`+/-Y`、`+/-Z`、单轴腕部旋转、连续换向、松 Grip
  持位、断流持位、B reset 和 reset 后 Grip 重武装。
- 第一轮保持当前 drive gains 和 effort limits，只调 task-space 增益、速度上限和阻尼。

门禁：无关节越限、非有限值、持续 effort 饱和、下坠或 reset 跳变；静止 10 s 保持现有
`EEF <0.5 mm / 任一臂关节 <0.002 rad` 标准；各方向映射不变。

### V4：前 50 s 确定性 A/B 回放

- `f732842` 的 position 基线结果和当前 velocity 结果使用同一输入、同一 speed=1、同一
  场景/reset 和相同采样方式。
- 至少比较：控制有效频率、target→actual 的 p50/p95 时间滞后、方向余弦、停止后残余速度、
  换向时间、最大关节速度、跟踪误差、effort 连续饱和、接触力和冰壶位移。

放行规则：安全指标不得退化；方向同向率不低于当前约 `90%`；时间滞后相对 position 基线
至少改善 `20%`，否则不因“看起来快一点”切默认。若提高速度只换来持续饱和或振荡，回到
V1 调 task-space 增益/限速，不提高 stiffness 掩盖问题。

### V5：Quest live 人工验收

- 空载完成跟手、急停手、反向、腕部旋转和长时间保持。
- 再做低速近地面与轻触把手；第一阶段任务不要求推动冰壶。
- 操作者明确确认“起步、连续运动、换向和停手”均优于基线后，才进入 Recorder。

门禁：B 和 Trigger 继续通过；无抖动、乱甩、穿地、夹爪控制回归；8 GB 本地 GUI 无新增
OOM。人工验收未通过时 revert 速度 IK 提交，回到 `f732842` 行为。

### V6：进入 Recorder

- 更新稳定参数、运行日志和问题日志，再进行 RecorderManager 的 A 成功写盘/B 放弃流程。
- 数据 action 契约不变，因此只需验证新控制器下采集的 HDF5 可重开和确定性回放。

## 7. 首轮明确不做

- 不把 Physics drive 改成 `stiffness=0` 的纯速度模式。
- 不加入 30~50 ms 手柄预测；先量出速度 IK 本身的改善，避免预测与控制器同时调参。
- 不把 Mink ROS 节点插入同步采集 step，不增加 DDS 往返。
- 不引入新的全局规划、碰撞规避或底盘运动。
- 不用更高 stiffness、取消 effort limit 或关闭关节/地面安全边界换取表面上的响应速度。

如果 V4 后剩余延迟主要来自 90 Hz 输入到 60 Hz physics 的相位差，可再单独评审一个
`35 ms`、最大 `15 mm / 4 deg` 的短预测层；它必须能在停手时立即衰减，且单独做 A/B。

## 8. 失败回退和提交边界

- V0、V1、V2、V3/V4、V5/V6 分别形成独立中文提交，不把调参和 Recorder 混在一起。
- 每阶段先执行直接相关的单测/回放和 `git diff --check`，再提交并推送 `origin/main`。
- 任一执行阶段失败，对对应速度 IK 提交执行 `git revert`，不使用 `git reset --hard`。
- 需要复核历史行为时，以 `f732842` 为稳定参考点，不需要重置或改写 Git 历史。

## 9. 官方依据

- [Isaac Lab 2.3.2 Differential IK Controller](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.controllers.html)：官方 D-IK 根据 pose change 求
  `delta q` 并返回关节位置目标，支持 pinv/SVD/transpose/DLS；frame 一致性由使用方保证。
- [Isaac Lab 2.3.2 Manager Action API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.mdp.html)：官方
  `DifferentialInverseKinematicsActionCfg` 定义 joint/body/offset/scale/controller 边界。
- [Isaac Sim 5.1 Articulation Controller](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html)：仿真执行器支持 joint position、velocity 和 effort
  命令，并要求命令顺序与 joint names/indices 一致。
- [Isaac Sim 5.1 Gain Tuner](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/ext_isaacsim_robot_setup_gain_tuner.html)：隐式 drive 的 stiffness/damping 分别作用于位置和速度误差；
  stiffness 为零才是纯 velocity drive，max force 会钳制最终作用力。
- [NVIDIA Isaac Teleop RobotIKController](https://github.com/isaac-sim/IsaacSim/blob/main/source/extensions/isaacsim.replicator.teleop/docs/Overview.md)：官方当前遥操作架构明确区分 position-based D-IK 和
  velocity-space IK with position integration。本项目只借鉴这种控制分层，不迁移其
  CloudXR/Recorder 栈，也不把它误称为 Isaac Sim 5.1 内置接口。
