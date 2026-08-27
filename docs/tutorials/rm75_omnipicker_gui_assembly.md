# 从空 Stage 组装 RM75、D405、OmniPicker、Scout 和冰壶

本文用于重新构建模型；日常测试直接使用 v003 构建脚本生成的场景。所有 GUI 路径均为
容器内路径，最终组合只能保存到 `/workspace/FaSim-Isaac/outputs/gui_assembly/`。

官方先读：

- [Isaac Sim 5.1 GUI](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/gui/index.html)
- [Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)
- [Add Cameras and Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup_tutorials/tutorial_gui_camera_sensors.html)
- [Physics Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)

## 0. 文件和启动

| 资产 | 宿主机 | GUI/容器内 |
| --- | --- | --- |
| RM75 | `/storage1t/isaac_sim/robots/manipulators/Realman_RM75/Realman_RM75.usd` | `/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/Realman_RM75.usd` |
| OmniPicker | `/storage1t/isaac_sim/robots/grippers/OmniPicker/OmniPicker.usd` | `/workspace/FaSim-Isaac/robots/grippers/OmniPicker/OmniPicker.usd` |
| D405 外观 | `/storage1t/isaac_sim/robots/sensors/d405.usd` | `/workspace/FaSim-Isaac/robots/sensors/d405.usd` |
| Scout 纯底盘 | `outputs/gui_assembly/scout_mini_chassis_only.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd` |
| 冰壶 | `outputs/gui_assembly/curling_stone.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/curling_stone.usd` |
| 可写输出 | `/storage1t/isaac_sim/outputs/gui_assembly/` | `/workspace/FaSim-Isaac/outputs/gui_assembly/` |

启动：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_isaac_gui.sh
```

默认窗口直接出现在本机显示器，初始 `1280×720`，不启用 WebRTC。等待日志到 `app ready`，
进入 GUI 后执行 `File > New Stage`。旧场景只用于
对照，不能作为新模型的 editable base。

需要远程 Streaming Client 时，可改用
`ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP>`，但不能同时运行 local 模式。

## 1. 新建 Stage 和 Physics Scene

1. `File > New Stage`。
2. 在 Stage 空白处右键，`Create > Physics > Physics Scene`。
3. 将 Prim 命名为 `/World/physicsScene`。
4. Property 中确认重力方向 `(0, 0, -1)`、magnitude `9.81`。
5. 将 time steps per second 设为 `60`，启用 CCD。
6. 只保留一个 Physics Scene；引用资产内部的 scene 必须在组合层停用。
7. `File > Save As` 到
   `/workspace/FaSim-Isaac/outputs/gui_assembly/rm75_omnipicker_d405_work.usda`。

若 Save As 报 `Failed to save layers`，先确认目标位于可写 outputs，不要保存到只读的
`robots/`；打开 Console 找到第一个权限或无效 layer 错误。

## 2. 单独准备 OmniPicker

夹爪必须先成为独立、可验证的物理资产，再参与总装。

1. 新建 Stage。
2. `File > Add Reference`，选择 OmniPicker 容器路径。
3. 在 Stage 中定位 `gripper_base`、运动指 links、joints 和源 `root_joint`。
4. 检查每个可见 mesh 的 collision 是否存在。复杂视觉网格优先使用 convex decomposition；
   不要给动态 link 使用 triangle mesh collision。
5. 检查 `gripper_joint` 是唯一主动开合输入；mimic joints 的关系和限位完整。
6. 检查四个运动指 `narrow2_Link`、`narrow3_Link`、`wide2_Link`、`wide3_Link` 的物理
   material 绑定：static `0.80`、dynamic `0.60`、restitution `0.0`。
7. 进入 Play，低速执行全开/全闭，观察碰撞代理是否与视觉几何一起运动，有无抖动、
   自碰撞爆炸和明显穿模。
8. 停止 Play，保存为
   `/workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usd`。

显示 Collision 时看到灰色/绿色代理是调试可视化，不是“多出夹爪零件”。若选中对象出现
`Accessed invalid null prim`，说明当前选择指向已删除/重组的 Prim；清除选择、重新从 Stage
树选有效 Prim，再检查引用是否断裂。

## 3. 导入 RM75 和启用 D405 外观

1. 回到工作 Stage。
2. `File > Add Reference`，选择 `Realman_RM75.usd`，挂到 `/World/RM75Mount/RM75`。
3. 展开 `link7/ee`。RM75 是七轴，`ee_fb_405` 是已有的 D405 外壳、支架和法兰外观分支，
   默认隐藏；这不是另一套机械臂，也不是 ROS Camera。
4. 选中 `ee_fb_405`，在 Property/Visibility 将 `Invisible` 改为 `Inherited`。
5. 同一末端下若有互斥的普通法兰外观，将其设为 `Invisible`，避免两套外观叠加。
6. 不给 D405 外观单独添加 Rigid Body；它随 link7 运动。
7. 确认 RM75 只有一个 articulation root，关节名 `joint1..joint7`。

## 4. 创建腕部 Camera

外观模型不等于传感器。按官方 GUI Camera 流程创建真正的 Camera Prim：

1. 在 Stage 选中 D405 子树下的 `wrist_cam` 安装点。
2. 右键 `Create > Camera`，命名 `wrist_camera`。
3. 确认完整路径位于
   `/World/RM75Mount/RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/`。
4. Camera local translate/orient 以支架坐标为基准；不要把 Camera 拖到 `/World`。
5. 在 viewport 左上角相机菜单选择 `wrist_camera`，检查光轴和滚转。
6. 创建/检查 RenderProduct，分辨率设为 `225×225`。
7. 先看静止画面，再小幅移动 joint7；相机实体和像素必须同步跟随。
8. 不使用针对冰壶的动态 look-at，因为这会破坏真实固定外参。

## 5. 用 Robot Assembler 接入 OmniPicker

1. 打开 `Tools > Robotics > Robot Assembler`。
2. Base Robot 选择 RM75 articulation；Attach Robot 选择准备好的 OmniPicker。
3. Base attachment point 选择 RM75 `link7` 的末端法兰 Prim。
4. Attach attachment point 选择 OmniPicker `gripper_base`。
5. 勾选创建 fixed joint，执行 Assemble。
6. 在 Stage 中确认生成 `AssemblerFixedJoint`，body0 指向 link7，body1 指向 gripper base。
7. 在组合层停用 OmniPicker 自己的 articulation root；最终只能有 RM75 一个 root。
8. 检查关节列表应为七轴 + 夹爪机构，共 15 DOF。
9. Play 后先不接触物体，低速开合并转动 wrist；观察相机支架与夹爪之间不自碰、不漂移。

正确关系是 link7 同时承载 D405 外观/相机和 OmniPicker 固定安装，不是把“RM75 → 相机刚体
→ 夹爪”串成多个 articulation。

## 6. 接入固定 Scout

1. `File > Add Reference` 加载 `scout_mini_chassis_only.usd` 到
   `/World/ScoutMiniMount/ScoutMini`。
2. 只使用纯底盘资产，不引用原仓库的完整环境。
3. 将底盘主体设为 kinematic/fixed；第一阶段不创建轮驱动和 `cmd_vel`。
4. 创建 fixed joint `/World/RM75ScoutFixedJoint`，连接 Scout `base_link` 与 RM75
   `base_link`。
5. 设置 `/World/RM75Mount` 世界 X=`0.05 m`、Z=`0.250238714 m`。
6. 在正视、侧视、俯视检查底盘与机械臂无相交；Play 后确认固定关系不回弹。

## 7. 冰壶、地面和灯光

1. 引用 `curling_stone.usd` 到 `/World/CurlingStonePlacement/Stone`，保持 scale `1.0`。
2. 设置平面位置 `(0.55, 0, 0) m`，最低点与世界 Z=0 对齐。
3. 添加 Ground Plane，世界 Z=0。
4. 为手柄添加简化 `HandleBar` capsule 和 `HandleHub` cylinder；尺寸、路径和材料以
   `docs/reference/rm75_scout_curling_v002_ros2.md` 为准。
5. 添加 `DomeLight` 提供环境光，再添加 `DistantLight` 提供方向和阴影。
6. 背景仍黑时检查 DomeLight intensity/exposure、World 背景和相机曝光，不用 emissive
   mesh 冒充照明。

## 8. 场景相机

1. 在 `/World/Sensors` 创建 `scene_camera`。
2. 放置在能看见机器人全身、夹爪、冰壶和任务区的位置；避免大量无关背景。
3. 设置 RenderProduct `720×640`。
4. 场景相机固定在世界，不挂到机器人。
5. 与腕部相机同时采一帧，并切回全局 viewport 核对物体身份、遮挡和碰撞关系。

## 9. ROS 2 图

当前 builder 已提供稳定图契约，手工重建时应以
`docs/reference/rm75_scout_curling_v002_ros2.md` 为准：

- `/Graph/ROS_JointStates`：`/joint_states`、`/joint_command`、Clock；
- `/GraphGripper/ROS_JointStates`：夹爪状态和命令，不重复 Clock；
- 两图 targetPrim 都指向唯一 RM75 articulation root；
- Timeline 未 Play 时图不会产生有效控制。

## 10. 保存、构建和验收

GUI 中间层保存到 outputs。正式 v003 推荐用脚本生成，避免手工遗漏覆盖：

```bash
python3 scripts/build_rm75_scout_curling_scene_v003.py \
  --rm75 outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd \
  --scout outputs/gui_assembly/scout_mini_chassis_only.usd \
  --curling-stone outputs/gui_assembly/curling_stone.usd \
  --output outputs/gui_assembly/RM75_scout_curling_scene_v003.usd

python3 scripts/validate_rm75_scout_curling_scene_v003.py \
  outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
```

最终逐项验收：

1. Stage 只有一个 Physics Scene 和一个 articulation root。
2. 15 DOF、drive、限位、碰撞和 materials 完整。
3. Scout/RM75 fixed joint Play 后不漂移，安装偏移与 URDF 一致。
4. 夹爪低速开合无自碰爆炸，手柄代理没有明显视觉穿模。
5. `/clock`、关节状态和命令在 Play 后连续。
6. 场景 `720×640`、腕部 `225×225` 的真实像素均查看，并用全局图交叉确认。
7. 截图写 `outputs/screenshots/`；USD/截图/数据不提交 Git。

任何保存、物理或黑屏问题先看 Console 与 `docs/problem_log.md`，不要在错误现场继续叠加
引用、碰撞或 Action Graph。
