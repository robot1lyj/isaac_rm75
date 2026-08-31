# 01 环境与场景基线

运行环境是本机 `/storage1t/isaac_sim` 的 RTX 4060 Ti，以及固定的 Scout Mini + RM75 +
OmniPicker + D405 冰壶手柄 Isaac Sim 场景。版本、路径和参数见
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md)；本文说明启动前需要确认的内容。

## 固定版本

| 项目 | 值 |
| --- | --- |
| GPU | RTX 4060 Ti，8 GB |
| Isaac Sim / Lab | 5.1.0 / 2.3.2 |
| Mimic / Robomimic | 1.0.16 / 0.4.0 |
| 镜像 | `fasim-isaac:5.1.0-rm75-lab232` |
| 容器用户 | `ubuntu`，项目根 `/workspace/FaSim-Isaac` 只读 |
| ROS 2 | Jazzy，`ROS_LOCALHOST_ONLY=1` |

该配置面向 8 GB 显存。GUI、双 RGB 或并行环境会增加显存占用，应按实际运行情况调整。

## 场景与规划契约

```text
源场景：assets/rm75_curling/RM75_scout_curling_scene_v003.usd
运行层：scenes/rm75_curling_runtime.usda
规划模型：models/rm75_scout_planning/
```

运行层引用 v003，并处理已确认会阻挡下行的 link4 collider；不修改源 USD、控制器或
任务成功条件。RM75 安装基座相对 Scout 沿世界 `+X` 偏移 `0.05 m`，USD、URDF 和
`planning_scene.json` 保持一致。Scout 只作固定底座，不驱动轮子。

任务只做闭合夹爪、接触并稳定保持冰壶把手，不推动、不抬起、不搬运冰壶。

## 相机契约

| 相机 | 分辨率 | 用途与限制 |
| --- | --- | --- |
| `scene_camera_global_view` | `720×640` | 看到 Scout、RM75、夹爪、手柄和任务区域 |
| wrist/D405 相机 | `225×225` | 固定外参，随 link7 运动，不动态 look-at |

检查相机时查看真实渲染像素，并用全局视角确认夹爪、黄色手柄和任务区域；Prim 路径、位姿或
非空数组都不够。截图只写 `outputs/screenshots/`，不进入 Git。详细相机信息见
[`相机契约`](../reference/01_camera_contract.md)。

## 启动前检查

```bash
cd /storage1t/isaac_sim
docker image inspect fasim-isaac:5.1.0-rm75-lab232 >/dev/null
nvidia-smi
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
```

VR 入口会检查镜像、场景、GPU、reset 配置、端口和容器冲突。请使用仓库入口，不要手工启动
第二个 Isaac 容器或重建基础镜像；遇到冲突先看
[`06 故障排查`](06_troubleshooting.md)。三个入口的参数以其 `--help` 为准。

## 两条互斥执行链

普通 ROS 2 诊断链可以是 `isaac_vr → Mink → trajectory → /joint_command`；Quest 采集使用
`isaac_vr mapper → Isaac Lab reset runtime → 7D action → PhysX`，由环境进程写入 articulation。
Mimic 的 action/state/observation 在同步 `env.step()` 中记录，不通过 DDS 拼接时序。

## 官方依据

- [Isaac Sim 5.1 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1 Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)
- [Isaac Sim 5.1 Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
