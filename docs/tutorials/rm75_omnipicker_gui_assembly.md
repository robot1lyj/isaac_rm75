# RM75 + D405 + OmniPicker：从空 Stage 开始的 GUI 装配手册

状态：当前建模入口（2026-08-12 重写）

本文只完成第一件可复现的工作：在 Isaac Sim 5.1.0 的空 Stage 中，以 USD
Reference 加载 RM75 和 OmniPicker，启用 RM75 自带的 D405 末端外观，用 Robot
Assembler 建立 `link7 -> gripper_base` 的物理固定连接，并把结果保存到项目输出层。

这一步**不**做 ROS 2 URDF 导入、不创建可发布的 D405 `Camera` Prim、不接 ROS 2
控制，也不加载水果场景。这样可以先把几何、层级、装配关系和物理稳定性固定下来，
再进入 ROS 2 与 MimicGen 阶段。最终架构仍然是
`ROS 2 description -> USD/PhysX -> ROS 2 control -> MimicGen`；本手册是其中的
“现有 USD 资产装配基线”，不是最终控制入口。

## 0. 先记住三条边界

1. **只从空 Stage 开始。** 不打开历史水果场景、旧组合 USD 或旧抓放脚本作为新
   模型起点。
2. **D405 不要另行导入。** `Realman_RM75.usd` 内已有隐藏的 `ee_fb_405` 完整
   末端外观；本阶段只打开这个分支，并隐藏普通 `link7/visuals`。不要再把
   `ee_fb.usd`、`camera_stand_d405.usd` 或 `robots/sensors/d405.usd` 加成第二份
   Reference。
3. **不要修改供应商原始 USD。** 所有可见性覆盖、装配固定关节和最终组合关系都
   写在新 Stage 的输出层；源资产保持只读。

官方 5.1.0 的 Stage 教程说明了空 Stage、Stage 属性、Physics Scene 和 USD GUI
编辑流程；Robot Assembler 教程说明了 Stage Editing、Attach Point、固定关节只在
时间线播放时生效以及保存方式：[Stage Setup](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup_tutorials/tutorial_intro_environment_setup.html)、
[Robot Assembler](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)。

## 1. 本次操作结束后应得到什么

Stage 的目标结构如下。根路径以本手册为准；如果 GUI 自动给 Reference 使用了别的
名字，必须重命名，或者在全文操作中统一替换成 GUI 实际显示的根路径，不能一半用
`/World/RM75`、一半用 `/World/Realman_RM75`。

```text
/World
├── PhysicsScene                         # 本 Stage 的物理场景
├── RM75                                 # Reference: Realman_RM75.usd
│   ├── link1 ... link7                   # 七个机械臂关节链
│   ├── link7
│   │   ├── visuals                       # 本组合层覆盖为 invisible
│   │   ├── collisions                     # 保留，不能隐藏
│   │   └── ee
│   │       ├── ee_aidal                  # 保持 invisible
│   │       ├── ee_f                      # 保持 invisible
│   │       └── ee_fb_405                 # 本组合层覆盖为 inherited
│   │           ├── R_Link_7_001           # 完整 link7 替换外观
│   │           ├── flange_basic           # 法兰外观
│   │           └── camera_stand_d405      # 支架 + D405 外观
│   ├── joints/joint1 ... joint7
│   └── root_joint                         # RM75 基座固定关系，保留
└── OmniPicker                            # Reference: OmniPicker.usd
    ├── gripper_base
    ├── joints/gripper_joint               # 主驱动关节
    ├── joints/narrow* / wide*             # mimic/从动关节
    └── root_joint                         # Robot Assembler 完成时停用

# Robot Assembler 完成后，在当前组合层中应出现一个固定连接：
# physics:body0 = /World/RM75/link7
# physics:body1 = /World/OmniPicker/gripper_base
```

最终组合文件保存为：

```text
容器内（GUI 文件选择器）：
/workspace/FaSim-Isaac/outputs/gui_assembly/rm75_omnipicker_d405.usda

服务器宿主机（SSH、取回文件）：
/home/manba/lyj/isaac_sim/outputs/gui_assembly/rm75_omnipicker_d405.usda

本机同步副本（只有执行 scp 后才会出现）：
/storage1t/isaac_sim/outputs/gui_assembly/rm75_omnipicker_d405.usda
```

## 2. 三套路径必须分清楚

Isaac Sim GUI 在 Docker 容器内运行。`File > Add Reference...` 和 `File > Save As...`
看到的是**容器路径**，不是服务器宿主机路径，也不是本机路径。

| 用途 | 本机同步副本 | 4090 服务器宿主机 | GUI/容器内应填写 |
| --- | --- | --- | --- |
| 项目根 | `/storage1t/isaac_sim` | `/home/manba/lyj/isaac_sim` | `/workspace/FaSim-Isaac` |
| RM75 主 USD | `/storage1t/isaac_sim/robots/manipulators/Realman_RM75/Realman_RM75.usd` | `/home/manba/lyj/isaac_sim/robots/manipulators/Realman_RM75/Realman_RM75.usd` | `/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/Realman_RM75.usd` |
| OmniPicker 主 USD | `/storage1t/isaac_sim/robots/grippers/OmniPicker/OmniPicker.usd` | `/home/manba/lyj/isaac_sim/robots/grippers/OmniPicker/OmniPicker.usd` | `/workspace/FaSim-Isaac/robots/grippers/OmniPicker/OmniPicker.usd` |
| D405 外观组件（本阶段不单独导入） | `/storage1t/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd` | `/home/manba/lyj/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd` | `/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd` |
| D405 支架组件（本阶段不单独导入） | `/storage1t/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd` | `/home/manba/lyj/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd` | `/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd` |
| D405 外观模型（不是 ROS 2 Camera） | `/storage1t/isaac_sim/robots/sensors/d405.usd` | `/home/manba/lyj/isaac_sim/robots/sensors/d405.usd` | `/workspace/FaSim-Isaac/robots/sensors/d405.usd` |
| 本阶段可写输出目录 | `/storage1t/isaac_sim/outputs/gui_assembly` | `/home/manba/lyj/isaac_sim/outputs/gui_assembly` | `/workspace/FaSim-Isaac/outputs/gui_assembly` |
| 截图/渲染产物目录 | `/storage1t/isaac_sim/outputs/screenshots` | `/home/manba/lyj/isaac_sim/outputs/screenshots` | 由脚本或客户端写入 |

特别注意：

- 资产路径表中的前三行是本阶段真正要使用的路径。
- `ee_fb.usd`、`camera_stand_d405.usd` 和 `robots/sensors/d405.usd` 用于后续排查或
  传感器阶段的参考；本阶段单独添加它们会造成重复法兰、重复 D405 或重复支架。
- 不要在文件选择器中填写 `/home/manba/lyj/isaac_sim/...` 或
  `/storage1t/isaac_sim/...`。这两个路径分别属于宿主机和本机，容器内的 GUI 不应
  直接使用它们。

## 3. 启动核心服务器上的空 Stage GUI

默认机器是 `isaac4090-manba`（`manba@172.31.7.235`），默认镜像是
`fasim-isaac:5.1.0`。先通过 Mac WebRTC Client 连接已经运行的 GUI；如果当前
没有运行容器，再从 SSH 启动。

### 3.1 先检查是否已经有 GUI

在服务器终端执行：

```bash
ssh isaac4090-manba
cd /home/manba/lyj/isaac_sim
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
```

如果已经有 `fasim-isaac-webrtc` 或正在运行的 Isaac Sim GUI，不要再启动第二个
容器；直接在 WebRTC Client 中填写 `172.31.7.235`。启动第二个实例会争抢
WebRTC 端口并造成连接失败。

### 3.2 没有运行时的启动命令

```bash
cd /home/manba/lyj/isaac_sim
export ACCEPT_EULA=Y
export ISAACSIM_HOST=172.31.7.235
export ISAACSIM_LIVESTREAM_PORT=49100
./scripts/run_isaac_gui.sh
```

等待终端日志出现：

```text
Isaac Sim Full Streaming App is loaded.
```

再在 Mac WebRTC Client 中填写：

```text
172.31.7.235
```

本项目当前使用容器 host network。WebRTC 信令使用 TCP `49100`，媒体使用 UDP
`47998`；NoMachine TCP `4000` 只用于维护服务器桌面和终端，不是 Isaac Sim GUI
连接地址。官方容器与 Livestream 参考：[Container Installation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)、
[Livestream Clients](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/manual_livestream_clients.html)。

### 3.3 启动验收

连接后先不要操作 Stage，确认：

- [ ] 视口能显示 Isaac Sim GUI。
- [ ] Stage 树没有水果、货架、旧 Inspire 或旧组合机器人。
- [ ] 当前不是 `assets/rm75_omnipicker.usda` 或
  `scenes/rm75_omnipicker_fruit.usda`。
- [ ] 项目仓库路径只读；输出目录由脚本单独映射为可写。

## 4. GUI 扩展、空 Stage 和单位

### 4.1 启用必要扩展

在顶部菜单执行：

```text
Window > Extensions
```

搜索并确认以下扩展为 `Enabled`：

```text
isaacsim.robot_setup.assembler
isaacsim.asset.validation
```

`isaacsim.asset.validation` 通常默认启用；如果没有启用，手动打开即可。当前
阶段不使用 URDF 导入，因此不要用 `File > Import` 或 `File > Import from ROS 2
URDF Node` 代替 `Add Reference`。ROS 2 URDF 导入另有单独里程碑。

### 4.2 创建真正的空 Stage

1. 执行：

   ```text
   File > New Stage
   ```

2. 如果出现是否保存旧 Stage 的对话框，旧 Stage 不属于当前新装配，选择不保存或
     取消旧场景保存；不要覆盖任何 `assets/` 或 `scenes/` 文件。
3. Stage 树允许有默认的 `/World`、`Environment` 或默认灯光，但不得有旧机器人、
   水果或货架。

### 4.3 检查 Stage 属性

执行：

```text
Edit > Preferences > Stage
```

确认：

```text
Up Axis       = Z
Stage Units   = meters
```

RM75 和 OmniPicker 的 USD 都以米为单位；如果这里显示厘米或其他单位，先修正
新 Stage 的默认设置再继续。不要为了“看起来大小合适”给 Reference 根节点加
`Scale = 100` 或 `Scale = 0.01`。

### 4.4 创建 Physics Scene

在顶部菜单执行：

```text
Create > Physics > Physics Scene
```

如果 Stage 树已经存在一个 `PhysicsScene`，不要重复创建。选中它，在 Properties
中确认重力是地球重力（约 `9.81 m/s²`）。本阶段先不添加 Ground Plane：RM75
基座高度和碰撞范围要先确认，错误的地面高度会让基座碰撞而产生假性抖动。需要地面
时再执行 `Create > Physics > Ground Plane`，并把地面放到实际基座以下。

### 停止点 A：空 Stage

到这里才算准备完成：

- [ ] 根节点为 `/World`。
- [ ] `Up Axis = Z`、单位是米。
- [ ] 只有一个 Physics Scene。
- [ ] 没有加载旧机器人、旧水果或历史组合。

## 5. Reference 导入 RM75

### 5.1 选择 Reference 的父节点

1. 在 Stage 树单击 `/World`。
2. 确认时间线处于停止状态（播放按钮不是运行状态）。
3. 执行：

   ```text
   File > Add Reference...
   ```

### 5.2 在文件选择器中填写容器路径

在文件选择器的地址栏中粘贴下面这一条**容器路径**：

```text
/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/Realman_RM75.usd
```

选中 `Realman_RM75.usd`，点击 `Open`。不要选择下面这些相似但不属于当前入口
的文件：

```text
/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/arm_with_ee/RM75_aidal.usd
/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/RM75_Right.usd
/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/RM75_left.usd
```

### 5.3 统一根路径

Reference 的默认 Prim 是 `/Realman_RM75`，在 `/World` 下通常会出现
`/World/Realman_RM75`。优先在 Stage 树选中它，右键 `Rename`，改成：

```text
/World/RM75
```

如果当前版本不允许直接重命名 Reference 根节点，就保留
`/World/Realman_RM75`，但必须把本手册后面所有 `/World/RM75` 替换成这个实际
路径；不要同时创建第二个 RM75。

### 5.4 RM75 导入验收

展开 `/World/RM75`，逐项确认：

```text
/World/RM75/base_link
/World/RM75/link1 ... /World/RM75/link7
/World/RM75/joints/joint1 ... /World/RM75/joints/joint7
/World/RM75/root_joint
/World/RM75/link7/ee
/World/RM75/link7/visuals
/World/RM75/link7/collisions
```

在 Properties 中确认 Reference 仍然指向
`/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/Realman_RM75.usd`。不要
双击源文件进入它的独立 Stage；本教程需要的是当前新 Stage 中的 Reference。

## 6. 打开正确的 D405 末端外观

这是本教程最容易出错的一步。`Realman_RM75.usd` 实际存在三个互斥外观分支，
实测默认可见性如下：

```text
/Realman_RM75/link7/ee/ee_aidal     = invisible
/Realman_RM75/link7/ee/ee_f         = invisible
/Realman_RM75/link7/ee/ee_fb_405    = invisible
/Realman_RM75/link7/visuals         = inherited
/Realman_RM75/link7/collisions      = inherited
```

当前项目使用完整 `ee_fb_405`。它包含 link7 替换外壳、法兰、D405 支架和 D405
外观；其中 `R_Link_7_001` 不能隐藏，否则会把完整替换外观一起关掉。

### 6.1 让完整 `ee_fb_405` 可见

1. 展开：

   ```text
   /World/RM75/link7/ee/ee_fb_405
   ```

2. 选中 `ee_fb_405` 根 Prim，不要只选子 Mesh。
3. 在右侧 Properties 找到 `Visibility`，改为：

   ```text
   Visibility = Inherited
   ```

   也可以点击 Stage 树行上的眼睛图标切换，但最终以 Properties 中的
   `Inherited` 为准。

### 6.2 隐藏普通 link7 外观，保留 link7 碰撞

1. 选中：

   ```text
   /World/RM75/link7/visuals
   ```

2. 将 `Visibility` 改为：

   ```text
   Visibility = Invisible
   ```

3. 不要修改：

   ```text
   /World/RM75/link7/collisions
   ```

   它必须保持 `Inherited`，因为物理碰撞仍属于 RM75 的 link7 刚体。
4. `ee_aidal` 和 `ee_f` 保持 `Invisible`，不要为了“看全”把三个分支全部打开。

### 6.3 真实视口验收

1. 在 Stage 树选中 `ee_fb_405`，按 `F` 聚焦。
2. 用鼠标旋转视口，从正面、侧面和背面各看一次。
3. 真实像素中应同时看到：

   ```text
   link7 替换外壳（R_Link_7_001）
   flange_basic 法兰
   camera_stand_d405 支架
   D405 外壳
   ```

4. 如果看到两层 link7 外壳或重影，首先检查并隐藏
   `/World/RM75/link7/visuals`；不要去隐藏
   `/World/RM75/link7/ee/ee_fb_405/R_Link_7_001`。
5. 如果 D405 全部消失，逐级检查 `link7`、`ee` 和 `ee_fb_405` 的父级 Visibility
   是否被设成 `Invisible`。

### 不要执行的操作

以下文件在本阶段都不要通过 `File > Add Reference...` 再添加：

```text
/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd
/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd
/workspace/FaSim-Isaac/robots/sensors/d405.usd
```

`robots/sensors/d405.usd` 只是 D405 外观模型，不能直接提供 RGB、深度或
`camera_info`。真正的 USD `Camera` Prim、Render Product 和 ROS 2 Camera Helper
留到传感器阶段。

### 停止点 B：RM75 + D405 外观

- [ ] 七轴机械臂完整可见。
- [ ] 普通 `/link7/visuals` 隐藏。
- [ ] `/link7/collisions` 保留。
- [ ] 只有 `ee_fb_405` 可见。
- [ ] 近距离像素中没有重复 link7、重复法兰或重复 D405。

## 7. Reference 导入 OmniPicker

### 7.1 添加夹爪 Reference

1. 先选中 Stage 树的 `/World`，不要选中 `/World/RM75/link7` 或某个 Mesh。
2. 执行：

   ```text
   File > Add Reference...
   ```

3. 在文件选择器地址栏粘贴：

   ```text
   /workspace/FaSim-Isaac/robots/grippers/OmniPicker/OmniPicker.usd
   ```

4. 选择 `OmniPicker.usd`，点击 `Open`。
5. 如果根节点不是 `/World/OmniPicker`，在 Stage 树右键对应根节点 `Rename` 为
   `OmniPicker`；如果不能重命名，后面所有操作统一使用 GUI 实际根路径。

### 7.2 检查夹爪层级

在 Stage 树展开并确认：

```text
/World/OmniPicker/gripper_base
/World/OmniPicker/gripper_base/visuals
/World/OmniPicker/gripper_base/collisions
/World/OmniPicker/joints/gripper_joint
/World/OmniPicker/joints/narrow2_joint
/World/OmniPicker/joints/narrow3_joint
/World/OmniPicker/joints/narrow_loop_joint
/World/OmniPicker/joints/wide1_joint
/World/OmniPicker/joints/wide2_joint
/World/OmniPicker/joints/wide3_joint
/World/OmniPicker/joints/wide_loop_joint
/World/OmniPicker/root_joint
```

`gripper_joint` 是主驱动关节；其他手指关节使用 mimic/从动关系。这里不要给每个
手指关节重复加独立 Drive，也不要在 Robot Assembler 之前手动删除或停用
`/World/OmniPicker/root_joint`。Assembler 会在装配过程中处理附着机器人原有的
Articulation Root 和世界固定关系。

### 停止点 C：两个 Reference 都在场景中

- [ ] `/World/RM75` 和 `/World/OmniPicker` 是两个兄弟根节点。
- [ ] OmniPicker 没有被拖进 `/World/RM75/link7` 子树。
- [ ] 当前仍未加载水果、货架或历史组合 USD。
- [ ] 时间线仍处于停止状态。

## 8. 使用 Robot Assembler 连接 `link7 -> gripper_base`

### 8.1 打开工具并选择编辑模式

执行：

```text
Tools > Robotics > Asset Editors > Robot Assembler
```

在面板中选择：

```text
Stage Editing
```

不要选择 `Direct Asset Editing`。Stage Editing 会把固定关节写到当前组合 Stage，
不会改写 `Realman_RM75.usd` 或 `OmniPicker.usd` 的源文件，适合本项目从空 Stage
逐步形成新组合。

### 8.2 填写四个 Prim 路径

如果面板支持从 Stage 树选取，优先用选择按钮点选；如果可以直接输入，则填写：

| Robot Assembler 字段 | 必须填写的 Prim |
| --- | --- |
| Base Robot | `/World/RM75` |
| Base Attach Point | `/World/RM75/link7` |
| Attach Robot | `/World/OmniPicker` |
| Attach Point | `/World/OmniPicker/gripper_base` |
| Assembly Namespace | `OmniPicker` |

Attach Point 可以是 Robot Link 或 Reference Point；这里使用真实刚体所在的
`link7` 和 `gripper_base`，不要选择 `ee_fb_405`、`flange_basic`、D405 Mesh 或
夹指 Mesh。相机和法兰是 link7 外观的一部分，不是新的运动链刚体。

### 8.3 Begin Assembly 后对齐

1. 点击：

   ```text
   Begin Assembly
   ```

2. 工具会把 Attach Robot 移到 Base Attach Point 附近。此时只允许移动或旋转
   `/World/OmniPicker`，不要移动整条 RM75，也不要给 `ee_fb_405` 加平移。
3. 用视口 Gizmo 和右侧 Transform 面板微调，目标是：

   - `gripper_base` 安装面与 D405 法兰安装面贴合；
   - 夹爪不插入法兰，也不悬空；
   - D405 支架不穿过夹爪；
   - OmniPicker 保持 `Scale = (1, 1, 1)`；
   - 机器人基座位置和 link7 原生外观不发生整体漂移。

4. 工具提供绕 X/Y/Z 每次 90° 的旋转按钮，可以先用按钮调整大方向，再用
   Transform 数值做小调整。
5. 如果不小心取消选择 Attach Robot，点击 `Select Attach Point Prim` 重新选中
   `/World/OmniPicker/gripper_base`，再继续调整。

历史组合层给出的几何起点是 link7 法兰内偏置约 `0.0735 m`、夹爪作者态约
`0.895 m` 和绕工具轴约 90° 的旋转；它们只是初始参考，不是让你盲填的最终答案。
最终以安装面、无穿模和播放稳定为准。不要使用 AIDAL + Inspire 的约 `0.047 m`
锚点，也不要平移整套 D405 来“追”夹爪。

### 8.4 Assemble and Simulate

1. 确认两个 Attach Point 仍然正确。
2. 点击：

   ```text
   Assemble and Simulate
   ```

3. 让时间线运行 5–10 秒；不要在运行时拖动任意关节。
4. 观察全局视角和末端近景。固定关节是物理关节，停止时间线时它不会施加约束，
   只有播放时才会验证真实连接。
5. 如果出现瞬移、爆炸、明显抖动或夹爪飞离，立即点击：

   ```text
   Cancel Assemble
   ```

   然后回到停止状态重新对齐，不要手动删除 `root_joint`、Articulation Root 或
   夹爪关节来“修复”现象。

官方 Robot Assembler 明确说明：Stage Editing 不改原始资产；`Begin Assembly`
负责把 Attach Robot 放到 Attach Point；`Assemble and Simulate` 用来检查固定关节
稳定性；`End Simulation and Finish` 才完成保存。[Robot Assembler 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/assemble_robots.html)。

### 停止点 D：播放中的装配

- [ ] 夹爪播放时不瞬移、不爆炸、不明显抖动。
- [ ] `link7`、法兰、支架和 D405 外观保持连续。
- [ ] 夹爪相对 link7 不发生可见漂移。
- [ ] 没有穿模、悬空或明显安装间隙。
- [ ] 停止后可以再次点击 Assemble 流程，不需要手动删除源关节。

## 9. 物理与视觉检查

### 9.1 显示碰撞体

在 Viewport 左上角点击眼睛图标，依次选择：

```text
Show by Type > Physics > Colliders > All
```

检查 link7、夹爪基座和指尖碰撞体是否存在；碰撞体应与可见几何大致对应，不能
大面积穿过支架、法兰或夹爪。检查完成后关闭碰撞体显示，恢复正常渲染视图。

### 9.2 当前阶段不改 drive 数值

RM75 和 OmniPicker 的原始 USD 已包含关节、物理和 drive 配置。当前目标是验证
层级和固定连接，因此不要为了让模型“看起来不抖”直接修改 stiffness、damping、
max force 或 max velocity。确实需要调参时，先记录：

```text
Prim 路径：
关节名称：
原始 stiffness：
原始 damping：
max force / max velocity：
修改理由：
播放前后关节状态：
```

调参应在独立 physics layer 中完成，并通过 Asset Validator 和 ROS 2 逐关节控制
回归；不要进入源 USD 文件直接保存。

### 9.3 真实像素验收

至少用两个视角检查：

1. 全局视角：能同时看到 RM75 主体、末端夹爪和 D405 支架/外壳。
2. 末端近景：能确认法兰、D405 支架、D405 外壳和 `gripper_base` 的连续关系。

不能只看 Stage 树或 Transform 数值宣称装配成功。截图如需保存，写入服务器的
`/home/manba/lyj/isaac_sim/outputs/screenshots/`（本机同步目录为
`/storage1t/isaac_sim/outputs/screenshots/`），不要提交 Git。

### 9.4 常见现象与回退动作

| 现象 | 先检查 | 正确回退 |
| --- | --- | --- |
| link7 出现双层外壳 | `/World/RM75/link7/visuals` 是否仍是 `Inherited` | 隐藏普通 `visuals`，不要隐藏 `ee_fb_405/R_Link_7_001` |
| D405 或支架不见 | `ee_fb_405` 及其父级 Visibility | 只把 `ee_fb_405` 恢复为 `Inherited` |
| 出现两个 D405 | 是否额外 Reference 了 `d405.usd` 或 `camera_stand_d405.usd` | 删除当前 Stage 中多余 Reference，保留 RM75 内置分支 |
| 夹爪播放时飞走 | Attach Point、自动对齐、夹爪 root_joint | `Cancel Assemble`，停止时间线后重新 Begin Assembly |
| 夹爪旋转 90° 错误 | 夹爪局部旋转，不是整条 RM75 的旋转 | 只用 Assembler 的 X/Y/Z 90° 按钮或 Attach Robot Transform |
| 停止时看似分离 | 时间线是否停止 | 点击 Play；固定关节只在物理运行时施加约束 |
| Asset Validator 报错 | 报错 Prim 的真实路径和规则类别 | 保存错误文本/截图，先不点击全部自动修复 |

## 10. 完成装配并保存 USD

### 10.1 结束 Robot Assembler

稳定播放检查完成后，点击：

```text
End Simulation and Finish
```

在 Stage 树中检查固定连接。不同 5.1.0 小版本可能把它显示在
`/World/OmniPicker/gripper_base/AssemblerFixedJoint` 或相邻装配层；以当前 Stage
实际显示为准，但其两个 body relationship 必须分别指向：

```text
body0 = /World/RM75/link7
body1 = /World/OmniPicker/gripper_base
```

确认 OmniPicker 的世界 `root_joint` 已由装配过程停用，且没有手动删除
`gripper_joint` 或 mimic 关节。

### 10.2 Save As 到容器可写目录

执行：

```text
File > Save As...
```

在文件选择器地址栏粘贴：

```text
/workspace/FaSim-Isaac/outputs/gui_assembly/rm75_omnipicker_d405.usda
```

点击保存。若出现确认覆盖：

- 当前确实是本次新建输出时，才确认覆盖同名**输出文件**；
- 任何提示要覆盖 `robots/`、`assets/` 或 `scenes/` 下源文件时，必须取消。

保存后服务器宿主机应看到：

```text
/home/manba/lyj/isaac_sim/outputs/gui_assembly/rm75_omnipicker_d405.usda
```

从本机取回（可选）：

```bash
mkdir -p /storage1t/isaac_sim/outputs/gui_assembly
scp isaac4090-manba:/home/manba/lyj/isaac_sim/outputs/gui_assembly/rm75_omnipicker_d405.usda \
  /storage1t/isaac_sim/outputs/gui_assembly/
```

保存后不要把输出 USD 复制回 `assets/` 伪装成基础资产，也不要覆盖两个供应商源
文件：

```text
robots/manipulators/Realman_RM75/Realman_RM75.usd
robots/grippers/OmniPicker/OmniPicker.usd
```

## 11. Asset Validator 验收

官方 Asset Validation 扩展用于检查 Isaac Sim 资产是否具备可用的物理和机器人
配置；打开路径是 `Window > Asset Validator`，重点类别是
`IsaacSim.PhysicsRules` 和 `IsaacSim.RobotRules`：[Asset Validation 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/asset_validation.html)。

执行：

```text
Window > Asset Validator
```

至少运行：

```text
IsaacSim.PhysicsRules
IsaacSim.RobotRules
```

重点查看这些规则：

```text
PhysicsJointHasDriveOrMimicAPI
PhysicsJointMaxVelocity
PhysicsDriveAndJointState
DriveJointValueReasonable
JointHasCorrectTransformAndState
MimicAPICheck
RigidBodyHasMassAPI
RigidBodyHasCollider
NonAdjacentCollisionMeshesDoNotClash
```

记录每个错误的 Prim 路径、规则名称、错误文本和截图。不要在没有理解错误归属的
情况下点击 `Fix All`：Reference 源层、装配层和当前组合层的修复边界不同。验证
完成后再次保存输出 USD。

## 12. 服务器侧文件核对

关闭 GUI 或保持 GUI 运行均可，在另一个 SSH 终端执行：

```bash
ssh isaac4090-manba
cd /home/manba/lyj/isaac_sim
ls -lh outputs/gui_assembly/rm75_omnipicker_d405.usda
git status --short
```

预期：

- 输出文件存在且大小不是 0；
- `git status --short` 不应因为输出 USD 或 cache 产生待提交文件；
- 源目录 `robots/`、`assets/`、`scenes/` 没有被 GUI 写入。

如果要在下一次会话继续这个已完成装配，可以在 GUI 中打开：

```text
/workspace/FaSim-Isaac/outputs/gui_assembly/rm75_omnipicker_d405.usda
```

但“从零重做”时仍应执行 `File > New Stage`，不要把输出文件误当成新的源资产。

## 13. 本阶段完成清单

- [ ] 核心服务器和 `fasim-isaac:5.1.0` 正常运行。
- [ ] GUI 从 `File > New Stage` 开始，没有旧场景。
- [ ] Stage 单位为米，Up Axis 为 Z，只有一个 Physics Scene。
- [ ] RM75 Reference 使用 `/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/Realman_RM75.usd`。
- [ ] RM75 根路径统一为 `/World/RM75`（或全文统一使用实际根路径）。
- [ ] RM75 七个关节、`root_joint`、link7、碰撞和关节链存在。
- [ ] `/World/RM75/link7/visuals` 隐藏，`/World/RM75/link7/collisions` 保留。
- [ ] 只有 `/World/RM75/link7/ee/ee_fb_405` 可见。
- [ ] 没有额外 Reference `ee_fb.usd`、`camera_stand_d405.usd` 或 `d405.usd`。
- [ ] OmniPicker Reference 使用 `/workspace/FaSim-Isaac/robots/grippers/OmniPicker/OmniPicker.usd`。
- [ ] OmniPicker 是 `/World/RM75` 的兄弟节点，不是 link7 的视觉子节点。
- [ ] Robot Assembler 使用 Stage Editing。
- [ ] Base Attach Point 是 `/World/RM75/link7`，Attach Point 是 `/World/OmniPicker/gripper_base`。
- [ ] 播放 5–10 秒无瞬移、爆炸、明显抖动、穿模或悬空。
- [ ] 全局和末端近景都经过真实渲染像素检查。
- [ ] 输出保存到 `/workspace/FaSim-Isaac/outputs/gui_assembly/rm75_omnipicker_d405.usda`。
- [ ] Asset Validator 的 PhysicsRules 和 RobotRules 已运行并记录结果。

## 14. 下一阶段，不要提前混入本手册

装配 USD 通过上述清单后，再按以下顺序开展：

1. 在固定的 D405 外壳内创建真正的 USD `Camera` Prim，确认固定外参和图像像素；
2. 启用 `isaacsim.ros2.bridge`，用 Action Graph 发布 `/joint_states`、`/tf` 和
   相机话题；
3. 取得或建立权威 RM75 + OmniPicker + D405 URDF/Xacro，用 ROS 2 description node
   提供 `robot_description`，另行验证 `isaacsim.ros2.urdf` 导入；
4. 以 ROS 2 topic/service 控制七轴和 `gripper_joint`，完成 reset/step/成功信号；
5. 最后实现 robomimic/MimicGen 环境接口和自动数据集生成。

官方后续阅读入口：[URDF Import](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/importer_exporter/import_urdf.html)、
[Physics](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/index.html)、
[Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/index.html)、
[ROS 2 Tutorials](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/index.html)、
[ROS 2 Joint Control](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)、
[ROS 2 Cameras](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)。

## 15. 操作记录

每次实际装配完成后补齐，不要只写“成功”：

```text
日期：
服务器：isaac4090-manba
容器镜像：fasim-isaac:5.1.0
Isaac Sim VERSION：
WebRTC 客户端：
RM75 根路径：
OmniPicker 根路径：
ee_fb_405 Visibility：
普通 link7/visuals Visibility：
最终 Base Attach Point：
最终 Attach Point：
OmniPicker 最终平移/旋转：
播放测试时长：
Asset Validator 错误/警告：
全局视角截图：
末端近景截图：
输出 USD：
问题、根因与回退动作：
```
