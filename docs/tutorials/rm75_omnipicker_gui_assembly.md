# RM75 + D405 + OmniPicker：从空 Stage 开始的 GUI 装配教程

状态：进行中，可由用户继续补充。

本文是当前项目的 GUI 建模入口。目标是从一个空的 Isaac Sim Stage 开始，
以 USD Reference 加载 RM75、显示 RM75 自带的 D405 末端支架，再用 Robot
Assembler 将 OmniPicker 固定到 RM75 的 `link7`。本文不加载旧水果场景，
不修改供应商原始 USD，也不在本阶段接 ROS 2 控制。

完成本教程后，才进入后续的相机传感器、ROS 2 控制、数据录制和 MimicGen 接口阶段。

本教程默认在项目核心开发服务器（`manba@172.31.7.235`）执行，不在本机
4060 Ti 上启动 Isaac Sim。可以先用 NoMachine 连接服务器的 TCP 4000 端口并打开
终端，也可以从本机使用已经配置好的 SSH 别名：

```bash
ssh isaac4090-manba
```

本教程中的“容器内路径”是 GUI 文件选择器实际应使用的路径；服务器宿主机路径只
用于 SSH、同步和查找输出。当前 `scripts/run_isaac_gui.sh` 启动的是 Isaac Sim
WebRTC Streaming，NoMachine 用于进入服务器桌面和终端；若 NoMachine 桌面中没有
直接出现 Isaac Sim 视口，按脚本日志使用 NVIDIA WebRTC 客户端连接服务器地址，
不要退回本机启动。

## 1. 固定环境与入口

| 项目 | 固定值 |
| --- | --- |
| 核心开发服务器 | `manba@172.31.7.235` |
| 服务器代码仓库 | `/home/manba/lyj/isaac_sim` |
| 本机同步副本 | `/storage1t/isaac_sim`（不作为默认运行位置） |
| Isaac Sim 镜像 | `fasim-isaac:5.1.0` |
| 镜像版本 | `5.1.0-rc.19+release.26219.9c81211b.gl` |
| GUI 启动脚本 | `scripts/run_isaac_gui.sh` |
| 容器内项目根（GUI 路径） | `/workspace/FaSim-Isaac`（只读） |
| 容器内 GUI 输出目录 | `/workspace/FaSim-Isaac/outputs/gui_assembly/` |
| 服务器宿主机输出目录 | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/` |

在核心开发服务器上启动：

```bash
cd /home/manba/lyj/isaac_sim
export ACCEPT_EULA=Y
export ISAACSIM_HOST=172.31.7.235
export ISAACSIM_LIVESTREAM_PORT=49100
./scripts/run_isaac_gui.sh
```

脚本启动空白 Stage，不接受场景参数，也不会自动加载 RM75、夹爪或水果场景。
使用 Isaac Sim WebRTC Streaming Client 连接 `172.31.7.235`；容器日志出现
`Streaming server started`、`app ready` 和 `Isaac Sim Full Streaming App is loaded.`
后再连接客户端。WebRTC 使用 TCP `49100` 和 UDP `47998`；NoMachine 的 TCP `4000`
只用于服务器维护。

启动前快速检查（仍在核心开发服务器执行）：

```bash
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
docker image inspect fasim-isaac:5.1.0 >/dev/null
docker run --rm --gpus all --entrypoint /bin/bash fasim-isaac:5.1.0 \
  -lc 'cat /isaac-sim/VERSION; nvidia-smi --query-gpu=name,memory.total --format=csv,noheader'
```

官方启动参考：[Container Installation（Isaac Sim 5.1.0）](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)。

### 启动验收

- [ ] WebRTC 客户端已连接。
- [ ] GUI 中没有旧水果场景。
- [ ] Stage 树为空或只有默认的 `/World`。
- [ ] 没有打开 `assets/rm75_omnipicker.usda` 或 `scenes/rm75_omnipicker_fruit.usda`。

## 2. 资产路径与仓库结构

GUI 的 `File > Add Reference...` 运行在容器内，必须选择
`/workspace/FaSim-Isaac/...`；不要在文件选择器中填服务器宿主机路径
`/home/manba/lyj/isaac_sim/...`，也不要填本机路径 `/storage1t/isaac_sim/...`。
宿主机路径只用于同步代码和查看生成文件。

### 2.1 RM75

```text
robots/manipulators/Realman_RM75/Realman_RM75.usd
```

主要路径：

```text
/Realman_RM75/base_link
/Realman_RM75/link1 ... /Realman_RM75/link7
/Realman_RM75/joints/joint1 ... joint7
/Realman_RM75/root_joint
```

RM75 是七轴机械臂。`Realman_RM75.usd` 中的 `link7/ee` 下已有三个**互斥的末端
外观方案**，原始文件把三个方案的根节点都设成了 `visibility = invisible`：

```text
/Realman_RM75/link7/ee/ee_aidal
/Realman_RM75/link7/ee/ee_f
/Realman_RM75/link7/ee/ee_fb_405
```

这不是同一个支架拆成很多个必须全部打开的零件，而是针对不同末端配置的候选
分支。当前项目使用 D405，因此只打开 `ee_fb_405`；不要同时打开另外两个分支，
否则可能出现重复法兰、重复相机或几何重叠。`ee_fb_405` 分支包含 D405 外壳、
相机支架和法兰外观。

### 2.2 D405 末端外观

```text
robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd
robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd
robots/sensors/d405.usd
```

注意：以上 D405 文件当前是外观模型；`d405.usd` 不等于可发布图像的 USD
`Camera` 传感器。真正的 Camera prim、Render Product、RGB/深度和 ROS 2 发布
在后续相机阶段建立。

### 2.3 OmniPicker

```text
robots/grippers/OmniPicker/OmniPicker.usd
```

主要路径：

```text
/OmniPicker/gripper_base
/OmniPicker/joints/gripper_joint
/OmniPicker/joints/narrow2_joint ... narrow_loop_joint
/OmniPicker/joints/wide1_joint ... wide_loop_joint
/OmniPicker/root_joint
```

`gripper_joint` 有驱动，其余手指关节通过 mimic 关系跟随。装配后先只控制
`gripper_joint`，不要给每个手指关节重复添加独立 drive。

## 3. 启用 GUI 扩展

在 Isaac Sim 顶部菜单执行：

```text
Window > Extensions
```

依次搜索并确认启用：

```text
isaacsim.robot_setup.assembler
isaacsim.asset.validation
```

如果状态已经是 `Enabled`，保持不动。

## 4. 新建空 Stage

1. 执行：

   ```text
   File > New Stage
   ```

2. 不要打开历史场景。
3. 不要使用 `Import URDF`，RM75 当前直接使用已有 USD。
4. Stage 树中暂时只保留默认 `/World`。

### 停止点 A

此时应当看到空 Stage。若 Stage 树中已经出现水果、货架、Inspire 或旧的
`RM75_OmniPicker`，停止操作并重新执行 `File > New Stage`。

## 5. 以 Reference 添加 RM75

1. 在菜单执行：

   ```text
   File > Add Reference...
   ```

2. 选择：

   ```text
   /workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/Realman_RM75.usd
   ```

3. 将引用根放在：

   ```text
   /World/RM75
   ```

   如果 GUI 自动创建 `/World/Realman_RM75`，可以保留这个名称；后续以 Stage
   树实际显示的根路径为准。

4. 展开机械臂根，确认存在：

   ```text
   base_link
   link1 ... link7
   joints
   root_joint
   ```

5. 选中 RM75 根节点，按 `F` 将其聚焦到视口。

### RM75 验收

- [ ] 七个关节路径存在。
- [ ] `link7` 存在。
- [ ] 原始 USD 仍是 Reference，没有打开源文件直接编辑。
- [ ] 没有加载 `RM75_aidal.usd`。

## 6. 显示 RM75 自带的 D405 支架

这里的“打开”指把 USD Prim 的可见性从 `invisible` 改为 `inherited`，不是打开
另一个 USD 文件，也不是把隐藏分支复制到 Stage。`inherited` 表示该分支的子
Prim 继承父级可见性；本文件中的支架、D405 外壳和法兰子节点本来就是
`inherited`，所以只需修改 `ee_fb_405` 根节点一次。

1. 展开：

   ```text
   /World/RM75/link7/ee/ee_fb_405
   ```

2. 选中 `ee_fb_405`，不要选它下面的单个 Mesh。
3. 在右侧 Properties 的 `Visibility` 属性中，将：

   ```text
   Visibility = Inherited
   ```

   如果 Stage 树行上有带斜线的眼睛图标，也可以点击一次切换可见性；然后仍以
   Properties 中显示 `Inherited` 为准。

4. 按 `F` 聚焦选中的 `ee_fb_405`，确认真实视口像素中出现：

   ```text
   camera_stand_d405
   d405
   flange_basic
   ```

不要把完整 `ee_fb.usd` 再作为另一个机器人 Reference 添加；它包含 link7 末端
外观，重复加载可能造成重影或重复几何。也不要把 `ee_aidal`、`ee_f` 和
`ee_fb_405` 一起改成可见。

如果视口中出现重复的 link7 外壳，只把以下外观分支隐藏：

```text
/World/RM75/link7/ee/ee_fb_405/R_Link_7_001
```

不要隐藏 `camera_stand_d405`、`d405` 或 `flange_basic`。是否存在重复必须通过
真实渲染像素确认，不能只根据 Stage 层级判断。

### 停止点 B

此时视口应能看到：

- RM75 七轴机械臂；
- link7 末端法兰；
- D405 支架；
- D405 外壳。

若支架位置明显异常，先不要添加夹爪，记录截图和 Stage 路径。

官方说明中，可见性是 USD Prim 在 Stage 中的属性；Isaac Sim 的 GUI 修改可以随
当前 USD Stage 保存。参考：[Isaac Sim Core visibility API（5.1.0）](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/py/source/extensions/isaacsim.core.experimental.objects/docs/index.html)、
[Quick Tutorials（GUI 修改可保存为 USD）](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/introduction/quickstart_index.html)。

## 7. 以 Reference 添加 OmniPicker

1. 执行：

   ```text
   File > Add Reference...
   ```

2. 选择：

   ```text
   /workspace/FaSim-Isaac/robots/grippers/OmniPicker/OmniPicker.usd
   ```

3. 将引用根放在：

   ```text
   /World/OmniPicker
   ```

4. 展开并确认：

   ```text
   /World/OmniPicker/gripper_base
   /World/OmniPicker/joints/gripper_joint
   /World/OmniPicker/root_joint
   ```

5. 在 Robot Assembler 开始装配前，不要手动删除或停用 `root_joint`。

## 8. 使用 Robot Assembler 固定装配

打开：

```text
Tools > Robotics > Asset Editors > Robot Assembler
```

官方教程：[Robot Assembler（Isaac Sim 5.1.0）](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)。

### 8.1 选择 Stage Editing

在 Robot Assembler 面板中选择：

```text
Stage Editing
```

不要选择 `Direct Asset Editing`。Stage Editing 会在当前组合 Stage 中建立连接，
不会修改 RM75 或 OmniPicker 原始 USD。

### 8.2 填写装配对象

以本教程的根路径为例：

```text
Base Robot:
    /World/RM75

Base Attach Point:
    /World/RM75/link7

Attach Robot:
    /World/OmniPicker

Attach Point:
    /World/OmniPicker/gripper_base
```

Assembly Namespace 填写：

```text
OmniPicker
```

### 8.3 开始装配

1. 点击：

   ```text
   Begin Assembly
   ```

2. 只移动和旋转 OmniPicker，不移动 RM75。
3. 先使用自动对齐结果，再在视口和 Transform 面板中微调。
4. 目标是让 `gripper_base` 安装面与 RM75 法兰重合。

本项目已有一组几何对齐参考：RM75 `link7` 法兰内偏置约为 `0.0735 m`，
OmniPicker 根部约绕 Z 轴旋转 `90°`。这只是对齐起点，最终以视口真实几何为准，
不能仅凭数值宣称装配完成。

不得出现：

- 夹爪悬空；
- 夹爪插入 link7；
- D405 支架穿过夹爪；
- 法兰与 gripper_base 之间出现明显缝隙；
- 为了对齐而移动整套 RM75 或 D405 外观。

## 9. 装配仿真验收

1. 点击：

   ```text
   Assemble and Simulate
   ```

2. 播放时间线。
3. 观察 5–10 秒。
4. 验收：

   - [ ] 夹爪没有瞬移或爆炸。
   - [ ] 夹爪与 link7 保持刚性连接。
   - [ ] D405 支架随 link7 运动。
   - [ ] 没有明显抖动或穿模。
   - [ ] OmniPicker 手指结构仍保持闭环/平行关系。

Robot Assembler 创建的是物理固定关节，固定效果只在时间线播放时生效；因此必须
在播放状态检查，而不能只看停止状态的位姿。

如果失败：

```text
Cancel Assemble
```

重新调整 OmniPicker 的位置和旋转。不要手动删除 articulation root 或随意删除
OmniPicker 的关节。

### 停止点 C

第一次成功稳定播放后，保存截图并记录：

- Base Robot 路径；
- Attach Robot 路径；
- 两个 Attach Point 路径；
- Transform 面板中的最终平移和旋转；
- 是否存在启动瞬移、抖动或穿模。

## 10. 结束装配并保存

1. 点击 Robot Assembler 面板中的：

   ```text
   End Simulation and Finish
   ```

2. 执行：

   ```text
   File > Save As...
   ```

3. 保存到：

   ```text
   /workspace/FaSim-Isaac/outputs/gui_assembly/rm75_omnipicker_d405.usda
   ```

宿主机对应：

```text
/home/manba/lyj/isaac_sim/outputs/gui_assembly/rm75_omnipicker_d405.usda
```

如需从本机取回组合 USD：

```bash
scp isaac4090-manba:/home/manba/lyj/isaac_sim/outputs/gui_assembly/rm75_omnipicker_d405.usda \
  /storage1t/isaac_sim/outputs/gui_assembly/
```

禁止覆盖：

```text
robots/manipulators/Realman_RM75/Realman_RM75.usd
robots/grippers/OmniPicker/OmniPicker.usd
assets/rm75_omnipicker.usda
scenes/rm75_omnipicker_fruit.usda
```

## 11. Asset Validator 验证

打开：

```text
Window > Asset Validator
```

运行以下类别：

```text
IsaacSim.PhysicsRules
IsaacSim.RobotRules
```

重点查看：

```text
HasArticulationRoot
RigidBodyHasMassAPI
RigidBodyHasCollider
PhysicsJointHasDriveOrMimicAPI
MimicAPICheck
NonAdjacentCollisionMeshesDoNotClash
```

官方规则说明：[Asset Validation（Isaac Sim 5.1.0）](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/asset_validation.html)。

出现 Physics 或 Robot 级别错误时，不要直接点击全部自动修复；先保存错误文本、
Stage 路径和截图，再判断错误属于原始 Reference、组合层还是装配层。

## 12. 当前阶段的完成标准

- [ ] 空 Stage 启动且没有旧场景。
- [ ] RM75 以 Reference 加载，七个关节存在。
- [ ] `ee_fb_405` 的 D405 支架和法兰外观正确显示。
- [ ] OmniPicker 以 Reference 加载。
- [ ] Robot Assembler 使用 Stage Editing。
- [ ] 固定关节连接 `link7 -> gripper_base`。
- [ ] 时间线播放时无瞬移、明显抖动或穿模。
- [ ] 组合 USD 已保存到 `outputs/gui_assembly/`。
- [ ] Asset Validator 的关键 Physics/Robot 规则已检查。
- [ ] 已查看真实渲染像素，而不是只根据 Stage 树判断成功。

## 13. 尚未在本文完成的内容

以下内容留到装配稳定后：

1. 在 D405 外壳内部创建真正的 USD `Camera` prim；
2. 设置 D405 的内参、外参、分辨率和深度模型；
3. 创建 Render Product 和 ROS 2 Camera Helper；
4. 用 ROS 2 控制 RM75 七轴和 OmniPicker `gripper_joint`；
5. 建立 reset/step、成功信号和 MimicGen/robomimic 环境接口。

官方相机和 ROS 2 参考：[Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)、[ROS 2 Cameras](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)。

## 14. 用户补充区

在实际 GUI 操作中补充以下内容：

```text
日期：
Isaac Sim 版本：
GUI 连接方式：
RM75 根路径：
OmniPicker 根路径：
最终 Base Attach Point：
最终 Attach Point：
最终平移：
最终旋转：
Asset Validator 错误/警告：
截图路径：
遇到的问题与解决方法：
```
