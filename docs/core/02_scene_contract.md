# 02 场景与规划模型契约

最终组合由固定 Scout Mini、RM75、OmniPicker、D405、原尺寸冰壶、地面和灯光组成。USD
物理事实以 v002 组合层为准，完整 prim、材质和 ROS 2 话题见
[`rm75_scout_curling_v002_ros2.md`](../reference/rm75_scout_curling_v002_ros2.md)。

本轮安装变化：`/World/RM75Mount` 相对 Scout 沿世界 `+X` 平移 `0.05 m`，`Z` 高度不变。
Scout、冰壶和地面不跟随移动。固定关节继续连接 Scout `base_link` 与 RM75 `base_link`。

规划模型必须同步表达同一变化：

- USD：`/World/RM75Mount` translation X = `0.05 m`；
- URDF：`scout_to_rm75_mount` fixed joint origin X = `0.05 m`；
- `planning_scene.json`：保存 `rm75_mount_forward_x_m = 0.05`；
- Mink 和 VR 一律使用该规划模型，不额外补偿 5 cm。

这样移动的是机械臂安装基座，不是给末端目标偷偷加偏置。否则 USD 与运动学模型会产生
固定 5 cm 误差，碰撞检查也会把底盘位置算错。

官方装配原则与本项目静态/播放门禁见：

- [Isaac Sim 5.1 Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)
- [Isaac Sim 5.1 Physics Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
