# 重启架构：ROS 2-first → Isaac Sim → MimicGen

## 当前结论

这是 2026-08-11 起的唯一新路线。Isaac Sim 固定为 `fasim-isaac:5.1.0`，模型描述和
控制入口统一放在 ROS 2；最终交付不是一次手工抓放，而是能被 MimicGen/robomimic
重复 reset、回放、生成和验收的数据环境。

旧的 FASIM Inspire 抓放脚本、临时约束、旧组合场景和旧 HDF5 导出器保留在仓库中
作为迁移证据，但均标为 legacy，不得作为新功能的默认入口。历史提交不改写。

## 默认部署位置

核心开发服务器为 `isaac4090-manba`（`manba@172.31.7.235`），代码唯一位于
`/home/manba/lyj/isaac_sim`，固定镜像为 `fasim-isaac:5.1.0`。Isaac Sim、ROS 2、
传感器和 MimicGen 的开发与验证默认在该服务器完成；本机仅负责同步代码和备用
检查。ROS 2 description、Isaac Sim 和控制节点优先放在同一个 FASIM 容器内，避免
没有必要的跨容器 DDS 链路。

## 目标数据流

```text
VR teleop / controller / Mink IK (ROS 2)
        │ stable RM75 topics
        ▼
ROS 2 description (URDF expanded from Xacro)
        │ robot_description parameter
        ▼
planning URDF + planning_scene.json
        │ FK / Mink local collision avoidance
        ▼
isaacsim.ros2.urdf  ──► USD asset layers
                          visual / physics / robot config / sensors
                                  │ reference
                                  ▼
                         task scene + fruit props
                                  │
                   ROS 2 bridge: joint, TF, camera, clock
                                  │
                ROS 2 controller / recorder / reset service
                                  ▼
             robomimic-compatible demonstrations + datagen_info
                                  │
                                  ▼
                    MimicGen environment + generated episodes
```

## 分层职责

1. **ROS 2 description**：长期维护 RM75 七轴、OmniPicker 夹爪、D405 固定关节、limits、
   mimic、visual、collision、质量和惯量。Xacro 只在开发机展开；镜像当前没有
   `xacro`/`robot_state_publisher`，所以导入阶段使用已验证的 URDF 和项目 rclpy
   parameter node。阶段 A 的可运行规划基线在
   `models/rm75_scout_planning/`，其中 `base_footprint → Scout → RM75` 是固定链，
   只用 primitive collision，不替代最终真机 description。
2. **Planning model/scene**：规划 URDF 保留小车高度、RM75 安装偏移、夹爪/相机固定
   link 和关节链；`planning_scene.json` 记录底盘/支架/地面/冰壶手柄的简化碰撞盒、
   safety margin、忽略碰撞对和允许的手柄接触对。Scout 第一阶段没有轮子自由度；
   后续移动底盘由 Nav2/底盘控制器单独提供位姿，不让 Mink 一开始同时求轮子和机械臂。
3. **USD asset**：只承载导入结果和 Isaac Sim 必需的 PhysX/Articulation 配置，
   physics layer 与 visual layer 分开；不把水果任务逻辑写进机器人资产。
4. **Task scene**：reference 机器人资产，建立货架、桌面、水果、碰撞、灯光、
   场景相机和末端相机；相机外参固定，不能运行时追踪水果。
5. **ROS 2 control**：Action Graph 发布 `/joint_states`、`/tf`、相机话题并接收
   `/joint_command`；正式 ROS 2 侧采用标准 `joint_trajectory_controller`，上游
   `rm75_target_adapter` 负责目标保持、轨迹平滑、限位、watchdog 和急停；官方
   `joint_state_topic_hardware_interface/JointStateTopicSystem` 只负责标准接口到
   Isaac 话题的传输，PhysX drive 只作为仿真执行端内环。Isaac Sim 的 Python
   controller 只能作为测试工具，不是产品控制入口。当前源包契约位于
   `ros2_ws/src/rm75_ros2_control/`，完整决策见
   `docs/decisions/2026-08-20-rm75-decoupled-control.md`。
6. **MimicGen adapter**：实现环境的 `reset/step`、观测、动作、对象位姿、目标位姿、
   gripper action、subtask signals 和 success；动作到目标位姿的换算必须可逆并逐帧
   验证，不能把远端航点冒充单步控制。

## 当前容器边界

镜像内嵌 Humble/Jazzy ROS 2 runtime，设置同一发行版 bridge 的 `LD_LIBRARY_PATH` 和
`PYTHONPATH` 后，`/isaac-sim/python.sh` 可使用 `rclpy`、常用消息和 DDS；v002 当前
实测统一使用 Jazzy，不能混用 Humble/Jazzy 的库路径。镜像没有 `ros2` CLI、完整的
`ros2_control/controller_manager`、`mink`、`robot_state_publisher`、`xacro`、RViz2
或 MoveIt 2。因此固定基础镜像第一阶段仍用单个 FASIM 容器做 ROS 2 bridge 和最小 smoke test，
先实现与正式 `ros2_control` 相同的 RM75 控制契约；具备完整 ROS 2 workspace 后再
启用 `joint_state_topic_hardware_interface`/Controller Manager，不擅自重建当前镜像。
Mink 节点的模型和坐标契约已经落在 `ros2_ws/src/rm75_mink_ik/`，但实际求解仍需要
在派生 FASIM 镜像中使用兼容的 `mujoco` 与 `mink` Python 依赖；定义见
`docker/Dockerfile.fasim-isaac-rm75`，本机与 4090 的模型/零误差 QP 门禁已经通过。
基础镜像仍没有 `ros2_control/controller_manager`，因此这不等于正式 ROS 2 控制器闭环。

## 实施阶段和门禁

当前执行位置（2026-08-21）：A 的静态描述/规划基线已完成但标定未闭合，B/C/D 的
控制核心、Mink、VR 输入和目标合并源码门禁已完成；下一步进入 E 的完整 ROS 2
Controller Manager/fake hardware 与 Isaac 后端接线。VR+Mink+Isaac 真实 ROS 闭环和
MimicGen 录制仍未验收。

### A. 描述包与规划场景（静态完成，标定未闭合）

取得 RM75 权威 URDF/Xacro；保留 `models/rm75_scout_planning/` 的固定 Scout 总体规划
模型；为 OmniPicker、D405 和真实 mesh URI 添加项目描述；展开后检查 link/joint 名称、
单位、limits、mimic、安装高度和 `robot_description`。第一版静态门禁：

```bash
python3 scripts/validate_rm75_scout_planning.py
```

joint7 的 USD/官方 Xacro 原点差异在校准前必须保持显式记录，不能静默覆盖。

### B. ROS 2 导入

用项目 rclpy parameter node 提供 `robot_description`，启用
`isaacsim.ros2.urdf`，执行 `File > Import from ROS 2 URDF Node`，把生成 USD 保存
到独立资产目录。导入后运行 Asset Validator，并检查 articulation root、碰撞、
质量/惯量、drive 和关节方向。

### C. ROS 2 控制

先单关节低速命令，再七轴同步，再夹爪开合；确认 `/joint_states`、`/tf`、相机 RGB
和 clock。每次控制修改都要有停止/复位路径和真实渲染验收。

VR 输入固定由 `rm75_vr_teleop` 结束在中性 ROS 2 目标：Quest/WebXR 的 VRP1/WebSocket
先经过握把锚定和断流保护，发布 `/rm75/ee_target`（以及夹爪支路
`/rm75/gripper_target`），不直接写 `/joint_command`。Mink 接入顺序固定为：
`/joint_states` → `/rm75/ee_target` →
`control/rm75_mink_ik_node.py` → `/rm75/joint_target`；VR 夹爪的
`/rm75/gripper_target` 只作为缓存输入 → `rm75_target_mux` → `/rm75/joint_target_merged` →
`control/rm75_target_adapter_node.py` → 标准 JTC → Isaac `/joint_command`。Mink 不得
绕过目标适配器直接写仿真话题。

### D. 数据环境

机器人、道具、目标和相机路径固定；reset 必须可重复。录制字段统一为
`obs/actions/rewards/dones/datagen_info`，每集成功信号和 subtask 信号只能按定义跳变。

### E. MimicGen

为 Isaac Sim 写 robomimic `EnvBase`/MimicGen interface 包装；把 ROS 2 action 映射
到仿真 step，把仿真状态映射到 `eef_pose`、`object_poses` 和目标位姿。先回放一集
源示教，再生成一集，最后批量生成并检查碰撞、成功率和字段完整性。

## 暂不做

- 不继续扩展旧 Inspire 临时约束抓放流程。
- 不把旧 `isaac_sim_raw` HDF5 宣称为官方 MimicGen 数据集。
- 不在没有 URDF/Xacro 权威来源时凭 USD 层级反推控制模型。
- 不在当前镜像中擅自安装或重建 MoveIt 2；依赖方案另立功能提交。
