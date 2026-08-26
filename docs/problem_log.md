# 问题与防复发记录

本文件是问题、根因、最终修复和防复发检查项的唯一归属。按问题追加，避免记录长终端输出。

## DEP-20260826-02 4090 Docker 死代理阻断派生镜像构建

- 状态：按用户决定暂停 4090 派生镜像部署；代码已通过 Git 快进，远端不存在
  `fasim-isaac:5.1.0-rm75-lab232` 标签。
- 现象：远端 PyPI/GitHub 可达，但 BuildKit 解析固定 ROS builder digest 时访问
  `docker.1ms.run`，尝试连接宿主 `127.0.0.1:20171` 代理并被拒绝。随后启动的本机镜像
  SSH 流式加载在用户切换到 4060 本地交付后主动停止。
- 根因：4090 Docker daemon/BuildKit 的 registry mirror 依赖一个未运行的本机代理；
  不是 Dockerfile、ROS digest 或项目依赖解析错误。
- 防复发：恢复远端部署前先检查 Docker mirror/代理，再决定直接构建或传递已校验镜像；
  中断 `docker load` 后必须核对目标 tag，不能因存在部分 layer 就宣称镜像已部署。

## SIM-20260826-01 本机 Kit 在 viewport 初始化阶段一次性原生崩溃

- 状态：同命令立即复跑通过，暂未复现；保留为本机启动稳定性观察项。
- 现象：第一次启动 100-reset manager 门禁时，Kit 在 `SimulationApp._wait_for_viewport`
  阶段生成 crash dump，尚未进入环境实例化或 reset 循环；退出码为 1。
- 根因判断：GPU 余量、驱动和宿主图形进程正常，无残留 Isaac 容器；相同镜像、缓存、
  场景和参数立即复跑后完成 100 reset 与 2 step，最大 reset 回差均为 0。因此证据不支持
  manager/reset 代码故障，当前按一次性 Kit/Vulkan viewport 启动故障处理，具体原生根因
  未能从 Python dump 确定。
- 防复发：Isaac 门禁必须检查业务成功标记，不只看进程是否启动；若崩溃发生在环境创建前，
  先检查 GPU/残留容器并允许原命令复跑一次。若连续出现则停止测试并保留 `.dmp`、
  `.py.txt` 和对应 Kit log，不用无限重试掩盖故障。

## DEP-20260826-01 Isaac Lab 2.3.2 派生镜像依赖漂移与运行门禁退出阻塞

- 状态：已修复；本机镜像完成固定版本构建、空场景 reset/单步物理和正常退出门禁；
  4090 部署仍待服务器恢复。
- 现象：`flatdict` 隔离构建缺 `pkg_resources`；宽松依赖解析到 Pin 4/NumPy 2；Isaac Lab
  要求 Starlette 0.49.1 而基础镜像 FastAPI 0.115.7 不兼容；Mink 固定的
  `typing_extensions` 又低于 ONNX 要求。Docker Hub 的 ROS manifest 偶发 EOF，容器内
  `ubuntu` 无权写默认 Kit cache；空场景完成一步后调用 `SimulationContext.stop()` 会
  在本机持续高 CPU 阻塞。
- 根因：官方包的宽松下限与已有 Isaac Sim Python 环境共同解析时会随时间漂移；基础镜像
  还包含不完整的 pip metadata。`stop()` 会触发 timeline 停止路径，本空场景测试无需它。
- 修复：固定 Isaac Lab v2.3.2 提交和兼容约束，预装 flatdict，FastAPI/Starlette 固定为
  `0.121.0/0.49.1`、`ml-dtypes=0.5.4`、`typing-extensions=4.16.0`；ROS builder 固定
  digest 并 `--pull=false`；Kit cache/log/data 显式挂载给 uid 1000。运行门禁在 reset 和
  一步 physics 后清 callbacks/instance，再关闭 App，不调用会阻塞的 `stop()`。
- 防复发：镜像构建必须核验源提交、包版本、`SimulationContext` 真实物理步和干净退出；
  不以 import-only 或 Docker 管道退出码代替业务成功标记。`pip check` 当前只剩基础镜像
  既有的 docstring-parser/usd-core/pyjwt/lxml metadata 问题；不得为了补 `usd-core`
  metadata 覆盖 Isaac Sim 内置 `pxr`。

## VR-20260825-02 将未使用的 VRP1 预留字节误判为“协议无 A 键”

- 状态：已修正；Quest A/B 人工 episode 边界的本地协议/状态机/HDF5 门禁通过。
- 现象：旧文档声称“VRP1 84 字节只有 pose/grip/trigger，没有 A 键字段”，导致
  采集 reset 设计被错误推迟为需要扩展协议。
- 根因：只查看当前 encoder 将 `+33..+35` 写零的行为，没有先审计用户指定的
  `/home/lyj/orin_VR`。协议固定块本来就保留了 3 bytes，只是本项目尚未赋予语义。
- 修复：保持 84-byte VRP1，右手 `+33/+34` 分别携带 A=成功提交、B=放弃的
  `uint8` 按下沿序号；C++ 首帧建基线、支持 wrap，浏览器重载回零不触发幽灵事件。
  采集改为人工 A commit/B abort，任务质量指标不自动结束 episode。
- 防复发：对固定长协议先列出完整 byte layout，区分“格式没有空间”和“当前
  implementation 未使用”；用户给出参考项目时先审计它的发送端、解码端和断线基线。

## MIMIC-20260825-01 S4 预检逐个初始化导致 tensor view 失效

- 状态：已修复；v003 direct-PhysX 100 次 reset 门禁通过。
- 现象：先执行 `World.reset()`，再分别对 Articulation/RigidPrim/XFormPrim 调用
  `initialize()` 时，日志持续出现 `Simulation view object is invalidated and cannot be
  used again`；进程退出码仍可能为 0，但没有业务成功标记。
- 根因：多个 wrapper 分别建立/失效 simulation view，后续 reset 使用了已经被重建
  timeline 失效的 tensor view；不是 v003 USD 依赖损坏。
- 修复：所有 wrapper 先统一 `world.scene.add(...)`，然后只调用一次 `world.reset()` 建立
  simulation view；100 次同 seed reset、100 次 action 和严格 3×physics step 通过。
- 防复发：World-owned wrapper 必须先全部加入 scene 再做一次 reset；Isaac 测试同时要求
  明确业务成功标记，不能只根据 Docker/管道退出码判定通过。

## VR-20260825-01 未经参考项目审计误引入 TLS

- 状态：已修复；测试证书和私钥已删除，TLS 代码/配置/文档未进入 Git 历史。
- 现象：在迁移 VR 前，曾按通用 WebXR 安全上下文经验加入 HTTPS/WSS、证书和私钥，
  与用户要求的参考项目 HTTP/直接 WebSocket 路线不一致。
- 根因：先做了通用方案推断，没有先逐文件审计用户指定的 OpenArm VR 实现；把“浏览器
  可能要求安全上下文”错误地等同于“项目必须自己实现 TLS”。
- 修复：正式包 `isaac_vr` 原样迁入上游 `web/` 和协议/mapper/WebSocket 核心，用哈希
  门禁禁止漂移；只在 RM75 薄节点中改话题与建锚来源。Quest 若限制 HTTP WebXR，使用
  NVIDIA 文档给出的精确 insecure origin 信任设置，不改变项目传输协议。
- 防复发：用户指定参考实现时，先记录来源提交、逐项区分“原样复用”和“必要适配”，
  再写代码；不能以通用最佳实践覆盖用户已冻结的行为。

## ROS2-20260821-05 阶段 E headless 轨迹后端联调竞态

- 状态：已修复；4090 派生镜像内真实 v002 smoke 已通过。
- 现象：直接用 Docker 默认 entrypoint 启动 Python smoke 时，脚本没有执行；改用
  `--entrypoint /isaac-sim/python.sh` 后，Bridge 还曾因缺少内部 Jazzy 的环境路径而失败；
  场景加载后立即初始化 articulation 会出现 `No USD stage attached`；分别对后端和测试
  节点调用 `spin_once` 时，后端虽发布命令但测试端收不到 `/joint_command`。
- 根因：`runheadless.sh` 不是 Python entrypoint；Bridge 的 Jazzy fallback 需要显式
  `ROS_DISTRO=jazzy`、`RMW_IMPLEMENTATION=rmw_fastrtps_cpp`、内部 `rclpy` 的
  `PYTHONPATH` 和库目录；headless Kit 在 `Play` 前几帧才把 `PhysicsScene` 附着给 PhysX；
  单独 spin 两个节点让同一进程中的 DDS 回调交付出现竞态。
- 修复：smoke 固定使用 Python entrypoint 和 Jazzy 环境；`Play` 后等待 30 个 Kit 更新帧
  再初始化 `Articulation`；后端与测试节点加入同一个 `SingleThreadedExecutor`。最终
  `RM75_TARGET_PIPELINE_V002_SMOKE_OK`，`joint1_delta=0.079996`、夹爪
  `0.299790 rad`。
- 防复发：所有独占 Isaac headless ROS 2 门禁先确认唯一 Kit 进程、正确 entrypoint、
  Jazzy 环境、stage load 完成和 Play 后 PhysX 附着；多节点 smoke 使用共享 executor，
  不把“后端核心单测通过”当作 Isaac topic 闭环通过。

## DEP-20260820-02 4090 派生镜像构建时无法解析 PyPI

- 状态：已绕过并验证；4090 已生成 `fasim-isaac:5.1.0-rm75`，远端容器运行门禁通过。
- 现象：首次在 4090 执行 Docker build 时，`docker/dockerfile:1` 前端请求被代理拒绝；
  去掉外部 syntax 前端后，`pip` 报 `Temporary failure in name resolution`，不能访问
  PyPI。基础镜像和 Git 工作树本身没有问题。
- 根因：4090 的 Docker/PyPI 出口 DNS 受限；不是 Mink wheel 或 Python ABI 不兼容。
- 修复：Dockerfile 改为内置解析器可用的旧式语法，并提供 `RM75_OFFLINE=1` 与
  `docker/wheelhouse/` 入口。可联网端仅下载 13 个 Python 3.11 x86_64 wheels，作为
  临时构建输入放到 4090；构建后移出 Git 工作树，未提交二进制。
- 验证：4090 离线构建安装 `mink==1.1.0`、`mujoco==3.3.6`、DAQP 后端；镜像内
  `RM75_MINK_IMAGE_OK`、`RM75_MINK_RUNTIME_OK` 和运行用户/版本检查均通过，
  `/home/manba/lyj/isaac_sim` 保持干净。
- 防复发：默认先尝试在线构建；DNS/代理失败时只传递依赖 wheels，不把 wheelhouse、
  镜像 tar 或手工复制的代码提交/覆盖 Git 仓库；完成后检查 `git status --short` 和
  镜像标签，基础 `fasim-isaac:5.1.0` 不覆盖。

## ROS2-20260820-04 首帧状态与目标回调竞态

- 状态：已修复并通过 11 项宿主机控制核心测试及 ROS 节点 fake-message smoke。
- 现象：ROS 节点已收到第一帧 `/joint_states`，但在控制定时器第一次执行前收到
  `/rm75/joint_target` 时，目标被拒绝为 `initialize from measured state before accepting a target`。
- 根因：原适配器只在 timer 中用测量状态初始化，状态回调和目标回调之间存在正常的
  ROS executor 调度窗口；目标消息本身没有问题。
- 修复：`rm75_controller_node` 和 `rm75_target_adapter_node` 在首帧状态校验通过后立即
  seed 控制核心；目标适配器核心暴露显式 `initialize()`，下一次 timer 仍按同一固定周期
  输出。非法/越限首帧会进入 `invalid_joint_state`，不会把坏状态写给 JTC。
- 防复发：所有 ROS 适配器都要覆盖“状态→目标先于 timer”的顺序测试；启动时必须先等
  到一帧合法状态，不能把合成目标消息到达当成控制器已激活。

## ROS2-20260820-03 控制桥 v002 真实 Isaac 闭环门禁未完成

- 状态：控制桥已在 FASIM Jazzy runtime 启动，合成 ROS 2 pub/sub 已通过；真实 v002
  Isaac 闭环等待下一次独占 Isaac 进程运行，不能标记为完整通过。
- 现象：在当前 WebRTC GUI 容器中只读探测 `/joint_states` 2 秒，收到 `0` 条消息。
  容器内现有 Kit 进程仍在提供远程 GUI，不能为了测试再启动第二个 `SimulationApp`。
- 根因判断：当前 GUI 会话没有处于已加载并 Play 的 v002 场景状态（具体是空 Stage、暂停
  或客户端未触发播放尚未进一步破坏会话确认）；这不是控制核心或 ROS2 import 失败。
- 已验证：`control/rm75_controller_node.py` 在 Jazzy bridge 中可以启动；用合成
  `/joint_states` 与 `/rm75/joint_target` 运行 40 个周期，产生受限的 `/joint_command`
  并输出 `ROS2_CONTROLLER_ADAPTER_OK`。`scripts/test_rm75_controller_v002.py` 已准备
  为单进程 Isaac+rclpy 闭环门禁。
- 防复发：完整 v002 控制器 smoke 必须在唯一 Isaac Sim 进程中运行，先确认 Stage 已加载
  并 Play，再检查 `/joint_states`；不要在 WebRTC GUI 仍运行时启动第二个 Kit，也不要把
  合成 ROS2 测试当作 PhysX 运动通过。

## ROS2-20260820-02 v002 组合图与单 articulation 实测修复

- 状态：已修复；静态 v002 校验和单容器 live ROS 2 运动测试均通过。
- 现象：初次把 OmniPicker 独立 `root_joint` 当作控制目标会得到无效 articulation；
  直接 reference RM75 的 `/Graph` 时，图内绝对连接仍指向源 `/Graph`，且示例
  `nodeNamespace=isaac` 会把话题隐藏到 `/isaac/...`。另一次测试误用了 Humble 的
  rclpy 路径，容器实际加载 Jazzy bridge，出现动态库符号错误。
- 根因：Robot Assembler 组合层已停用夹爪源 root，夹爪和 RM75 是一个 15-DOF
  articulation；USD reference 不会自动重写图内绝对连接；不同 ROS 发行版的 bridge
  库不能混用。
- 修复：v002 将两个图都绑定到
  `/World/RM75Mount/RM75/root_joint`，重写图内连接到各自 graph 前缀，清空 namespace，
  夹爪图关闭重复 Clock/Service；live 测试统一设置 `ROS_DISTRO=jazzy`、
  `RMW_IMPLEMENTATION=rmw_fastrtps_cpp` 和 Jazzy 的 `PYTHONPATH/LD_LIBRARY_PATH`。
- 防复发：先运行 `scripts/validate_rm75_scout_curling_scene_v002.py`，再运行唯一
  Isaac Sim 进程的 `scripts/test_rm75_curling_ros2.py`；不要实例化独立夹爪 root，也
  不要混用 Humble/Jazzy bridge 路径。官方依据：[ROS 2 Reference Architecture 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)、
  [ROS 2 Joint Control 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)。

## PHYS-20260820-01 冰壶手柄碰撞与夹爪接触材料补齐

- 状态：已写入 v002 组合层并通过静态 USD 校验；尚未把低速推手柄作为独立接触力/穿模
  场景验收，因此不宣称“绝对不穿模”。
- 修复：手柄新增 `HandleBar` Capsule 和 `HandleHub` Cylinder，绑定 `HandleContact`
  （静/动摩擦 `0.60/0.45`、恢复 `0`）；四个运动指 link 绑定 `FingerContact`
  （`0.80/0.60`、恢复 `0`）。原 OmniPicker 输出已有的全 link `PhysicsMaterial`
  （`1.0/0.8`）保留，指 link 的直接 physics binding 用于夹爪-手柄接触。
- 防复发：接触材料是 PhysX 物理参数，不是 render 材质；碰撞代理必须带
  `PhysicsCollisionAPI`，并在 Play/真实像素中检查接触，不能因为看到碰撞体或材质关系
  就认定没有穿模。官方依据：[Physics Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)。

## USD-20260820-03 Isaac Sim 5.1 加载旧版本生成的纯底盘后原生崩溃

- 状态：已修复并通过容器内 headless 加载/短步进验证。
- 症状：WebRTC 客户端无画面，Kit 进程在选中/切换 USD 可见性后退出；崩溃栈位于
  Isaac Sim 5.1 的 `libusd_usdGeom.so`，读取 `xformOpOrder` 时触发 abort。主机仍有约
  87 GB 可用内存、4090 显存仅占 16 MiB，不是 OOM。
- 根因判断：旧 canonical `scout_mini_chassis_only.usd` 是用本机 USD 0.26 生成的二进制
  layer，而镜像 `fasim-isaac:5.1.0` 使用 USD 0.24.5；跨 USD 版本直接复用该二进制层
  可能触发 Isaac Sim 原生解析崩溃。完整 Scout 的 Warehouse/4.5 传感器组合仍是
  另一个独立的负载过重问题。
- 修复：在 `fasim-isaac:5.1.0` 内运行 `scripts/extract_scout_chassis.py` 重新生成
  canonical 文件 `outputs/gui_assembly/scout_mini_chassis_only.usd`；旧的 USD 0.26
  中间文件已在 2026-08-25 output 清理时移入回收站。新的 SHA-256 为
  `654d632157455f6217fe7e23172f83df914a684bb4f2b75faba255e8c2fdc938`。
- 防复发：所有 Isaac Sim 将要加载的二进制 USD 生成/flatten 操作都在同一 `5.1.0`
  容器内完成；GUI 只加载新 canonical 或 ASCII USDA，加载前先核对 SHA-256；不再把完整
  `scout_mini.usd` 或宿主机 USD 0.26 产物直接 Add Reference。

## GUI-20260820-02 完整 Scout Mini 导入导致 WebRTC 无画面

- 状态：已恢复；纯底盘已进入当前 v003，原始完整场景已移入回收站。
- 症状：加载原始 `scout_mini.usd` 后 WebRTC 客户端无界面，Kit 进程 CPU 约 138%、
  RSS 约 11.8 GB；日志持续出现 4.5 RealSense/Ouster/Warehouse 引用解析和 Hydra
  多相机警告，49100 端口仍在监听。
- 根因：原始 USD 同时包含 Warehouse、RealSense D455、Ouster 和 Action Graph；远程
  4.5 资产不可解析却仍触发组合/渲染开销。4090 GPU 显存当时仅约 2.1 GB，排除显存
  OOM。
- 修复：停止失去响应的 GUI；运行 `scripts/extract_scout_chassis.py`，只保留
  `/scout_mini` 子树并停用外部传感器子节点，再 flatten 成无外部依赖的
  `outputs/gui_assembly/scout_mini_chassis_only.usd`；重启空 Stage WebRTC GUI。
- 防复发：总装只 Add Reference 纯底盘输出；不恢复原始 `scout_mini.usd` 到当前
  output。出现无画面时先查 CPU/RSS、Kit 日志和端口，不要重复启动第二个 Isaac Sim。

## USD-20260820-01 最新 RM75 输出已含夹爪变体，不能重复导入

- 状态：已确认并进入 v003；不得重复导入夹爪。
- 证据：`outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd` 根层的
  `EE` variant selection 为 `OmniPicker_physics_ready`，其 payload 为
  `configuration/Realman_RM75_EE_OmniPicker_physics_ready.usd`。
- 影响：在该文件上再次 Add Reference `OmniPicker_physics_ready.usd` 会得到两套
  夹爪，并可能造成重叠刚体/固定关节。
- 防复发：继续建模前先 `File > Save As...` 为新的组合输出；仅在打开基础
  `Realman_RM75.usd` 的空 Stage 时单独导入夹爪。

## CAM-20260820-01 最新 GUI 相机外参与 ROS 2 图未完成验收

- 状态：v003 外参与真实像素已修复并通过；ROS 2 Camera Helper 仍是后续独立门禁。
- 证据：最新 Camera Prim 路径为
  `/Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405/wrist_cam/wrist_camera`，
  子 Camera 局部平移约 `(288.31,-5.09,-3.89)`；根层没有 ROS 2 Camera Helper。
- 根因：GUI 重挂 Camera 时保留了原世界位姿，把约 `288 m` 的位置写成了子 Camera
  局部平移；父级和 stage 单位均正常，不是 D405 没有绑定到 link7。
- 处理：v003 把固定外参写到 `wrist_cam`，Camera 子 Prim 归一为 identity-local，并新增
  `720×640` 场景相机和 `225×225` 腕部 RenderProduct。本机 headless 真实 RGB 已人工
  查看：全局图交叉确认整机和冰壶，腕部图确认夹爪与把手，无黑屏、近裁剪或异常滚转。
- 防复发：重挂相机后先检查每级 local/world transform 和米制范围，再做双视角真实像素
  验收；后续按 NVIDIA 5.1.0 ROS 2 Camera 教程另建 Helper，不把 RenderProduct 当成
  ROS 2 图像话题已接通。

## ROS2-20260820-01 RM75/Scout ROS 2 链路尚未端到端验证

- 状态：Isaac Sim ROS 2 bridge 启动成功，链路未通过。
- 证据：Kit 日志出现 `rclpy loaded`；RM75 静态图 authored joint state、joint command
  和 Clock 节点；Scout 静态图只有 `ouster/points` RTX LiDAR Helper，没有 `cmd_vel`
  或差速驱动节点。
- 防复发：必须在同一个 FASIM 容器中加载组合 Stage、Play，然后由外部 ROS 2 节点
  live echo `/clock`/joint state 并发送 command 观察实际关节/轮子运动；完成前不标记
  ROS 2 控制已接通，也不启动第二个 DDS 容器。

## EXT-20260814-01 Scout Mini USD 外部资产引用无法在 4090 容器解析

- 状态：已提取 `scout_mini_chassis_only.usd` 并接入 v003；完整源仓库、环境场景和中间
  文件已在 2026-08-25 output 清理中移入系统回收站。
- 症状：`scout_mini.usd` 和 `new.usd` 能打开，但静态加载提示 RealSense、Ouster、
  Warehouse/Office 的远程引用无法打开；因此 Stage 中没有完整的 Camera Prim。`new.usd`
  另外含有作者机器的 `/home/byengjae/isaacsim/...` 绝对路径。
- 根因：外部仓库保存的是 Isaac Sim 4.5 时代的远程资产 URI/本机绝对路径；4090 当前
  网络不能访问这些 URI，且项目运行版本固定为 5.1.0。
- 防复发检查：当前只允许总装 Reference
  `outputs/gui_assembly/scout_mini_chassis_only.usd`；不要恢复 4.5 完整场景当作底盘，
  需要重新提取时先审计 references/payloads，并用 v003 validator 检查依赖闭包。

## GUI-20260814-01 4090 WebRTC 客户端停在最后一帧

- 状态：已完成只读排查；本轮未重启，等待确认相机是否已经 `Save As` 到输出目录。
- 症状：用户在手工创建腕部相机后反馈 GUI 似乎卡死。客户端可能仍显示 WebRTC 的
  最后一帧，但服务器端已经没有对应的 Isaac Sim 会话。
- 证据（4090 `isaac4090-manba`）：`docker ps` 无运行容器；仅有
  `fasim-isaac-webrtc` 于 `2026-08-12T08:04:16Z` 退出，退出码 `0`、`OOMKilled=false`；
  `pgrep` 未发现 `isaac-sim`/Kit 进程。GPU 的约 `29.8 GiB` 由三个独立 Python 进程占用，
  不是 Isaac；主机 `free -h` 显示约 `68 GiB` 可用内存，未见 Linux OOM/Xid 记录。
- 附带日志：上一会话退出前有 PhysX Support UI 的 `Accessed invalid null prim`，以及
  对 OmniPicker instance proxy authoring 的警告；这些会使选择/编辑不可靠，但不能据此
  断言本轮是显存 OOM。
- 处理规则：不要为了恢复画面直接结束那三个非 Isaac Python 进程；先确认输出 USD 是否
  已保存。未保存的 GUI 改动在 `--rm` 容器退出后不能从服务器会话恢复。确认后再启动
  `scripts/run_isaac_gui.sh`，首轮保持单视口、低分辨率并保留日志。
- 防复发检查：启动前记录 `docker ps`、`nvidia-smi` 和最新 Kit 日志；保存前确认标题栏
  指向 `outputs/gui_assembly`；遇到失效选择时先清空选择并重载 Stage，不继续拖拽 null
  prim。

## USD-20260814-01 Kit Python 直接写 Physics Scene 时 PhysxSchema 未注册

- 状态：已修复；输出 `Realman_RM75_camera_physics_ready.usd` 已成功生成并通过
  `UsdPhysics.Scene`、`PhysxSceneAPI` 静态读取。
- 症状：在不启动第二个 Kit 应用的容器 Python 进程中，导入 `PhysxSchema` 后直接
  `PhysxSceneAPI.Apply()` 报 schema 未正确注册；不能因为该错误而重启正在提供
  WebRTC 的 GUI 容器。
- 根因：Isaac Sim 的生成 PhysX schema 插件不一定在纯 Kit Python 进程启动时已经
  注册。问题不在 USD 输入文件，也不在容器 GPU。
- 修复步骤：生成脚本优先注册 `PhysxSchema` 插件；若当前进程仍无法 Apply，则写入
  同名的官方 schema API 元数据和 `physxScene:timeStepsPerSecond`/
  `physxScene:enableCCD` 属性。打开输出文件时由完整 Isaac Sim 解析为
  `PhysxSceneAPI`，属性已验证为非 custom、可读且 authored。
- 防复发检查：不在已有 GUI 容器中启动第二个 `SimulationApp`；运行脚本后静态检查
  `/physicsScene` 的类型、API metadata、步频和 CCD，再在 GUI Properties 中确认一次。
- 官方依据：[Physics Simulation Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)。

## USD-20260812-01 OmniPicker GUI 保存失败且材质绑定落在 instance proxy

- 状态：根因已定位；源 `OmniPicker.usd` 未修改，输出目录没有生成半成品文件；需按
  修正后的两阶段 GUI 步骤重新操作。随后 GUI 容器于 `2026-08-12 08:04:16Z`
  退出，退出码 `0` 且 `OOMKilled=false`；这更像会话/应用结束，不是显存 OOM。
- 症状：在夹爪 Stage 中按保存时，GUI 报无法写入
  `/workspace/FaSim-Isaac/robots/grippers/OmniPicker/OmniPicker.usd`。同时日志出现
  `Cannot create property spec ... authoring to an instance proxy is not allowed`。重启后
  再次 `Save As` 时，目标实际填成了只读源目录下的
  `OminiPicker_physics_ready.usd`（`OminiPicker` 拼写错误）。
- 根因：项目仓库在容器内以只读方式挂载，`Ctrl+S`/`File > Save` 会尝试覆盖源 USD；
  夹爪的 8 个 `collisions` 父级又是 `instanceable=true`，其后代 `World` 是只读的
  instance proxy，不能直接 author Physics Material binding。
- 证据：4090 容器日志明确记录 `Unable to open .../OmniPicker.usd for writing`、
  `Failed to save layer ... due to permission issue`；对
  `outputs/gui_assembly` 的写入探针成功，故不是输出目录权限问题。退出前还出现
  `RuntimeError: Accessed invalid null prim` 和 `KeyError: <class 'NoneType'>`，来自
  PhysX Support UI 的选择/操纵器刷新；它们是本次 GUI 异常退出前的附带错误。
- 修复步骤：源 USD 只读打开后立即 `File > Save As...` 到
  `/workspace/FaSim-Isaac/outputs/gui_assembly/OmniPicker_physics_ready.usd`；严禁把
  目标写到 `robots/grippers/OmniPicker`，并确认文件名是 `OmniPicker`。先把
  8 个 `.../collisions` 父级设为 non-instanceable，再对子级 `World` 绑定物理材质。
  不要把项目挂载改成可写，也不要把材质写回 `robots/` 源文件。
- 防复发检查：保存前确认标题/当前层路径指向 `outputs/gui_assembly`；材质绑定前确认
  目标 Prim 不是 instance proxy；保存后检查输出文件存在且源文件 mtime/hash 未变。
- 官方依据：[Omniverse USD Instancing](https://docs.omniverse.nvidia.com/usd/latest/learn-openusd/independent/modularity-guide/instancing.html)、
  [Isaac Sim 5.1.0 Asset Structure](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/asset_structure.html)。

## USD-20260812-02 OmniPicker 碰撞代理显示与 null prim 选择错误

- 状态：已定位为当前 GUI 输出层的选择/绑定问题；`OmniPicker_physics_ready.usd` 只作
  诊断中间文件，不能作为最终夹爪资产。
- 症状：给碰撞体绑定材质后视口出现原本没有的夹指部件；点击其中一个部件时，控制台
  连续出现 `RuntimeError: Accessed invalid null prim`。
- 证据：保存层只新增 `/OmniPicker/PhysicsMaterial` 和材质关系，没有新增 Mesh；只有
  `/OmniPicker/narrow1_Link/collisions` 被写成 `instanceable=false`，其余 7 个绑定
  被写在 `*_Link` 根部，目标不是碰撞子级。源碰撞子树的 Xform 使用 `purpose=guide`，
  因此打开 Collider/Guide 显示时会出现灰色代理。错误堆栈来自
  `omni.physxsupportui` 的 selection/manipulator 刷新，说明选中的是失效的实例代理或
  已被重建的 prototype，不是有效可编辑 Prim。
- 影响：null prim 本身不会给刚体增加力或修改碰撞，但会让 PhysX 操纵器持续报错，
  选择、变换和后续保存都不可靠；当前材质绑定也没有达到“8 个 World 碰撞体各自绑定”
  的验收条件。
- 修复步骤：清空选择并关闭 `Show By Type > Physics > Colliders`；从源 USD 重新建立
  输出副本，逐个将 8 个 `.../collisions` 父级设为 non-instanceable，再从 Stage 树
  选中准确的 `.../World` 子级绑定材质。每次绑定后检查 Prim Path，禁止在 link 根部或
  `__Prototype_*` 上操作。
- 防复发检查：截图/保存前恢复 `Purpose=Render`；Material Binding 关系必须落在 8 个
  `.../World`，且 Stage 树不再显示旧的 prototype 选择；出现 null prim 时先重选或重开
  Stage，不要继续拖拽该对象。
- 官方依据：[Omniverse USD Instancing](https://docs.omniverse.nvidia.com/usd/latest/learn-openusd/independent/modularity-guide/instancing.html)。

## DEP-20260812-01 RTX 4060 Ti 8GB 启动 Isaac Sim GUI 后主机级卡死/重启

- 状态：本机暂停 GUI 启动；已完成只读排查，尚未在本机复现，不能把根因定为单一
  的显存 OOM。
- 症状：用户反馈执行当前 Isaac Sim GUI 启动教程后机器卡死；日志显示上一轮 boot
  于 `2026-08-12 10:12:55` 左右结束，下一轮 boot 于 `10:14:41` 开始，属于主机级
  重启而不是普通 GUI 进程退出。
- 实测硬件：`NVIDIA GeForce RTX 4060 Ti`，显存 `8188 MiB`，驱动
  `570.133.20`；当前空闲时仅约 `490 MiB` 被占用。主机内存约 `31 GiB`，当前可用
  约 `27 GiB`，交换分区 `2 GiB`。
- GPU 链路：旧 Isaac 容器配置包含 `--gpus all`，容器内日志曾到达 `app ready` 和
  `Isaac Sim Full Streaming App is loaded.`，说明不是“显卡未传入容器”。旧容器的
  `exit 137` 发生在后续手动停止旧场景时，且 `OOMKilled=false`，不能作为本次显存
  OOM 证据。
- 日志结论：本次上一轮 boot 的时间窗口内没有发现 Linux OOM、NVIDIA Xid、GPU
  fallen-off 或 CUDA 驱动错误；硬重启可能使最后的 GPU 错误未落盘，因此保留未定性。
- 风险判定：Isaac Sim 5.1.0 官方最低 GPU 是 RTX 4080、`16 GB` VRAM；本机 8GB
  明显低于最低线，复杂 USD、多个视口、传感器或较高分辨率渲染时很容易进入显存
  压力区。换用至少 16GB、实际工作建议 24GB 以上显存的设备。
- 防复发检查：换机后先运行 `nvidia-smi --query-gpu=name,memory.total,driver_version
  --format=csv`、`free -h` 和 `docker run --rm --gpus all ubuntu nvidia-smi`；确认
  显存、主机内存和容器 GPU 映射后，才启动空 Stage。首次 GUI 测试保持单视口、低
  分辨率，不立刻加载旧水果场景或多路相机，并保留容器日志。
- 官方依据：[Isaac Sim 5.1.0 系统要求](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)、
  [容器 GPU 验证与部署](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)、
  [显存优化建议](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/reference_material/sim_performance_optimization_handbook.html)。

## GRASP-20260811-01 原版 Inspire 夹爪穿过苹果且无法带起

- 状态：运行时消除穿模并跑通；原版 USD 保持未改动，最终 USD 仍需正式启用碰撞。
- 影响：早期夹指直接穿过苹果；增加硬碰撞后若沿用旧抓取高度和 100 N 闭合力，
  苹果又会被挤飞，不能形成可信示教。
- 根因：夹爪资产虽然包含 pad collision mesh，但没有任何 Prim 应用
  `UsdPhysics.CollisionAPI`；旧抓取点还高于苹果中心 `25 mm`，闭合目标过深。
- 阶段性处理：在 USD session layer 复制左右 pad 网格并应用 convex-hull collision；
  抓取平面改到苹果中心，降低闭合力并保留固定约束完成搬运。释放前先张开夹爪；
  停用约束时连续清零苹果线速度和角速度，消除约束与碰撞对抗积累的释放冲量。
  原始 `grasp_fruits.usd` 不写入任何修改。
- 防复发检查：
  1. 不以关节能闭合或视觉重合替代碰撞检查；枚举夹指/软垫的 CollisionAPI。
  2. 物理抓取验收必须确认接触、抬升高度和释放后的稳定位置。
  3. 数据集元数据必须标注 `runtime_pad_convex_hulls_plus_fixed_joint`，避免把当前
     轨迹误称为纯接触物理示教。
  4. 新 USD 启用真实夹指碰撞后，删除运行时约束并复跑相同验收。
- 验证：接触闭合时苹果位移为 `0`，真实像素确认苹果位于两指之间且未穿模；
  抬升 `0.1958 m`，放置前水平误差 `0.00744 m`，自然落稳后误差 `0.03341 m`。

## CAM-20260811-03 原版全局相机画面横倒约 90°

- 状态：输出已修正，原版相机 USD 保持未改动。
- 影响：截图和数据视频需要侧着观看，不适合直接交付。
- 根因：原版 `/World/grasp_fruits/empty/global_camera` 的画面 up 与相机视平面内的
  世界 Z 投影夹角为 `83.9°`；这是相机 authored roll，不是场景整体旋转。
- 最终处理：截图、HDF5 RGB 和 MP4 输出统一执行逆时针 90° 像素旋转；不运行时
  look-at，也不写回相机位姿。MP4 使用 H.264/yuv420p、10 FPS 和 faststart。
- 防复发检查：查看首帧、抓取帧、抬升帧和末帧真实像素；用 ffprobe 核对视频方向、
  分辨率、帧数和时长，并完整解码一次确认无损坏。
- 验证：输出为 `360×640`，233 帧、23.3 秒；抽取视频中帧确认方向转正且苹果随
  夹爪抬升。

## CAM-20260807-01 腕部相机视角不符合真实 eye-in-hand 安装

- 状态：部分修复；真实机械装配已恢复，腕部构图仍需在不移动整套支架的前提下重新标定。
- 影响：早期截图虽然能看到水果，但相机被脚本单独瞄准目标；随后机械臂回弹到竖直姿态、夹爪不在有效画面内，不能用于 VLA 数据。
- 直接根因：
  - 相机最初挂在夹爪子树但使用动态 look-at，不能代表固定外参。
  - USD 只写关节初始 state，没有同步 drive target，物理启动后姿态回弹。
  - 原 RM75 D405 支架与当前 OmniPicker 的横向偏置、高度不适配，镜头容易看不到或被夹爪遮挡。
- 流程根因：只验证了层级和位姿，没有把腕部像素与全局画面交叉核对；曾把货架边缘误认为夹爪。调整父级 Xform 时一度覆盖原 `xformOpOrder`，遗漏 `rotateX:unitsResolve`，导致光轴错误。
- 最终修复：
  - 相机位于 RM75 原 `ee_fb_405/camera_stand_d405/d405` 下，D405 外壳与镜头一起移动。
  - D405 父级保持 RM75 原生零平移和完整 translate/orient/scale/rotateX 操作顺序，不通过移动整套支架改善构图。
  - 相机局部朝向当前为 `(0, 0.70710677, 0, -0.70710677)`，沿夹爪工作方向；恢复真实支架后当前腕部图尚未看到夹爪，不能宣称最终构图已经通过。
  - 任务姿态同时写入关节 state 和 drive target；截图脚本再次设置并保持相同目标。
- 防复发检查：
  1. 腕部相机不得按水果坐标动态 look-at。
  2. 同时打印 camera、link7、gripper_base 位姿，并用全局图确认实际姿态。
  3. 腕部图下方必须能辨认 OmniPicker，中央必须保留操作区；不能以轮廓猜测物体身份。
  4. 检查大面积黑屏、近裁剪、外壳遮挡和滚转方向。
  5. 覆盖 USD Xform 前读取并保留完整 `xformOpOrder`。
  6. 仿真关节姿态必须同时验证 state、drive target 和实际步进后的结果。
- 验证：当时的 1280×720 图中香蕉居中、苹果可见，headless 加载和物理短步进通过；但画面下方的大块黑白部件后来确认包含未停用的 AIDAL 末端，不能作为“只看到 OmniPicker”的最终验收，见 `CAM-20260807-02`。
- 2026-08-08 复核：最新实际渲染仍未看到夹爪。数值诊断确认相机光轴与夹爪 `+Z` 工作轴点积为 `1.0`，两轴已经平行；夹爪基座在相机坐标中为 `(-0.5, -133.22, -27.85) mm`，主要问题是侧向偏置和近距离视场，不是绕工具轴相差 `90°`。将夹爪绕工具轴试转 `+90°` 后全局外观按预期改变、腕部图基本不变，因此未保留该试转。
- 功能提交：`508ddba`（修复：校准腕部相机安装与任务姿态）。

## CAM-20260807-02 腕部出现两套相机外观

- 状态：已修复。
- 影响：全局画面里腕部同时出现 D405 和另一套相机形状组件，容易误认为 OmniPicker 自带第二个相机。
- 根因：组合机器人引用的 `RM75_aidal.usd` 在 `link7/ee_aidal` 直接加载了可见 AIDAL 末端组件，其中含名为 `camera` 的 Xform/网格；它不受基础资产 `link7/ee` 下的 `EE=None` 变体隐藏控制。启用 `ee_fb_405` 后，两套 RM75 末端外观同时可见。
- 来源结论：额外组件来自 RM75，不来自 OmniPicker；最终场景中 OmniPicker 子树没有 `Camera` Prim，也没有名称含 camera/sensor/d405 的组件。
- 最终修复：在组合层停用 `/World/RM75_OmniPicker/Realman_RM75/link7/ee_aidal`，只保留 `link7/ee/ee_fb_405` 的 D405、唯一腕部 `Camera` Prim和 OmniPicker。
- 防复发检查：
  1. 组合 RM75 末端时同时检查 `link7/ee/*` 变体组件和 `link7/*` 直挂组件。
  2. 验证脚本必须断言直挂 `link7/ee_aidal` 非激活，并列出 OmniPicker 子树中的 `Camera` Prim。
  3. 用全局渲染确认腕部只有一套相机外观，不能仅统计 `UsdGeom.Camera` 数量。
- 验证：去重后的全局图只保留一套 D405 支架和 OmniPicker；腕部图下方可见圆柱形 OmniPicker。场景验证断言 `link7/ee_aidal` 非激活、OmniPicker 子树内 `Camera` Prim 列表为空。

## ASM-20260807-01 D405 退到关节 6 且 link7 与夹爪中空

- 状态：已修复。
- 影响：D405 虽然在 USD 层级上属于 `link7`，但实体被沿末端方向后移到关节 6 附近；link7 与 OmniPicker 之间缺少可见连接件。
- 根因：为了改善腕部构图，错误地给整个 `ee_fb_405` 作者了 `(0.04322, 0.0005, -0.14465)` 平移；同时把原组件的 `flange_basic` 设为非激活。前者破坏了原生 D405 安装点，后者删除了连接法兰。
- 深层根因：把 `ee_fb_405` 误当成可以拆分后顺序拼接的“相机 + 法兰”。官方资产实际把它建模为完整 link7 末端外观替换件；其中 D405 法兰面为 `69.61–74.61 mm`，与 AIDAL 配置的 `43.11–48.11 mm` 不同，继续使用 AIDAL 的 `47 mm` 夹爪锚点必然造成可见几何错位。
- 最终修复：机器人基础资产改为无 AIDAL 附件的 `Realman_RM75.usd`；隐藏普通 `link7/visuals`，完整启用零平移的 `ee_fb_405`（替换外壳、法兰、支架和 D405）；OmniPicker 保持兄弟实例并通过固定关节直接连接 link7，锚点按 D405 法兰面设为 `73.5 mm`，作者态同步为 `0.895 m`。
- 防复发检查：
  1. 传感器构图只允许调整镜头内参、镜头在真实外壳内的光学坐标或机器人任务姿态，不得随意平移整套原生末端组件。
  2. 停用重复末端前逐项确认法兰、支架和连接件职责，不以“看起来重复”为理由删除。
  3. 同时检查仿真开始前和物理步进后的 link7、替换外壳、法兰、夹爪连续性，并做近距离截图。
  4. 验证脚本断言 D405 父平移为零、完整 `ee_fb_405` 可见、普通 link7 外观隐藏、固定关节直接连接 link7。
- 验证：官方本地固定版本与远端 main 的 RM75/D405/OmniPicker 文件一致，且没有成品三者组合配置。几何换算得到 D405 法兰范围 `69.61–74.61 mm` 和夹爪锚点 `73.5 mm`；近距离全局渲染确认 link7 替换外壳、D405 法兰、OmniPicker 连续接触。固定关节锚点间距在物理启动前为 `3.28e-9 m`，步进后为 `1.43e-7 m`。
