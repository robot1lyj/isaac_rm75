# RM75 + D405 + OmniPicker：从空 Stage 开始的 GUI 装配手册

状态：当前建模入口（2026-08-14 更新：加入腕部相机与显式 Physics Scene 基线）

本文采用“两阶段”装配流程：先在独立的空 Stage 中打开并审计 OmniPicker，建立只写
到输出层的物理配置和接触测试基线；确认夹爪可动、碰撞和材质都合格后，再在第二个
空 Stage 中加载 RM75、启用 RM75 自带的 D405 支架/外观，并用 Robot Assembler
建立 `link7 -> gripper_base` 的物理固定连接，最后保存到项目输出层。

这两步**不**做 ROS 2 URDF 导入、不接 ROS 2 控制，也不加载水果场景。为了让
eye-in-hand 相机和物理步进先有稳定基线，当前已从总装 USD 生成一个独立输出副本，
其中包含真正的 D405 `Camera` Prim 和一个显式 Physics Scene；ROS 2 Render Product、
Camera Helper 和控制仍留到后续阶段。最终架构仍然是
`ROS 2 description -> USD/PhysX -> ROS 2 control -> MimicGen`；本手册是其中的
“现有 USD 资产装配基线”，不是最终控制入口。

## 当前 v002 输出：推冰壶手柄的检查入口（2026-08-20）

如果目标是先验证“机械臂/夹爪能动并接触冰壶手柄”，不要在旧 Stage 上重复 Add
Reference 或重新保存供应商源文件，直接在 WebRTC GUI 打开：

```text
/workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v002.usd
```

按以下顺序检查：

1. `File > Open` 选择上面的容器路径；标题栏确认不是 `robots/` 源 USD。
2. 在 Stage 树确认 `/World/RM75Mount/RM75/root_joint` 存在，且没有把
   `/World/RM75Mount/RM75/OmniPicker_physics_ready/root_joint` 重新激活。
3. 展开 `/World/CurlingStonePlacement/Stone/Collisions`，应看到 `HandleBar` 和
   `HandleHub` 两个代理；在 Property 面板确认它们带 `PhysicsCollisionAPI`，不要把
   `Show By Type > Physics > Colliders` 的灰色代理误认为多出来的视觉零件。
4. 选中 `HandleBar`/`HandleHub`，Property > Physics Material 检查绑定为
   `HandleContact`；选中四个运动指 link，确认 physics binding 为
   `OmniPickerFingerContact`。接触材料是摩擦/恢复参数，不是 render 材质。
5. 点击 `Play`，先只发送小幅、低速的 `joint1` 和 `gripper_joint` 命令；用全局视角
   同时确认夹爪、手柄、冰壶主体和底盘。若指尖快速穿过手柄，先停止时间线，降低命令
   速度并检查 collider/CCD，不要继续保存覆盖该 USD。

静态门禁和 ROS 2 live 闭环不在 GUI 里手工猜测，分别运行：

```bash
scripts/validate_rm75_scout_curling_scene_v002.py \
  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v002.usd
scripts/test_rm75_curling_ros2.py \
  /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v002.usd
```

官方依据：[Physics Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)、
[ROS 2 Joint Control 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)。

## 当前 OmniPicker 物理审计结论（2026-08-12）

在不修改源 USD 的前提下，对 `OmniPicker.usd` 及其默认 `PhysX` 变体做了结构读取：

| 项目 | 当前事实 | 结论 |
| --- | --- | --- |
| 刚体/质量 | 9 个刚体均有 `MassAPI`；总质量约 `0.416893 kg`，质量、惯量、质心和主轴均已写入 | 基础质量数据齐全 |
| 主驱动 | `gripper_joint`：stiffness `10`、damping `1`、maxForce `50`、max velocity `180 deg/s`，position target `0` | 有驱动，但必须做开合和负载测试，不能据此宣称厂家标定完成 |
| 从动关节 | 7 个关节有 mimic gearing；当前 natural frequency 和 damping ratio 都是 `0` | 可能触发 Asset Validator 的 `MimicAPICheck`，需在独立 physics 层验证 |
| 指关节碰撞 | 8 个碰撞网格均 `collisionEnabled=true`，近似为 `convexHull` | 有碰撞，但凸包可能比视觉几何更“鼓” |
| 夹爪基座碰撞 | `/gripper_base/collisions` 为空，没有基座碰撞形状 | 不能靠物理 solver 阻止基座与支架视觉相交，建议增加简化 proxy |
| 摩擦/恢复 | 未发现 Physics Material、`staticFriction`、`dynamicFriction`、`restitution` 或 physics-purpose material binding | **未设置好**；抓水果前必须显式绑定物理材质 |
| CCD/偏移 | 独立 `OmniPicker_physics.usd` 的 Physics Scene 写有 `enableCCD=true`；主 Reference 不携带顶层 Physics Scene，指关节刚体也未显式写 per-body CCD、contact/rest offset | 最终 Stage 必须重新建立 Physics Scene，并在刚体上确认 CCD；当前不能保证高速运动不穿模 |
| 自碰撞 | articulation `enabledSelfCollisions=0`，关节 `collisionEnabled=false` | 可避免内部 solver 冲突，但不会检测指间/基座内部的视觉穿透 |

因此当前 OmniPicker 是“运动骨架和指关节碰撞已建好，但抓取物理未验收”的状态。官方
文档明确区分刚体、碰撞器、物理材质和 CCD；碰撞网格不能只凭屏幕外观判断，且高速
离散步进可能漏碰撞，需要 Physics Scene 和刚体 CCD 配合验证：[Physics Simulation
Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)、
[Adding Props 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/core_api_tutorials/tutorial_core_adding_props.html)。

本节结论不是“现在一定会穿模”，而是“当前 USD 没有足够条件保证不穿模”。在独立
夹爪 Stage 完成材质、基座 proxy、CCD 和动态接触测试前，不进入最终总装。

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
└── OmniPicker                            # Reference: OmniPicker_physics_ready.usda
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
| 已配置夹爪输出（第二阶段使用） | `/storage1t/isaac_sim/outputs/gui_assembly/OmniPicker_physics_ready.usda` | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/OmniPicker_physics_ready.usda` | `/workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usda` |
| 腕部相机 + Physics Scene 输出 | `/storage1t/isaac_sim/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` |
| Scout Mini 底盘 USD（output-only） | 不进入主仓库的 `outputs/` 副本 | `/home/manba/lyj/isaac_sim/outputs/scout-mini/isaac-sim_scout-mini/scout_mini.usd` | `/workspace/FaSim-Isaac/outputs/scout-mini/isaac-sim_scout-mini/scout_mini.usd` |
| Scout Mini 纯底盘输出（总装使用） | 不进入主仓库的 `outputs/` 副本 | `/home/manba/lyj/isaac_sim/outputs/gui_assembly/scout_mini_chassis_only.usd` | `/workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd` |
| D405 外观组件（本阶段不单独导入） | `/storage1t/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd` | `/home/manba/lyj/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd` | `/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/components/fb_d405/ee_fb.usd` |
| D405 支架组件（本阶段不单独导入） | `/storage1t/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd` | `/home/manba/lyj/isaac_sim/robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd` | `/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/components/fb_d405/camera_stand_d405.usd` |
| D405 外观模型（不是 ROS 2 Camera） | `/storage1t/isaac_sim/robots/sensors/d405.usd` | `/home/manba/lyj/isaac_sim/robots/sensors/d405.usd` | `/workspace/FaSim-Isaac/robots/sensors/d405.usd` |
| 本阶段可写输出目录 | `/storage1t/isaac_sim/outputs/gui_assembly` | `/home/manba/lyj/isaac_sim/outputs/gui_assembly` | `/workspace/FaSim-Isaac/outputs/gui_assembly` |
| 截图/渲染产物目录 | `/storage1t/isaac_sim/outputs/screenshots` | `/home/manba/lyj/isaac_sim/outputs/screenshots` | 由脚本或客户端写入 |

特别注意：

- 当前最新输入 `/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd`
  的根层已经选择 `EE=OmniPicker_physics_ready`，所以它已经含有夹爪；打开这个文件
  后不要再 Add Reference 一份 `OmniPicker_physics_ready.usda`。只有从基础
  `Realman_RM75.usd` 的空 Stage 重做时，才按第 7 节单独添加夹爪。
- 先单独阶段使用 `OmniPicker.usd`，总装阶段使用已验收的
  `OmniPicker_physics_ready.usda`；RM75 主 USD 是总装阶段的另一条输入。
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

## 4A. 先单独准备 OmniPicker（必须先完成）

这一节是用户要求的“夹爪先单独导入并设置完”。它在独立 Stage 中完成，源文件仍然
只读；完成后才允许进入后面的 RM75 总装。

### 4A.1 单独打开夹爪资产

为避免把第二阶段的 Reference 根路径变成 `/World/World/OmniPicker`，独立阶段不要
把 `/World` 当作新的组合父节点保存。源文件只能用于查看和核对；不要在这个 Stage
上按 `Ctrl+S` 或执行 `File > Save`。当前容器把 `/workspace/FaSim-Isaac` 以只读方式
挂载，保存会尝试写回源文件并报 `Unable to open .../OmniPicker.usd for writing`。
编辑前应使用 `File > Save As...` 建立输出副本，后续所有修改都只写输出副本：

1. 保持时间线停止，执行 `File > Open...`，填入：

   ```text
   /workspace/FaSim-Isaac/robots/grippers/OmniPicker/OmniPicker.usd
   ```

2. 立即执行 `File > Save As...`，填入：

   ```text
   /workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usda
   ```

   如果弹窗询问是否覆盖，只有目标仍在 `outputs/gui_assembly` 下时才确认；任何提示
   覆盖 `robots/`、`assets/` 或 `scenes/` 下文件都必须取消。确认文件选择器当前
   Stage 已切换到输出路径后，才继续编辑。特别检查不是下面这个源目录，也不要把
   `OmniPicker` 拼成 `OminiPicker`：

   ```text
   错误：/workspace/FaSim-Isaac/robots/grippers/OmniPicker/OminiPicker_physics_ready.usd
   正确：/workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usda
   ```
3. 确认 Stage 根节点是 `/OmniPicker`，且 Variant 选择为 `Physics=PhysX`、
   `Robot=Robot`；当前不需要传感器，`Sensor` 可保持默认选择。
4. 展开并确认 9 个刚体、`gripper_joint`、7 个 mimic 关节和 8 个指关节碰撞网格。
   不要在这里导入 RM75、D405、相机支架或水果。

### 4A.2 给碰撞体绑定显式物理材质

当前资产没有摩擦参数。先创建独立材质，不要改视觉材质，也不要改源
`robots/grippers/OmniPicker/OmniPicker.usd`：

1. 在 Stage 树选中 `/OmniPicker/Looks`，执行 `Create > Physics > Physics Material`，
   将材质放到 `/OmniPicker/Looks/OmniPickerContact`。
2. 在 Properties 的 Physics Material 区域填写一组**工程起始值**：

   ```text
   Static Friction  = 1.0
   Dynamic Friction = 0.8
   Restitution      = 0.0
   ```

   这不是 OmniPicker 厂家实测参数；它只是水果抓取的保守起点，后续要用抓取成功率
   和滑落测试调参。若界面提供 Combine Mode，先用 `min` 作为保守接触规则；官方
   默认 combine 是 `average`，两种材料会共同决定最终摩擦。[Omni Physics 刚体与材质](https://docs.omniverse.nvidia.com/kit/docs/omni_physics/latest/dev_guide/rigid_bodies_articulations/rigid_bodies.html)
   对材质属性、physics-purpose binding 和 combine mode 有完整说明。
3. 这些碰撞网格的父级 `collisions` Xform 当前是 `instanceable=true`。先逐个选中
   下面 8 个**父级**，在 Properties 的 USD/Instanceable 属性中清除
   `Instanceable`；如果右键菜单显示 `Make Non-Instanceable`、`Allow Editing of
   Instance` 或类似名称，执行该项。不要把子级 `World` 当作可编辑对象：

   ```text
   /OmniPicker/narrow1_Link/collisions
   /OmniPicker/narrow2_Link/collisions
   /OmniPicker/narrow3_Link/collisions
   /OmniPicker/narrow_loop_Link/collisions
   /OmniPicker/wide1_Link/collisions
   /OmniPicker/wide2_Link/collisions
   /OmniPicker/wide3_Link/collisions
   /OmniPicker/wide_loop_Link/collisions
   ```

   完成后重新展开这些 Prim，确认子级 `World` 不再是 instance proxy。USD 不允许
   直接在 instance proxy 的后代上写属性；如果跳过这一步，会出现
   `Cannot create property spec ... authoring to an instance proxy is not allowed`，
   该次材质绑定不会生效。[Omniverse USD Instancing](https://docs.omniverse.nvidia.com/usd/latest/learn-openusd/independent/modularity-guide/instancing.html)

4. 依次选中下面 8 个 **collision** Prim（不是 `visuals` 下的 Mesh），在
   `Physics > Physics Material on Selected Models` 中绑定
   `/OmniPicker/Looks/OmniPickerContact`：

   ```text
   /OmniPicker/narrow1_Link/collisions/narrow_1/World
   /OmniPicker/narrow2_Link/collisions/narrow_2/World
   /OmniPicker/narrow3_Link/collisions/narrow_3/World
   /OmniPicker/narrow_loop_Link/collisions/narrow_loop/World
   /OmniPicker/wide1_Link/collisions/wide_1/World
   /OmniPicker/wide2_Link/collisions/wide_2/World
   /OmniPicker/wide3_Link/collisions/wide_3/World
   /OmniPicker/wide_loop_Link/collisions/wide_loop/World
   ```

5. 每次绑定前都从 Stage 树重新选中目标，确认 Properties 顶部的 Prim Path 以
   `/collisions/.../World` 结尾；如果显示的是 `/OmniPicker/*_Link`、`/visuals` 或
   `__Prototype_*`，立即取消选择，不要执行绑定。绑定完成后确认该 **World** Prim
   出现 physics-purpose material binding。当前输出层曾把 7 次绑定写到了 link 根部，
   这不是碰撞体专属绑定，也可能让视觉网格出现材质变化。
6. 如果绑定或取消 instance 后视口突然出现灰色/线框夹指，先执行
   `Show By Type > Physics > Colliders > None`（或关闭 `Show Colliders`），并将
   Viewport Purpose 恢复为 `Render`。这些是 `purpose=guide` 的碰撞代理，不是新导入
   的可见部件。若此时选中它报 `RuntimeError: Accessed invalid null prim`，按 `Esc`
   清除选择并重新展开 Stage 树；不要拖动或删除该代理。

### 4A.3 补基座碰撞 proxy

`/OmniPicker/gripper_base/collisions` 当前为空。为了让最终装配可以检查基座
与 D405 法兰/支架的几何关系，在当前输出层增加一个低多边形 proxy：

1. 选中 `/OmniPicker/gripper_base/collisions`，执行 `Create > Mesh > Cube`。
2. 将 Cube 重命名为 `gripper_base_proxy`，用 Transform 面板按基座外形填写平移、
   旋转和尺寸；不要让 proxy 超出真实基座轮廓。
3. 对该 Cube 执行 `Add > Physics > Collider`，Approximation 保持简单盒体；将
   `Visibility` 设为 `Invisible`，`Purpose` 设为 `Guide`，这样它参与碰撞但不渲染。
4. 给 proxy 绑定低摩擦的金属材质，或先复用接触材质做结构测试；最终应让基座与
   相机支架保持明确间隙，而不是依赖两个视觉网格互相穿过。

### 4A.4 设定独立测试的物理场景和 CCD

1. 若当前 Stage 没有 Physics Scene，执行 `Create > Physics > Physics Scene`。
2. 选中 Physics Scene，确认：重力 `9.81 m/s²`、`Enable GPU Dynamics` 关闭、
   solver 使用 `TGS`、Broadphase 使用 `MBP`，并开启 `Enable CCD`。
3. 选中 9 个刚体中的指关节刚体，在 Physics/Rigid Body 高级属性中确认每个可动
   刚体的 CCD 开关；如果界面没有显示，不能把“Physics Scene 的 CCD 已开启”当成
   每个刚体都已启用。
4. `Contact Offset` 和 `Rest Offset` 先保持默认；只有在碰撞网格与视觉网格有
   可测量偏差时才调整，且必须满足 `contact offset > rest offset`。官方说明较小
   contact offset 可能导致延迟接触、抖动甚至 tunneling，过大则会增加约束数量。

### 4A.5 单独开合和接触验收

1. 只用一个简单 Sphere/Cube 做测试物，给它加 `Rigid Body`、`Collider`、`Mass`
   和独立物理材质；不要一开始就把水果场景带进来。
2. 选中 `/OmniPicker/joints/gripper_joint`，记录现有
   `stiffness=10`、`damping=1`、`maxForce=50`、`targetPosition=0`，先不改源层。
3. 在停止时间线时把测试物放在两指之间，先播放 5 秒观察：指关节是否按 mimic
   关系同步、是否触物后停住、是否出现爆炸/抖动/明显穿透。
4. 用 `Show By Type > Physics > Colliders > All` 和 Physics Debug 的 solid
   collision view 同时检查碰撞形状；不能只看渲染网格。
5. 检查完成后关闭碰撞显示，恢复 `Show By Type > Physics > Colliders > None` 和
   `Purpose=Render`，再做截图或保存；否则 guide 碰撞代理会被误认为新部件。
6. 做三次测试并记录：慢速闭合、正常闭合、快速闭合/抬升。快速测试出现漏碰撞时，
   优先降低目标速度、提高物理步频并确认刚体 CCD，不要直接把 friction 调到无限大。
7. 打开 `Window > Asset Validator`，至少运行 `IsaacSim.PhysicsRules` 和
   `IsaacSim.RobotRules`。重点记录 `RigidBodyHasCollider`、
   `NonAdjacentCollisionMeshesDoNotClash`、`PhysicsJointMaxVelocity`、
   `PhysicsDriveAndJointState` 和 `MimicAPICheck` 的路径与文本；官方验证规则会
   检查刚体质量、碰撞、关节 drive/mimic 和非相邻碰撞网格。[Asset Validation 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/asset_validation.html)

### 4A.6 保存夹爪独立输出

确认独立测试通过后再次执行 `File > Save`（当前 Stage 必须已经是上一步建立的输出
副本），或使用 `File > Save As...` 覆盖同一输出路径：

```text
/workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usda
```

这个文件是第二阶段要 Reference 的“已配置夹爪”；不要覆盖
`robots/grippers/OmniPicker/OmniPicker.usd`。保存后确认输出 Stage 的 Default Prim
仍为 `/OmniPicker`，不要把独立测试用的 `/TestObject` 或顶层 `/physicsScene` 设为
Default Prim。若材质或 proxy 还没通过测试，就不要进入下一节。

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
`camera_info`。如果按第 6A 节生成了
`Realman_RM75_camera_physics_ready.usd`，真正的 USD `Camera` Prim 已经存在；
Render Product、`camera_info` 和 ROS 2 Camera Helper 仍留到传感器阶段。

### 停止点 B：RM75 + D405 外观

- [ ] 七轴机械臂完整可见。
- [ ] 普通 `/link7/visuals` 隐藏。
- [ ] `/link7/collisions` 保留。
- [ ] 只有 `ee_fb_405` 可见。
- [ ] 近距离像素中没有重复 link7、重复法兰或重复 D405。

## 6A. 按 NVIDIA 官方 GUI 流程创建腕部相机和 Physics Scene

这一步只在 RM75 的 D405 外观确认后执行。当前主输出的根路径是
`/Realman_RM75`，不是历史水果场景中的 `/World/RM75_OmniPicker/...`。本次先不用
脚本自动写相机，严格按官方 Tutorial 4 在 GUI 中完成，然后再做真实像素验收。

先停止时间线。如果当前标题栏指向 `robots/` 源文件，立即执行 `File > Save As...`，
保存到下面的输出测试副本；如果已经在输出副本中，也建议另存一个新的测试文件：

```text
/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_wrist_camera_gui.usd
```

### 6A.1 按官方方式创建并挂载 Camera

1. 在 Stage 树选中 D405 的父级 Xform：

   ```text
   /Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405
   ```

   不要选 `d405` 下面的具体 Mesh，也不要选整个 `ee_fb_405`。
2. 执行 `Create > Xform`，重命名为 `wrist_camera_mount`，并确认它成为 `d405`
   的子节点。
3. 选中 `wrist_camera_mount`，执行 `Create > Camera`，重命名为 `wrist_camera`。
   如果 Camera 被创建在 Stage 根部，用鼠标把它拖到 `wrist_camera_mount` 下。
4. 选中 `wrist_camera`，先把它的局部 Transform 设为：

   ```text
   Translate = (0, 0, 0)
   Rotate    = (0, 0, 0)
   Scale     = (1, 1, 1)
   ```

   后续只移动和旋转 `wrist_camera_mount`，不要在 Camera 视口中拖动 Camera 本身。
5. 执行 `Window > Viewports > Viewport 2`。一个视口保持 `Perspective`，另一个视口
   在左上角相机菜单中选择 `Camera > wrist_camera`。
6. 回到 `Perspective` 视口，选中 `wrist_camera_mount`，用移动/旋转 Gizmo 把
   mount 原点放到 D405 前端镜头中心，让相机灰色视锥从 D405 镜头方向指向夹爪
   工作区。不要移动整个 `ee_fb_405` 或支架。
7. 点击视口左上角眼睛图标，选择 `Show By Type > Cameras`，确认能看到相机图标和
   视锥。若相机没有出现在 Camera Inspector 的列表中，执行
   `Tools > Robotics > Camera Inspector > Refresh`。
8. 先不要改焦距和孔径；先用默认 Perspective 成像把外参和构图调正确。D405 的
   实际内参在后续 ROS 2/传感器阶段根据标定值设置。

Isaac Sim 的相机坐标约定是 `Forward=-Z`、`Up=+Y`；世界坐标是 `+Z` 向上。不要把
   USD 四元数顺序当成欧拉角输入：[Isaac Sim Conventions 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/reference_material/reference_conventions.html)。

这正是官方 Tutorial 4 的流程：`Create > Camera`、第二视口同时查看 Camera 和
Perspective、把 Camera 拖到机器人 body 下、播放检查跟随运动；官方还特别提醒，
不要在 Camera 视口中直接移动 Camera，而应通过带正确偏移的父 Prim 固定它：[Add
Camera and Sensors to a Robot 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup_tutorials/tutorial_gui_camera_sensors.html)。

### 6A.2 Physics Scene 的设置

生成文件中只有一个：

```text
/physicsScene  (PhysicsScene)
```

选中它，在 Properties 中核对：

```text
Gravity Direction       = (0, 0, -1)
Gravity Magnitude       = 9.81 m/s²
Simulation Steps/Second = 60
Enable CCD              = On
```

如果手工操作而 Stage 中没有场景，执行 `Create > Physics > Simulation Scene`，然后
在新建的场景上填写上述值；已有场景时不要重复创建，也不要把它设成 Default Prim。
当前先不添加 Ground Plane，等基座高度和碰撞范围确认后再放置实际地面。Physics
Scene 的步频、刚体/碰撞器、CCD 和接触偏移必须分别验收；打开场景级 CCD 不等于每个
快速刚体都自动完成 per-body CCD 设置。[Physics Simulation Fundamentals
5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)

### 6A.3 这一阶段和 ROS 2 的边界

USD `Camera` Prim 只提供仿真相机，不会自动发布 ROS 2 图像。后续 ROS 2 阶段在
Action Graph 中加入 `Isaac Create Render Product` 和 `ROS 2 Camera Helper`，将
`cameraPrim` 指向上面的相机、设置 `type=rgb`、`topicName` 和 `frameId`，再用
`On Playback Tick` 驱动发布。官方相机教程的配置入口是
`Tools > Robotics > ROS 2 OmniGraphs > Camera`：[ROS 2 Cameras
5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)。

### 6A.4 分辨率、相机内参和 ROS 2 图像输出

要区分两件事：

- 选中 `wrist_camera` 后，Properties 中的 `Projection`、`Focal Length`、
  `Horizontal/Vertical Aperture`、`Clipping Range`、`Focus Distance` 和 `F-Stop`
  是光学参数（内参/成像范围），不是输出图像的像素宽高。
- GUI 视口的显示分辨率在该视口左上角的 `Viewport` 菜单中设置。官方要求使用方形
  像素，因此分辨率宽高比必须和相机孔径宽高比一致；否则会产生拉伸或裁切。[Camera
  Sensors 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)

ROS 2 的实际图像大小由 `Isaac Create Render Product` 节点的 `width`、`height` 决定，
而不是由 Camera Prim 或 Camera Inspector 决定。创建 Action Graph 后按以下顺序设置：

1. 先 `File > Save As...` 到
   `/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_wrist_camera_gui.usd`，
   不要覆盖 `robots/` 源文件。
2. 打开 `Window > Graph Editors > Action Graph`，新建图；添加 `On Playback Tick`、
   `ROS 2 Context`、`Isaac Create Render Product` 和 `ROS 2 Camera Helper`。
3. 在 `Isaac Create Render Product` 中将 `cameraPrim` 设为当前 Stage 的实际路径，
   例如 `/Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_camera`；
   设置 `width`、`height`。第一次调试建议 `640 x 480`（4:3），若相机孔径是 16:9
   则使用 `1280 x 720`，不要盲目把 GUI 视口尺寸当成 ROS 输出尺寸。
4. 将该节点的 `renderProductPath` 接到 `ROS 2 Camera Helper`，设置
   `type=rgb`、`topicName=wrist_camera/color/image_raw`、
   `frameId=wrist_camera_optical_frame`，并用 `On Playback Tick` 驱动执行端口。
5. 需要 `camera_info` 时，在同一图中加入 `ROS 2 Camera Info Helper`，让它读取同一
   Render Product；它会用输出的 `width/height` 和 Camera Prim 的焦距/孔径计算 K、P、R
   矩阵。先按 `640 x 480` 验证链路，再换生产分辨率并重新检查内参。
6. 也可以执行 `Tools > Robotics > ROS 2 OmniGraphs > Camera` 自动生成图。弹窗中
   填写 Graph Path、Camera Prim、`frameId` 并勾选要发布的 RGB/Depth；生成后仍要在
   `Isaac Create Render Product` 节点检查并修改 `width/height`。
7. 点击 `Play` 后再从 ROS 2 终端执行 `ros2 topic list`、
   `ros2 topic echo /wrist_camera/color/camera_info` 或用 `rqt_image_view` 看真实像素。
   Camera Helper 启动后会在运行会话中生成 `/Render/PostProcessing/SDGPipeline`；不要
   在它已经运行时直接把同一个 Helper 的 `type` 从 RGB 改成 Depth，应新建节点或重载
   Stage。

官方节点默认宽高为 `1280 x 720`，但本项目先用较低分辨率做稳定性验证；生产值应以
D405 的标定文件和实际输出模式为准，不能把 D455 示例的参数直接当作 D405 标定值。
节点字段定义见 [Isaac Create Render Product 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/py/source/extensions/isaacsim.core.nodes/docs/ogn/OgnIsaacCreateRenderProduct.html)，
ROS 2 连接方式见 [ROS 2 Cameras 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)。

### 停止点 B-相机/物理

- [ ] 生成输出中只有一个 `/physicsScene`，Default Prim 仍是 `/Realman_RM75`。
- [ ] `wrist_camera` 位于 D405 外壳下，局部外参与上表一致。
- [ ] 相机视口是真实渲染像素，能辨认支架、夹爪和操作区。
- [ ] Play 后相机随 `link7` 运动，没有动态 look-at 或独立漂移。
- [ ] 场景级 CCD 已开启；刚体级 CCD 和接触偏移仍按快速接触测试逐项确认。

### 6A.5 最新输出的相机复核（必须先做）

如果你打开的是当前服务器上最新的
`Realman_RM75_camera_physics_ready.usd`，Stage 树中的相机实际路径是：

```text
/Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera
```

它不是早期教程中的 `wrist_camera_mount/wrist_camera` 路径。选中
`wrist_camera`，在 `Local Transform` 中确认 `Scale=(1,1,1)`；当前静态审计发现其
局部平移约为 `(288.31,-5.09,-3.89)`，这是需要在 GUI 中优先复核的异常值。保留
`wrist_cam` 作为固定安装父节点，只移动父节点调外参，不能在 Camera 视口里拖动子
Camera。打开第二视口选择 `Camera > wrist_camera`，同时在 Perspective 视口播放，
必须看到真实像素中的 D405 外壳、夹爪和工作区；未完成这个像素检查前，不把相机标记
为“已校准”。当前文件还没有 `ROS 2 Camera Helper`，相机 ROS 2 图按第 14 节另建。

## 7. Reference 导入已准备的 OmniPicker

### 7.1 添加夹爪 Reference

只有完成第 4A 节并保存 `OmniPicker_physics_ready.usda` 后才执行本节。这里不再把
未经物理验收的原始夹爪直接接到 RM75。

1. 先选中 Stage 树的 `/World`，不要选中 `/World/RM75/link7` 或某个 Mesh。
2. 执行：

   ```text
   File > Add Reference...
   ```

3. 在文件选择器地址栏粘贴：

   ```text
   /workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usda
   ```

4. 选择 `OmniPicker_physics_ready.usda`，点击 `Open`。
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

## 7B. 将 Scout Mini 底盘加入当前 Stage

这一步针对“打开最新相机输出”的路线。它已经含有
`EE=OmniPicker_physics_ready` 夹爪变体，因此**不要再次执行第 7 节的夹爪 Add
Reference**。如果你从基础 RM75 空 Stage 重做，先完成第 7 节，再回到本节。

### 7B.1 先另存为新总装文件

1. 在 WebRTC GUI 中打开：

   ```text
   /workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd
   ```

2. 确认 Stage 树中只有一套 RM75、D405 和 OmniPicker；不要在此时修改源文件。
3. 执行 `File > Save As...`，保存为：

   ```text
   /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_mini_assembly_v001.usd
   ```

4. 后续所有移动、可见性覆盖和固定连接都写在这个新输出层。

### 7B.2 Add Reference Scout Mini

1. 停止时间线，在 Stage 树选中场景根 `/World`（不要选 RM75 的 link 或 Mesh）。
2. 执行 `File > Add Reference...`，粘贴纯底盘输出（不要再粘贴完整环境文件）：

   ```text
   /workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd
   ```

3. 将新增根节点 `/ScoutMiniChassis` 重命名为 `/World/ScoutMini`；资产内部底盘刚体应为
   `/World/ScoutMini/base_link`。不要把 Reference 拖到 `/Realman_RM75` 子树内。
4. 展开 `base_link`，确认四个轮关节、`camera_link`、`laser_link`、一个
   articulation root、8 个 RigidBody 和 7 个 Collision 都存在。
5. 纯底盘输出不包含 Camera、Warehouse、Action Graph 或外部传感器引用；如果 Stage
   仍出现这些节点，说明误加了原始 `scout_mini.usd`，应撤销该 Reference 后重新添加
   纯底盘文件。

### 7B.3 高度、地面和 Physics Scene

1. 选中 `/World/ScoutMini`，保持 `Scale=(1,1,1)`；资产作者态根平移的 Z 约为
   `0.591812`，不要直接改写源 USD。用一个新的 `/World/ScoutMount`（或直接在
   组合层的 ScoutMini 上）调整安装高度，让四个轮子的碰撞体刚好接触地面。
2. 当前 RM75 输出已经有 `/physicsScene`。组合层最终只保留一个有效 Physics Scene；
   若 Reference 展开出嵌套场景，不要再创建第二个根场景，先在 Stage/Property 中确认
   场景级重力 `(0,0,-1)`、`9.81 m/s²`、60 steps/s、CCD On。
3. `Create > Physics > Ground Plane` 创建测试地面。先只播放 2–5 秒，检查底盘不下沉、
   不弹飞、轮子不穿过地面，再进行机械臂/底盘连接。

### 7B.4 暂不把两个机器人强行合并

第一轮把 Scout 和 RM75 保持两个独立 Reference，分别验证：

- Scout 播放时四轮和 `base_link` 稳定；
- RM75/OmniPicker 播放时末端不漂移；
- 全局视角真实像素中能同时辨认底盘、机械臂、夹爪和相机支架。

只有这三项通过后，才进入下一小节的固定安装。Scout 当前没有底盘 `cmd_vel` 控制
图；不能因为它能播放就宣称 ROS 2 底盘控制已接通。

## 8A. 将 RM75 固定到 Scout Mini（第二阶段）

如果目标是移动机械臂，最终必须有明确的机械安装面和物理连接。推荐先在
`/World/ScoutMini` 下创建一个代表真实安装板的 `Xform`（例如
`/World/ScoutMini/arm_mount`），再把 RM75 的基座放到安装板上；不要把 RM75 根节点
直接缩放或随意平移来“贴合”底盘。

1. 停止时间线，先用 Transform 对齐安装板与 `/Realman_RM75` 基座，保存一个新的
   `..._mounting_test_v001.usd`。
2. 若两套资产都被 Robot Assembler 识别为 Robot Schema，执行
   `Tools > Robotics > Asset Editors > Robot Assembler`，选择 `Stage Editing`；
   Base Robot 选 `/World/ScoutMini`，Attach Robot 选 `/World/RM75`，Attach Point
   只能选择实际安装刚体/安装板，不能选择相机、轮 Mesh 或夹指 Mesh。
3. 点击 `Begin Assembly` 对齐，随后 `Assemble and Simulate` 播放 5–10 秒。出现
   瞬移、爆炸、轮子脱离或 RM75 漂移，立即 `Cancel Assemble`，回到独立 Reference
   路线，不要手动删除两个资产的 articulation root。
4. 如果 Robot Assembler 拒绝 Scout（缺少 Robot Schema），本阶段不要硬改资产；
   保持两个独立 articulation，先用 ROS 2 同时控制底盘和 RM75。等真实安装面、质量
   和固定关节方案确定后，再在单独 assembly 层建立 Physics Fixed Joint。
5. 通过固定连接后再 `File > Save As...`：

   ```text
   /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_mini_assembly_v001.usd
   ```

官方 Robot Assembler 只在两个资产具有相应 Robot Schema/Attach Point 时适用；它是
Stage Editing 的固定连接工具，不是把任意两个 USD 自动变成可控移动底盘的替代品。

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

### 9.2 当前阶段不在总装层改 drive 数值

夹爪的 drive、mimic、碰撞和物理材质必须在第 4A 节的独立输出层完成；RM75 总装层
只负责固定连接和视觉验收。不要为了让模型“看起来不抖”直接修改源 USD 或总装层的
stiffness、damping、max force 或 max velocity。确实需要调参时，先记录：

```text
Prim 路径：
关节名称：
原始 stiffness：
原始 damping：
max force / max velocity：
修改理由：
播放前后关节状态：
```

调参应在独立 physics layer 中完成，并通过 Asset Validator、独立接触测试和 ROS 2
逐关节控制回归；不要进入源 USD 文件直接保存。官方 Gain Tuner 将 stiffness 和
damping 视为关节 drive 的位置/速度双比例增益，建议先用测试结果判断，而不是用
单帧视觉位置判断：[Gain Tuner 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/ext_isaacsim_robot_setup_gain_tuner.html)。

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
- [ ] 已先单独验收夹爪，并保存 `/workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usda`。
- [ ] 总装中的 OmniPicker Reference 使用 `/workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usda`。
- [ ] OmniPicker 是 `/World/RM75` 的兄弟节点，不是 link7 的视觉子节点。
- [ ] 8 个 OmniPicker 指关节 collision Prim 已绑定显式 physics material。
- [ ] `gripper_base` 的简化 collision proxy 已存在，或已记录为何不需要外部碰撞。
- [ ] `/physicsScene` 存在且只有一个；重力 `(0,0,-1)`、`9.81 m/s²`、步频 `60`、场景 CCD 已确认。
- [ ] 最新输出中的 `/Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera` 为真实 `Camera` Prim，局部外参已通过真实像素确认；若从空 Stage 重做，才可使用 `wrist_camera_mount/wrist_camera` 命名。
- [ ] Physics Scene 和可动刚体 CCD 已确认；接触/恢复偏移没有未经测试的手工放大。
- [ ] Scout Mini Reference 使用 `/workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd`，根节点为 `/World/ScoutMini`，四轮接地且无穿模。
- [ ] 最新 RM75 输出已含 `EE=OmniPicker_physics_ready`；没有再次 Add Reference 第二套 OmniPicker。
- [ ] Scout 与 RM75 已先独立播放验证；底盘 `cmd_vel` ROS 2 控制尚未通过前，不把 Scout 标记为 ROS 2 完成。
- [ ] Robot Assembler 使用 Stage Editing。
- [ ] Base Attach Point 是 `/World/RM75/link7`，Attach Point 是 `/World/OmniPicker/gripper_base`。
- [ ] 播放 5–10 秒无瞬移、爆炸、明显抖动、穿模或悬空。
- [ ] 全局和末端近景都经过真实渲染像素检查。
- [ ] 腕部相机/Physics Scene 基线输出为 `/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd`。
- [ ] 最终装配输出保存到 `/workspace/FaSim-Isaac/outputs/gui_assembly/rm75_omnipicker_d405.usda`。
- [ ] Asset Validator 的 PhysicsRules 和 RobotRules 已运行并记录结果。

## 14. 下一阶段，不要提前混入本手册

装配 USD 通过上述清单后，再按以下顺序开展：

1. 打开 `Realman_RM75_camera_physics_ready.usd`，确认固定外参、真实腕部图像像素和
   Physics Scene；若从头 GUI 建模，则按第 6A 节创建同一相机路径；
2. 先在**当前同一个 FASIM 容器**中播放场景，确认 `/clock`、RM75 的 joint state 发布
   和 joint command 回读；当前只完成了 bridge 启动与 USD 图静态审计，还没有把外部
   ROS 2 节点驱动到实际关节，因此不能写“ROS 2 链路已验证”。
3. 为 Scout Mini 新建差速底盘 ROS 2 Graph/节点（`cmd_vel` 到四个轮关节），同时
   发布 `/tf`、里程计和底盘状态；Scout 现有文件只有 `ouster/points` 激光图，不能
   直接当作底盘控制器。
4. 启用 `isaacsim.ros2.bridge`，用 Action Graph 发布 RM75 的 `/joint_states`、
   `/tf` 和相机话题；最新 RM75 文件已 authored 关节图字段
   `/joint_states`、`/joint_command`，但有效命名空间和动态运动仍需 live echo 验收。
5. 取得或建立权威 RM75 + OmniPicker + D405 URDF/Xacro，用 ROS 2 description node
   提供 `robot_description`，另行验证 `isaacsim.ros2.urdf` 导入；
6. 以 ROS 2 topic/service 控制 Scout、七轴和 `gripper_joint`，完成 reset/step/成功
   信号；
7. 最后实现 robomimic/MimicGen 环境接口和自动数据集生成。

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
