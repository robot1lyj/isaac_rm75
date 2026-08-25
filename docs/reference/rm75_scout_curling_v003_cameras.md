# RM75 冰壶 v003 工作准备位与双相机契约

v003 是当前默认采集场景。它由 `scripts/build_rm75_scout_curling_scene_v003.py` 从 v002
非破坏性生成；v002 继续负责物理、碰撞、接触材料、单 articulation 和 ROS 2 关节话题，
v003 只增加稳定工作准备位和视觉采集层。

## 产物与姿态

```text
本机：outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
服务器生成后：/home/manba/lyj/isaac_sim/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
容器：/workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

`work_ready` 的 `joint1..joint7` 为 `[-3, 20, 10, 50, -10, 80, 0]°`。同一组数值写入
`state:angular:physics:position` 和 `drive:angular:physics:targetPosition`；根 Prim 同时
保存弧度元数据，供后续 reset/采集状态机读取。

## 相机和 RenderProduct

| 用途 | Camera Prim | RenderProduct | 分辨率 |
| --- | --- | --- | --- |
| 场景 RGB | `/World/Sensors/scene_camera` | `/Render/Products/scene_camera_rgb` | `720×640` |
| 腕部 RGB | `/World/RM75Mount/RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera` | `/Render/Products/wrist_camera_rgb` | `225×225` |

场景相机固定在世界中。腕部相机的外参固定在 D405 子树的 `wrist_cam`，Camera 子 Prim
保持 identity-local，因此随 link7 一起运动；运行时禁止按冰壶位置重新 look-at。

USD RenderProduct 只是渲染契约，不代表 ROS 2 Camera Helper 已经发布图像。本阶段只验收
两张真实 RGB；图像话题、`camera_info` 和 QoS 在后续 ROS 2 相机阶段单独接入。

## 可复现命令

在有 `pxr` 的 Isaac Python 环境生成和静态校验：

```bash
python3 scripts/build_rm75_scout_curling_scene_v003.py \
  --rm75 outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd \
  --scout outputs/gui_assembly/scout_mini_chassis_only.usd \
  --curling-stone outputs/gui_assembly/curling_stone.usd \
  --output outputs/gui_assembly/RM75_scout_curling_scene_v003.usd

python3 scripts/validate_rm75_scout_curling_scene_v003.py \
  outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

在 `fasim-isaac:5.1.0` 中运行采集脚本，输出固定为：

```text
outputs/screenshots/rm75_v003_scene_720x640.png
outputs/screenshots/rm75_v003_wrist_225x225.png
```

脚本会检查真实数组尺寸和非空像素，但最终仍要人工查看两张图：全局图用于交叉确认整机、
夹爪和冰壶，腕部图用于确认夹爪、把手、遮挡、裁剪和滚转。

## 官方依据

- [Isaac Sim 5.1 Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)
- [Isaac Sim 5.1 Add Camera and Sensors to a Robot](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup_tutorials/tutorial_gui_camera_sensors.html)
- [Isaac Sim 5.1 ROS 2 Cameras](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)
