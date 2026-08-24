# Isaac Sim 5.1.0：ROS 2 导入与控制路线

## 结论

- 本项目运行镜像为 `fasim-isaac:5.1.0`，镜像内
  `/isaac-sim/VERSION` 为 `5.1.0-rc.19+release.26219.9c81211b.gl`。
- Isaac Sim 使用 Python 3.11；镜像同时包含 `isaacsim.ros2.bridge`、
  `isaacsim.ros2.urdf` 以及 Humble/Jazzy 的内部 bridge 库。
- 项目核心开发服务器是 `manba@172.31.7.235`（Ubuntu 22.04.5、RTX 4090 D、
  49,140 MiB 显存、91 GiB 内存）；Isaac Sim、ROS 2、传感器和 MimicGen 默认在此运行。
- 本机 Ubuntu 20.04 仅作为代码同步和备用检查环境，只有 ROS 1 Noetic，不作为项目
  ROS 2 或 Isaac Sim GUI 运行环境。
- 镜像没有 `ros2` CLI、`robot_state_publisher`、`xacro`、RViz2 或 MoveIt 2，
  但内置 Humble/Jazzy 的 `rclpy`、常用消息和 DDS 库。v002 当前实测统一使用
  Jazzy bridge；模型导入与最小控制仍采用单容器，不能混用两个发行版的库路径。
- NVIDIA 已把 5.1.0 标记为不再支持的旧版本。项目仍固定使用 5.1.0 文档，
  不把 `latest` 页面的 API 或节点行为混入实现。

## 核心服务器与容器路径

通过 NoMachine TCP 4000 或 SSH 别名进入核心服务器：

```bash
ssh isaac4090-manba
cd /home/manba/lyj/isaac_sim
```

项目代码唯一放在 `/home/manba/lyj/isaac_sim`。运行脚本把服务器仓库只读挂载到
容器 `/workspace/FaSim-Isaac`；因此 GUI 的 USD Reference、脚本和输出路径分别使用
容器路径，服务器宿主机只用于同步与取回产物。ROS 2 description 节点、Isaac Sim
进程和 DDS 通信先在同一个 FASIM 容器内完成，不在多个容器之间增加 DDS 链路。

服务器启动入口：

```bash
export ACCEPT_EULA=Y
export ISAACSIM_HOST=172.31.7.235
export ISAACSIM_LIVESTREAM_PORT=49100
./scripts/run_isaac_gui.sh
```

脚本通过 host 网络将无头 Isaac Sim WebRTC 流发布到服务器 IP；客户端连接
`172.31.7.235`。等待 `Isaac Sim Full Streaming App is loaded.` 后再连接，
并确保 TCP `49100` 与 UDP `47998` 可达。

镜像与 GPU 验收遵循 NVIDIA 固定版本的[系统要求](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)
和[容器安装](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)页面；
Docker Registry 超时时，先在本机下载并校验，再用 SSH/SCP 传到服务器。

## 官方手册按需阅读

不把 NVIDIA 全站 HTML/图片镜像进仓库。每次开始相关任务时，先打开固定版本
`https://docs.isaacsim.omniverse.nvidia.com/5.1.0/index.html`，按任务读取对应章节，
再把对本项目成立的新结论写回架构或问题日志。禁止用 `latest` 页面替代 5.1.0。

本项目的第一轮阅读顺序是：安装 → GUI/Quick Tutorials → USD/Omniverse → 导入器 →
Robot Setup → 物理 → 传感器 → ROS 2 安装/教程 → 控制/MoveIt。核心入口如下：

在线固定版本入口：

- [Installation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/index.html)
- [Quick Tutorials](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/introduction/quickstart_index.html)
- [Omniverse and USD](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/omniverse_usd/index.html)
- [Importers and Exporters](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/importer_exporter/importers_exporters.html)
- [Robot Setup](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/index.html)
- [Physics](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/index.html)
- [Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/index.html)
- [ROS 2 Installation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_ros.html)
- [ROS 2 Tutorials](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/index.html)
- [Tutorial: Import URDF](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/importer_exporter/import_urdf.html)
- [ROS2 Joint Control](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)
- [ROS 2 Cameras](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)
- [ROS2 Transform Trees](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_tf.html)
- [MoveIt 2](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_moveit.html)
- [Robot Simulation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/index.html)
- [Asset Validation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/asset_validation.html)

这样官方页面始终是版本真相；仓库只保留版本、环境探测结果、适用结论和操作门禁，
不保存会过期的第三方正文副本。

## 统一架构

```text
Isaac Sim 5.1.0 container
  embedded Jazzy/Humble rclpy description node (robot_description; v002 uses Jazzy)
  isaacsim.ros2.urdf -> versioned USD robot asset
  Physics/Articulation + collisions + drives
  Action Graph:
    /joint_states  <--- ROS2 Publish Joint State
    /joint_command ---> ROS2 Subscribe Joint State ---> Articulation Controller
    /tf, camera topics <--- ROS 2 publishers
  embedded rclpy smoke-test/controller
```

ROS 2 是模型描述和控制的主入口；Isaac Sim 仍必须负责一次性的 USD 物理配置，
因为 URDF 中缺失或无法一一映射的质量、惯量、碰撞、摩擦、关节 drive 和 PhysX
求解参数不会由 ROS 2 自动补正确。

## 从零开展

### 阶段 0：准备可发布的机器人描述

当前仓库内 RM75 和 OmniPicker 只有 USD，没有 URDF/Xacro。因此不能直接执行
“Import from ROS 2 URDF Node”。先取得或建立一套权威 ROS 2 description package：

- 一个根 link，RM75 七个可动关节，明确的 joint limits、effort、velocity；
- OmniPicker 通过固定 joint 连接到 `link7`，夹爪可动关节和 mimic 关系明确；
- D405 通过固定 joint 接入 TF 树；
- 每个刚体都有质量、惯量、visual 和简化 collision；
- mesh 使用 `package://` URI，所有名称符合 USD Prim 命名规则；
- `xacro` 展开后能通过 `check_urdf`，`robot_state_publisher` 持有完整
  `robot_description` 参数；在本项目镜像中由等价的 rclpy parameter node 提供。

不要从现有组合 USD 反向猜测一份 URDF 后直接进入控制；应优先使用厂家或机器人
ROS 驱动仓库里的描述文件，并只为 OmniPicker/D405 组合关系新增项目 Xacro。

### 阶段 1：建立 ROS 2 通信基线

镜像同时带有 Humble/Jazzy bridge；当前 v002 已验证的基线是 Jazzy。选择哪一个都可以，
但 Isaac bridge、`rclpy`、消息和 DDS 库必须来自同一个发行版；单个 FASIM 容器内的
Isaac 进程和项目节点统一：

```bash
ROS_DISTRO=jazzy
RMW_IMPLEMENTATION=rmw_fastrtps_cpp
ROS_DOMAIN_ID=0
```

同时把下列镜像内路径加入运行环境：

```bash
ISAAC_ROS2=/isaac-sim/exts/isaacsim.ros2.bridge/jazzy
LD_LIBRARY_PATH="$ISAAC_ROS2/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
PYTHONPATH="$ISAAC_ROS2/rclpy${PYTHONPATH:+:$PYTHONPATH}"
```

实测 `/isaac-sim/python.sh` 在该环境下可以 import `rclpy`、`sensor_msgs`、
`geometry_msgs` 和 `tf2_ros` 并完成发布；v002 还通过了 `/joint_states`、
`/gripper/joint_states` 的 live 回读和关节运动。先用项目自带的 rclpy 探针做 pub/sub
验收；未通过时不要开始导入模型。

### 阶段 2：由 ROS 2 节点导入模型

1. 把 Xacro 在开发阶段展开为经过 `check_urdf` 验证的 URDF；运行镜像当前没有
   `xacro`，不要在启动时隐式生成。
2. 用镜像内 `rclpy` 启动项目 description parameter node，确认节点存在且
   `robot_description` 非空。
3. 在同一容器和 ROS 2 环境启动 Isaac Sim，启用 `isaacsim.ros2.bridge` 和
   `isaacsim.ros2.urdf`。
4. 在 Isaac Sim 选择 `File > Import from ROS 2 URDF Node`，填写 description
   节点名和项目内可写的 USD 输出目录后导入。
5. 固定基座机械臂使用 Static Base；不要合并需要独立运动或挂载传感器的 links；
   不默认打开全机器人 self-collision。
6. 保存导入得到的机器人资产，场景只 reference 该资产，不把机器人定义直接写进
   冰壶任务场景。

### 阶段 3：把“能导入”变成“可用模型”

按以下门禁逐项验收：

- 层级：只有一个正确的 Articulation Root，关节数、名称、方向、上下限匹配规划模型；
- 物理：每个 rigid body 有非零质量/惯量和 collider，非相邻 collider 不穿插；
- 驱动：非固定关节有 drive 或 mimic，max force/max velocity 有限且为正；
- 夹爪：指尖 collision 与摩擦材料真实存在，接触冰壶手柄时不穿透；
- 稳定：Play 后静置不爆炸、不下坠、不抖动，逐关节正负方向测试通过；
- 视觉：D405、夹爪、冰壶手柄和目标区必须用真实渲染像素和全局相机交叉确认；
- 工具：运行 `Window > Asset Validator` 的 PhysicsRules 和 RobotRules。

机械臂/夹爪调参放在独立 physics layer；场景、传感器和 ROS Action Graph 不污染
基础几何层。这样重新导入 mesh 时不会覆盖已验收的物理配置。

### 阶段 4：ROS 2 最小闭环控制

先按官方 Joint Control 教程建立最小 Action Graph：

- `On Playback Tick` 驱动图执行；
- `Isaac Read Simulation Time` 提供时间戳；
- `ROS2 Publish Joint State` 发布 `/joint_states`；
- `ROS2 Subscribe Joint State` 订阅 `/joint_command`；
- `Articulation Controller` 只绑定 RM75 + OmniPicker 的 articulation root。

先从 ROS 2 发布单关节、小幅、低速的 `sensor_msgs/msg/JointState` 命令，核对
`name` 映射和运动正方向；再进行七轴同步和夹爪开合。任何阶段都必须有急停/停止
发布后的稳定检查，不能第一步就执行抓取轨迹。

### 阶段 5：TF、相机和 MoveIt 2

1. 发布 articulation 的 `/tf`，确认 `world -> base_link -> ... -> link7 ->
   gripper -> camera` 连续且无重复 frame。
2. 给 D405 建 render product，用 ROS 2 Camera Helper 发布 RGB、depth、camera_info；
   真实查看图像并检查时间戳、frame_id 和分辨率。
3. 最小 joint control 稳定后再接 MoveIt 2。当前镜像没有 MoveIt 2，这属于后续
   独立里程碑；届时再决定扩展镜像还是使用外部 ROS 2 环境。为 RM75 建 SRDF、
   kinematics、joint limits 和 controller mapping；先 Plan，再 Execute，最后
   才做冰壶任务状态机。

## FaSim 视频的可复用经验

[FaSim 系列教程 02](https://www.bilibili.com/video/BV1w4N3zAE3H/) 展示的是：
URDF Importer UI 分别导入机械臂/夹爪，配置 drive、夹爪 RigidBody/碰撞/物理材质，
修复 mesh scale，使用 Robot Assembler 拼装，再增加 ROS 2 Graph 和力反馈抓取。
它的控制和物理验收思路可复用，但导入入口不是 ROS 2 node；本项目保持
`ROS 2 description node -> isaacsim.ros2.urdf` 的要求。

## 第一个可交付里程碑

第一个里程碑不是“推到冰壶”，而是同时满足：

1. ROS 2 description 节点提供完整 RM75 + OmniPicker + D405 模型；
2. Isaac Sim 从该节点重复导入可得到同一 USD；
3. 资产验证无基础物理错误，Play 30 秒保持稳定；
4. ROS 2 能读 `/joint_states` 并通过 `/joint_command` 逐关节控制；
5. `/tf` 连续，ROS 2 能收到一帧真实 D405 RGB 图像。

达到这里后，模型才算“可用”，再进入 VR 源示教和 Mimic 数据生成。
