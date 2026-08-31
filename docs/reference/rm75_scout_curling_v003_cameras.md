# RM75 冰壶双相机契约

正式场景是 `assets/rm75_curling/RM75_scout_curling_scene_v003.usd`，运行时叠加
`scenes/rm75_curling_runtime.usda`。场景已纳入 Git，不再由用户现场重建。

| 用途 | Camera Prim | RenderProduct | 分辨率 |
| --- | --- | --- | --- |
| 全局 RGB | `/World/Sensors/scene_camera` | `/Render/Products/scene_camera_rgb` | `720×640` |
| 腕部 RGB | `/World/RM75Mount/RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera` | `/Render/Products/wrist_camera_rgb` | `225×225` |

腕部相机固定在 D405 子树并随 link7 运动，禁止按冰壶位置动态 look-at。静态契约检查：

```bash
ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh
```

静态通过不等于视觉通过。最终验收必须查看真实 RGB：全局视角需同时看到 Scout、RM75、
OmniPicker、黄色把手和任务区域；腕部视角需排除黑屏、遮挡、近裁剪和异常滚转。截图写入
`outputs/screenshots/`，不进入 Git。

官方依据：[Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)、
[ROS 2 Cameras](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)。
