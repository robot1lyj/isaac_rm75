# 02 场景与规划模型契约

最终组合由固定 Scout Mini、RM75、OmniPicker、D405、原尺寸冰壶、地面和灯光组成。USD
物理与 ROS 2 事实继承 v002，当前默认 v003 在其上冻结 `work_ready` 和两台 RGB 相机。
完整 prim、材质和话题见
[`rm75_scout_curling_v002_ros2.md`](../reference/rm75_scout_curling_v002_ros2.md)，相机契约见
[`rm75_scout_curling_v003_cameras.md`](../reference/rm75_scout_curling_v003_cameras.md)。

本轮安装变化：`/World/RM75Mount` 相对 Scout 沿世界 `+X` 平移 `0.05 m`，`Z` 高度不变。
Scout、冰壶和地面不跟随移动。固定关节继续连接 Scout `base_link` 与 RM75 `base_link`。

规划模型必须同步表达同一变化：

- USD：`/World/RM75Mount` translation X = `0.05 m`；
- URDF：`scout_to_rm75_mount` fixed joint origin X = `0.05 m`；
- `planning_scene.json`：保存 `rm75_mount_forward_x_m = 0.05`；
- Mink 和 VR 一律使用该规划模型，不额外补偿 5 cm。

这样移动的是机械臂安装基座，不是给末端目标偷偷加偏置。否则 USD 与运动学模型会产生
固定 5 cm 误差，碰撞检查也会把底盘位置算错。

视觉采集固定为场景相机 `720×640` 和腕部相机 `225×225`。腕部固定外参属于 D405
子树并随 link7 运动；不得按冰壶位置动态 look-at。两路相机必须同时通过真实像素检查，
静态 Prim 路径、位姿或非空数组都不能单独作为构图验收。

正式运行入口是受 Git 管理的 `scenes/rm75_curling_runtime.usda`。它引用 outputs 中的 v003，
停用 link4 原 mesh collider，并用半径 `0.012 m`、柱段高度 `0.01 m` 的 Capsule 代理替换。
原因是原 collider 在无视觉接触时仍对 link4 产生约 `380 N` 阻力，导致关节 effort 饱和且
末端无法下降；代理层下 15 cm ROS 下行实测无接触力、末端误差 `0.52 mm`。视觉 mesh、
关节、质量和源 USD 均不修改；后续底盘避障仍以 planning URDF 的 primitive 几何为准。

官方装配原则与本项目静态/播放门禁见：

- [Isaac Sim 5.1 Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)
- [Isaac Sim 5.1 Physics Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1 Contact Sensor](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_physics_contact.html)
