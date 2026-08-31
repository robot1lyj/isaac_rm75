# 01 RM75 冰壶场景相机契约

本文中的 Camera Prim 指 USD 场景中的相机对象节点，RenderProduct 指 Isaac Sim 生成的渲染
输出；RGB 指红、绿、蓝三通道图像。

正式场景为 `assets/rm75_curling/RM75_scout_curling_scene_v003.usd`，运行时叠加
`scenes/rm75_curling_runtime.usda`。

| 用途 | Camera Prim | RenderProduct | 分辨率 |
| --- | --- | --- | --- |
| 全局 RGB | `/World/Sensors/scene_camera` | `/Render/Products/scene_camera_rgb` | `720×640` |
| 腕部 RGB | `/World/RM75Mount/RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera` | `/Render/Products/wrist_camera_rgb` | `225×225` |

腕部相机固定在 D405 子树并随 link7 运动，不根据冰壶位置动态调整朝向。静态契约检查：

```bash
ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh
```

静态检查不能替代视觉验证。全局视角应同时显示 Scout、RM75、OmniPicker、黄色手柄和任务
区域；腕部视角不得出现持续全黑帧、严重遮挡、近裁剪或异常滚转。截图写入
`outputs/screenshots/`，不进入 Git。

官方依据：[Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)、
[ROS 2 Cameras](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)。
