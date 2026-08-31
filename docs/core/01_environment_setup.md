# 01 环境与场景基线

本项目只在本机 `/storage1t/isaac_sim` 的 RTX 4060 Ti 上运行固定 Scout Mini + RM75 +
OmniPicker + D405 冰壶手柄 Isaac Sim 场景。稳定版本、路径和完整参数以
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md) 为准；本文只说明进入当前主线前必须确认的事实。

## 固定版本

| 项目 | 值 |
| --- | --- |
| GPU | RTX 4060 Ti，8 GB |
| Isaac Sim / Lab | 5.1.0 / 2.3.2 |
| Mimic / Robomimic | 1.0.16 / 0.4.0 |
| 镜像 | `fasim-isaac:5.1.0-rm75-lab232` |
| 容器用户 | `ubuntu`，项目根 `/workspace/FaSim-Isaac` 只读 |
| ROS 2 | Jazzy，`ROS_LOCALHOST_ONLY=1` |

当前单环境 state-only headless manager 峰值约 `4,617 MiB`；官方 Mimic 单环境采样曾测得
约 `3,393 MiB / 8,188 MiB`。这两个数字不代表 GUI、双 RGB 或并行环境已经通过显存门禁。

## 场景与规划契约

```text
源场景：outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
正式运行层：scenes/rm75_curling_runtime.usda
规划模型：models/rm75_scout_planning/
```

正式运行层引用 v003，并处理已确认会阻挡下行的 link4 collider；不修改源 USD、控制器或
任务成功条件。RM75 安装基座相对 Scout 沿世界 `+X` 偏移 `0.05 m`，USD、URDF 和
`planning_scene.json` 必须保持一致。Scout 只作固定底座，不驱动轮子。

任务只做闭合夹爪、接触并稳定保持冰壶把手，不推动、不抬起、不搬运冰壶。

## 相机契约

| 相机 | 分辨率 | 用途与限制 |
| --- | --- | --- |
| `scene_camera_global_view` | `720×640` | 看到 Scout、RM75、夹爪、把手和任务区域 |
| wrist/D405 相机 | `225×225` | 固定外参，随 link7 运动，不动态 look-at |

相机验收必须看真实渲染像素，并用 global view 交叉确认夹爪、黄色把手和任务区域；Prim
路径、位姿或非空数组都不够。截图只写 `outputs/screenshots/`，不进入 Git。详细相机事实见
[`v003 相机参考`](../reference/rm75_scout_curling_v003_cameras.md)。

## 启动前检查

```bash
cd /storage1t/isaac_sim
docker image inspect fasim-isaac:5.1.0-rm75-lab232 >/dev/null
nvidia-smi
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
```

VR 正式入口会再次检查镜像、场景、GPU、D2A production manifest、端口和容器冲突。不要
手工启动第二个 Isaac 容器，不要重建基础镜像；遇到冲突先看
[`06 故障排查`](06_troubleshooting.md)。三个入口的参数以其 `--help` 为准。

## 两条互斥执行链

普通 ROS 2 诊断链可以是 `isaac_vr → Mink → trajectory → /joint_command`；正式采集链只允许
`isaac_vr mapper → Isaac Lab reset runtime → 7D action → PhysX`，环境进程是唯一 articulation
writer。Mimic 的 action/state/observation 必须在同步 `env.step()` 中记录，不通过 DDS 拼接时序。

## 官方依据

- [Isaac Sim 5.1 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1 Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)
- [Isaac Sim 5.1 Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
