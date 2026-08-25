# RM75 Mink IK contract

这个包只登记 ROS 2 参数和模型边界；实际求解器在
`control/rm75_mink_ik.py`，不导入 Isaac Sim，也不连接任何硬件 SDK。这样同一个
MuJoCo/Mink 求解器可以在在线仿真和离线轨迹检查中复用。

## 当前模型

- URDF：`models/rm75_scout_planning/rm75_scout_planning.urdf`
- 基座语义：`base_footprint → Scout 固定链 → RM75`。MuJoCo 导入时会折叠这条固定链，
  因此模型根 body 是 `world`；`base_footprint` 仍是 ROS 目标的语义 frame，不能拿
  它的名字强行当作 MuJoCo body。
- 求解关节：`joint1..joint7`
- 夹爪：`gripper_joint` 不是末端位姿 IK 的自由度，求解后强制保持，不允许在零空间
  中被带动。
- Mink frame：`link7` body。规划 URDF 的 `tool0` 是固定关节；MuJoCo 导入时会折叠
  固定 link，所以用 `tool_offset_xyz=[0,0,0.0735]` 将目标 tool pose 转回 link7
  pose。
- 场景碰撞：`planning_scene.json` 中的 Scout/支架/地面/手柄 primitive 是规划输入；
  第一版模型门禁先验证关节和 frame，完整 Mink collision limit 还要在安装 Mink 后
  接入并做实测碰撞回归。

## ROS 接口

```text
/isaac_vr/right_mapper_pose  geometry_msgs/msg/PoseStamped  → Mink
/joint_states      sensor_msgs/msg/JointState     → Mink seed/FK
/rm75/joint_target rm75_control_msgs/msg/JointTarget → target mux (arm heartbeat)
/rm75/joint_target_merged rm75_control_msgs/msg/JointTarget → target adapter
```

Mink 只发布关节目标，不直接写 Isaac `/joint_command`；速度/加速度斜率、watchdog、
急停由上游 `rm75_target_adapter` 和标准 JTC 链处理。

## 依赖边界

`mujoco` 与 `mink` 是 Python 依赖，不属于当前 `fasim-isaac:5.1.0` 镜像。没有这些
依赖时，运行时会给出明确错误；模型/坐标门禁不需要 Mink：

```bash
python3 scripts/validate_rm75_mink_model.py
python3 -m unittest discover -s tests -p 'test_rm75_mink_ik.py'
```

Mink 的 differential IK 采用 `FrameTask + PostureTask`，通过
`ConfigurationLimit + VelocityLimit` 约束，每次 `solve_ik` 输出切向速度并用
`integrate_inplace` 更新 configuration；求解周期 `dt` 与 Isaac 物理步周期解耦，目标适配器
负责把结果继续变成 ROS 2 control 的连续轨迹。

参考：[Mink Getting Started](https://kevinzakka.github.io/mink/tutorial/quickstart.html)、
[Mink inverse kinematics API](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)、
[Mink tasks/limits example](https://github.com/kevinzakka/mink/blob/main/examples/docs/tasks_and_limits.py)。
