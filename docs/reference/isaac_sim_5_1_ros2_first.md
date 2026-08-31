# Isaac Sim 5.1 官方资料与本项目使用方式

本项目不保存整站教程。每次处理 Isaac Sim 模型、USD、物理、传感器、ROS 2、控制或
Mimic 时，先打开相关官方页面，随后再用本地 USD、日志和像素验证项目事实。

## 固定版本

- Isaac Sim：5.1.0。
- Isaac Lab：2.3.2。
- 本机运行：RTX 4060 Ti，`/storage1t/isaac_sim`。
- 镜像：`fasim-isaac:5.1.0-rm75-lab232`。

## 按主题查阅

| 主题 | 官方入口 | 本项目文档 |
| --- | --- | --- |
| 安装/GPU | [System Requirements](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html) | `PROJECT_SETUP.md` |
| GUI/USD | [USD Tutorials](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/omniverse_usd/intro_to_usd.html) | GUI 装配教程 |
| 机器人装配 | [Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html) | `docs/core/01_environment_setup.md` |
| 物理 | [Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html) | v002 物理契约 |
| 相机 | [Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html) | v003 相机契约 |
| ROS 2 | [ROS 2 Tutorials](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/index.html) | VR/ROS 架构 |
| 关节控制 | [ROS 2 Joint Control](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html) | v002 ROS 契约 |
| 进程边界 | [ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html) | `ros2_mimicgen.md` |
| Mimic | [Lab Teleoperation and Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html) | `docs/core/04_mimic_pipeline.md` |

## 本项目的 ROS 2-first 边界

“ROS 2-first”指 VR、IK、目标合并和控制接口在 ROS 2 中；它不意味着必须从 ROS 2 导入
已有 USD。当前 RM75、OmniPicker、D405 和 Scout 使用已验证的 USD 组合，ROS 2 从图中
读取状态并发送控制。Mimic 的逐步 record/generate/replay 留在同步环境进程，避免 DDS
打散 action、state 和 RGB 的时序。

## 本机启动

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_isaac_gui.sh
```

默认是本机 X11 GUI。Quest HTTP/WS 使用本机局域网 IP；远程 Streaming Client 则显式设置
`ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP>`。两种 GUI 模式不能同时运行。
详细测试顺序见 `docs/core/02_vr_collection.md`。

## 文档使用规则

官方教程回答“API 和推荐流程是什么”；本地验证回答“这个 USD 和镜像实际上是什么”。
任何参数结论都应同时注明版本和本地证据；官方页面更新或本地资产变化时重新核对。
