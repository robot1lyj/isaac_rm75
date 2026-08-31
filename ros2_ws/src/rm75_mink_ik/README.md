# RM75 Mink 差分逆运动学

本包提供 RM75 Mink 节点入口与 ROS 2 参数。Mink 是用于微分逆运动学求解的 Python 库；求解核心位于
`control/rm75_mink_ik.py`，不导入
Isaac Sim 或硬件 SDK，可用于在线仿真诊断和离线运动学检查。

## 模型契约

- URDF：`models/rm75_scout_planning/rm75_scout_planning.urdf`
- 语义基座：`base_footprint`
- 求解关节：`joint1..joint7`
- 末端 frame：`link7` body
- 工具偏移：`tool_offset_xyz=[0,0,0.0735]`
- 夹爪：`gripper_joint` 不参与末端位姿 IK

MuJoCo 导入 URDF 时会折叠固定 link，因此目标工具位姿通过固定偏移转换到 `link7`。配置文件
为 `config/rm75_mink.yaml`。

## ROS 2 接口

```text
/isaac_vr/right_mapper_pose  geometry_msgs/PoseStamped
/joint_states                sensor_msgs/JointState
/rm75/joint_target           rm75_control_msgs/JointTarget
```

Mink 只发布七轴目标，不直接写 `/joint_command`。关节限位、轨迹斜率、watchdog 和急停由
下游目标适配器处理。

## 运行依赖与验证

派生镜像已固定 `mujoco==3.3.6`、`mink==1.1.0`、`qpsolvers==4.8.2` 和 DAQP 后端。验证命令：

```bash
python3 scripts/validate_rm75_mink_model.py
python3 scripts/validate_rm75_mink_config.py
python3 -m unittest discover -s tests -p 'test_rm75_mink_ik.py'
```

正式 Quest 数据采集不经过 Mink；该节点只用于普通控制诊断。

参考：[Mink Quickstart](https://kevinzakka.github.io/mink/tutorial/quickstart.html)、
[Mink Inverse Kinematics API](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)。
