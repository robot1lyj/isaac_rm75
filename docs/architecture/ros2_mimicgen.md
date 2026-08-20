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
ROS 2 description (URDF expanded from Xacro)
        │ robot_description parameter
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

1. **ROS 2 description**：RM75 七轴、OmniPicker 夹爪、D405 固定关节、limits、
   mimic、visual、collision、质量和惯量。Xacro 只在开发机展开；镜像当前没有
   `xacro`/`robot_state_publisher`，所以导入阶段使用已验证的 URDF 和项目 rclpy
   parameter node。
2. **USD asset**：只承载导入结果和 Isaac Sim 必需的 PhysX/Articulation 配置，
   physics layer 与 visual layer 分开；不把水果任务逻辑写进机器人资产。
3. **Task scene**：reference 机器人资产，建立货架、桌面、水果、碰撞、灯光、
   场景相机和末端相机；相机外参固定，不能运行时追踪水果。
4. **ROS 2 control**：Action Graph 发布 `/joint_states`、`/tf`、相机话题并接收
   `/joint_command`；ROS 2 节点负责动作、reset、阶段状态和成功判定。Isaac Sim
   的 Python controller 只能作为测试工具，不是产品控制入口。
5. **MimicGen adapter**：实现环境的 `reset/step`、观测、动作、对象位姿、目标位姿、
   gripper action、subtask signals 和 success；动作到目标位姿的换算必须可逆并逐帧
   验证，不能把远端航点冒充单步控制。

## 当前容器边界

镜像内嵌 Humble/Jazzy ROS 2 runtime，设置同一发行版 bridge 的 `LD_LIBRARY_PATH` 和
`PYTHONPATH` 后，`/isaac-sim/python.sh` 可使用 `rclpy`、常用消息和 DDS；v002 当前
实测统一使用 Jazzy，不能混用 Humble/Jazzy 的库路径。因此
第一阶段模型导入与最小 ROS 2 控制使用单个 FASIM 容器。镜像没有 `ros2` CLI、
`robot_state_publisher`、`xacro`、RViz2、MoveIt 2；MoveIt 2 是后续独立依赖决策，
不能假定它已经存在。

## 实施阶段和门禁

### A. 描述包

取得 RM75 权威 URDF/Xacro；为 OmniPicker、D405 和真实 mesh URI 添加项目描述；
展开后检查 link/joint 名称、单位、limits、mimic 和 `robot_description`。

### B. ROS 2 导入

用项目 rclpy parameter node 提供 `robot_description`，启用
`isaacsim.ros2.urdf`，执行 `File > Import from ROS 2 URDF Node`，把生成 USD 保存
到独立资产目录。导入后运行 Asset Validator，并检查 articulation root、碰撞、
质量/惯量、drive 和关节方向。

### C. ROS 2 控制

先单关节低速命令，再七轴同步，再夹爪开合；确认 `/joint_states`、`/tf`、相机 RGB
和 clock。每次控制修改都要有停止/复位路径和真实渲染验收。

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
