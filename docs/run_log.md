# 验证与功能记录

本文件只记录有意义的完成结果。精确提交历史、作者和时间以 Git 为准。

## 2026-08-26（RTX 4060 Ti 本地交付基准）

- 最新派生镜像 `fasim-isaac:5.1.0-rm75-lab232` 为
  `sha256:f5de919c6ef72776c22559bf5efbaa18ebc15d959e5dc5d973e3e7494df383b6`，
  大小 17,944,411,365 bytes；任务包和 manager gate 已安装在 `/opt/rm75`。
- 镜像内安装版本加载 v003，完成 100 次同 seed reset 和 2 次 step；EEF/把手/关节最大
  reset 回差均为 0，双指过滤接触张量 shape 均为 `(1, 1, 1, 3)`，业务标记
  `RM75_MANAGER_MIMIC_ENV_OK`。
- RTX 4060 Ti 8,188 MiB 上，单环境 state-only headless 采样峰值约 4,617 MiB，峰值
  剩余约 3,178 MiB。该结果不包含 GUI/WebRTC 或两路相机同步写盘，视觉采集显存仍需
  单独测量。
- 4090 仓库已通过 Git 快进到 `4c0c0b2`，远端 v003 已从同哈希输入重新生成并通过静态
  validator；按用户决定停止派生镜像传输，远端目标 tag 不存在，当前交付转回本机。

## 2026-08-26（v003 Mimic manager bootstrap）

- 注册 `Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0`，以 Isaac Lab 2.3.2
  `ManagerBasedRLMimicEnv` 加载单份 v003；接通 6D relative D-IK + binary gripper、
  reset、timeout、EEF/把手观测、冰壶掉落 termination 和连续 10 步质量项。
- 双指 ContactSensor 绑定 `narrow3_Link`/`wide3_Link` 并只过滤 Stone。RTX 4060 Ti
  容器实测 Gym 实例化、100 次同 seed reset 和 2 次 step 均成功；15 个 articulation joints、7D action、
  observation shape 均通过，左右 `force_matrix_w` 均可读且 shape 为 `(1, 1, 1, 3)`，
  EEF/把手/关节的 100-reset 最大回差均为 0，非接触初态 success 为 false，业务标记
  `RM75_MANAGER_MIMIC_ENV_OK`。
- 当前仍是 manager bootstrap：底盘/地面禁止碰撞条件暂未接传感器，双指 0.5 N 阈值和
  连续 10 步需 live 抓持校准；RecorderManager adapter、真实 HDF5 回放和 4090 部署待做。

## 2026-08-26（本机 Isaac Lab 2.3.2 + Mimic/Robomimic 运行栈）

- 基于 `fasim-isaac:5.1.0` 构建本机备用镜像
  `fasim-isaac:5.1.0-rm75-lab232`，镜像 ID
  `sha256:8e66c09751b5eb8b8bd17365905899de91849ab2e8274fb392fa8d0dd1865d54`，
  大小 17,944,306,036 bytes；4090 尚未部署或切换默认镜像。
- Isaac Lab 固定 tag v2.3.2 对应提交
  `37ddf626871758333d6ed89cf64ad702aef127d0`；实际包版本为 Isaac Lab 0.54.2、
  Isaac Lab Mimic 1.0.16、Robomimic 0.4.0、h5py 3.16.0、Mink 1.1.0、MuJoCo 3.3.6。
- 镜像构建门禁通过 C++ `isaac_vr` overlay、Mimic S3/HDF5 静态契约和 Mink runtime；
  独立运行门禁成功导入 `ManagerBasedRLMimicEnv`、Recorder、Dataset、DataGenerator，
  创建 `SimulationContext`，执行 reset 和一个真实物理步后以 exit 0 正常退出。
- `pip check` 只剩基础 FASIM 已有的 docstring-parser/usd-core/pyjwt 缺 metadata 与
  lxml 版本声明冲突；未安装 pip `usd-core` 覆盖 Isaac Sim 内置 `pxr`。正式 S4
  manager/Gym/RecorderManager 场景任务仍未实现，本轮不宣称 Mimic 环境已经可录制。

## 2026-08-25（Quest A/B 人工 episode 边界与 HDF5 门禁）

- 参考 `/home/lyj/orin_VR` 的按下沿序号，保持 VRP1 总长 84 bytes：Quest 右 A/B
  分别写入右手块 `+33/+34`。WebXR 只接受 Quest Touch `xr-standard`，长按不重复。
- C++ 解码和序号 observer 发布 `/isaac_vr/collection/commit_success` 与
  `/isaac_vr/collection/abort` (`UInt8`)；首帧、`255→0`、中间帧覆盖和浏览器重载回零已有测试。
- 采集状态机改为任务无关的 A=人工成功、B=放弃；A 先进 `FINALIZING`，只有
  `export_complete` 才 reset，写盘失败进 `SAVE_ERROR` 并保留 buffer。连续 10 步抓持检测
  仅作质量/subtask 指标。
- HDF5 门禁新增 `initial_state`、`states`、官方 `num_samples/seed/success` attributes
  和 finite/shape 检查；本机真实创建、flush、重开临时 HDF5 通过。操作原因和 A/B 序号不混入
  官方 demo schema。
- 本机 50 项 Python/Node 测试通过；在已有 FASIM 容器的 GCC 13/C++20 下，VRP1 解码
  3 项和按键 observer 3 项 C++ gtest 通过。本轮未重建镜像，Quest live、ROS subscriber 到
  RecorderManager 以及正式 HDF5 回放仍是后续门禁。

## 2026-08-25（S4 前置门禁、采集状态机与 output 收敛）

- 按 v003 的 USD dependency closure 清理 `outputs/`：约 573 MB 收敛为 17 MB，只保留
  v003、5 个直接/间接 USD 依赖和两张已验收 RGB；其余旧场景、Scout 源仓库、中间
  wrapper、日志、视频和旧数据集均用系统回收站移动，未清空回收站。清理后 v003 完整
  validator 通过。
- 新增框架轻量 `SynchronizedSingleEnvLifecycle`，冻结 fixed-seed reset、7D action shape、
  `20 Hz action / 60 Hz physics / decimation=3` 和 EEF/把手 observation 契约。宿主机新增
  4 项 lifecycle 测试。
- 本机既有 `fasim-isaac:5.1.0` 对 v003 完成 100 次同 seed reset、100 次 action 和
  300 次 physics step：
  EEF/把手最大重复误差为 0，关节最大回差 `0.00099295 rad`，冰壶位置最大回差约
  `3e-8 m`，业务标记为 `RM75_S4_PREFLIGHT_OK`。这只证明 direct-PhysX 前置门禁，
  不代表 Isaac Lab manager/Gym 已完成。
- 新增 `CollectionStateMachine`：start/stop/resume、连续成功先导出后 reset、failure/
  timeout/operator reset 丢弃，并固定 `work_ready` reset 边界；新增官方 HDF5 raw/
  annotated `EpisodeData` 和 `720×640 + 225×225` 成对 RGB shape validator，共 7 项测试。
- 审计确认现有 VRP1 84 字节协议只有 pose/grip/trigger，没有 Quest A 键；状态机 reset
  事件已就绪，但 A 键字段、RecorderManager adapter、真实 HDF5 导出/回放和接触 success
  manager 仍待 4090/Isaac Lab live 实施。

## 2026-08-25（v003 工作准备位与双相机真实像素门禁）

- 新增 v003 非破坏性组合层：继承 v002 物理/ROS 2 契约，七轴 `work_ready` 为
  `[-3,20,10,50,-10,80,0]°`，同时写初始 state 和 drive target。
- 修复 GUI 重挂造成的腕部 Camera 子 Prim 约 `288 m` 异常局部平移：固定外参改写在
  D405 下的 `wrist_cam`，Camera 子 Prim identity-local；新增固定场景相机和两路
  RenderProduct，分辨率分别为 `720×640`、`225×225`。
- 本机 RTX 4060 Ti 使用既有 `fasim-isaac:5.1.0` 单容器 headless 采集成功；实际查看
  两张 RGB：全局图同时可见固定 Scout、RM75、OmniPicker 和冰壶，腕部图可见夹爪及
  位于中央前方的把手，无黑屏、近裁剪和异常滚转。输出位于 `outputs/screenshots/`，
  不进入 Git。

## 2026-08-25（`isaac_vr` C++ 包与单容器部署准备）

- 从 `/home/lyj/openarm_ros2_docker` 提交 `4aca8756` 原样迁入 Web/A-Frame、VRP1、直接
  WebSocket、最新帧处理、增量 mapper 和三组上游 C++ 测试；18 个文件的 SHA-256
  静态门禁通过。旧 Python `rm75_vr_teleop` 包和重复实现已移除。
- 新增 RM75 C++ 薄节点：右手 mapper 发布 `/isaac_vr/right_mapper_pose`，trigger 发布
  `/rm75/gripper_target`，用 `/rm75/ee_pose` 建锚，并在 `/isaac_vr/input_state` 报告帧数、
  输入年龄及 WebSocket 接收到 mapper 发布的局部耗时。IK 继续是独立 Mink 节点。
- 统一 launch 已串接 HTTP `:8080`、直接 WebSocket `:8443`、Mink、mux、target adapter
  和 compatibility trajectory backend；GUI 和 ROS stack 通过固定容器名在同一个容器
  运行，`ROS_LOCALHOST_ONLY=1`，不引入第二个 DDS 容器。
- 基础 FASIM 缺少 rclcpp/ament 开发头，Dockerfile 改为 Jazzy 多阶段编译 overlay，并为
  系统 Python 3.12 和 Isaac Python 3.11 分别安装固定 Mink 依赖。Docker Buildx `--check`
  无警告；`validate_isaac_vr.py`、镜像/Mink 配置门禁、25 项现有 Python 单测、Python/Shell
  语法和 `git diff --check` 通过。
- 宿主机 GCC 9 不支持上游 C++20 `std::span`，因此没有修改上游代码迁就旧编译器；
  C++ 编译、新派生镜像构建、Quest、PhysX 和真实像素门禁明确等待 4090 恢复后执行。

## 2026-08-24（纯仿真冰壶范围与 Mimic 接入讨论稿）

- 项目范围收敛为固定 Scout Mini + RM75 + OmniPicker + D405 冰壶仿真，不再实施真机
  后端；项目级旧水果场景、抓放、HDF5 导出和历史相机脚本已从当前工作树移除，共享
  `robots/`/`environment/fiveages_env/` 子模块未改写。
- 核查当前代码分层，确认 v002 场景、VR、Mink、mux、目标适配器和兼容轨迹后端均有
  分段门禁，但还没有 Isaac Lab Mimic environment、同步 reset/step、任务 success、
  recorder 或 Quest→冰壶完整验收。
- 形成 Mimic 三种接法的讨论稿并建议“双入口、同一动作契约、模式互斥”：VR 继续走
  ROS 2，生成/回放在环境内同步 step，并复用或等价验证同一 Mink/限位核心。
- 本地 30 项控制单测、全部 Python 语法检查和 Markdown diff 检查通过；本轮未安装
  Isaac Lab、未重建镜像、未运行远程 Isaac Sim。

## 2026-08-21

- 阶段 E 的兼容轨迹后端已完成真实 v002 联调：`control/rm75_trajectory_backend_core.py`
  接收标准 `/rm75_joint_trajectory_controller/joint_trajectory`，以短时插值/超时保持
  唯一发布 `/joint_command`；这只是 FASIM 缺少 `controller_manager` 时的过渡后端，
  不宣称已经完成正式 `joint_trajectory_controller`。宿主机 30 项测试、镜像门禁和
  ROS 2 包静态门禁均通过。
- 4090 独占 Isaac Sim 容器使用内部 Jazzy Bridge（`ROS_DISTRO=jazzy`、
  `rmw_fastrtps_cpp`、Jazzy `PYTHONPATH/LD_LIBRARY_PATH`），`scripts/test_rm75_target_pipeline_v002.py`
  输出 `RM75_TARGET_PIPELINE_V002_SMOKE_OK`；15-DOF articulation 的
  `joint1_delta=0.079996 rad`、`gripper_delta=0.299790 rad`，后端实际收到轨迹并发布
  `/joint_command`。最终使用的派生镜像为
  `sha256:7906d0ddbc4ff95299ed333e7dcb38acb1945c982d8545c8543c4154b2ee9c4b`，离线
  wheelhouse 构建后已清理，远端 Git 工作树干净。
- 联调后恢复 4090 WebRTC GUI：容器 `reverent_chaum` 使用
  `fasim-isaac:5.1.0-rm75`，日志到 `Isaac Sim Full Streaming Version: 5.1.0-rc.19`、
  `rclpy loaded`、`app ready`，49100/TCP 已监听。正式 `controller_manager`/fake
  hardware、VR→Mink→Isaac 全链路和 MimicGen recorder 仍是后续门禁。
- 4090 重启后恢复审计通过：`fasim-isaac:5.1.0` 与 `fasim-isaac:5.1.0-rm75` 均在，GPU
  为 RTX 4090 D（49,140 MiB），旧 GUI 容器已退出；用派生镜像重新启动空白 WebRTC
  GUI，容器到 `app ready`，49100/TCP 监听正常，ROS 2 Bridge 内部 Jazzy `rclpy`
  加载正常。
- 阶段 D 首版落地：新增 `rm75_vr_teleop` ROS 2 源包、VRP1/WebSocket 无依赖传输、
  最新帧过滤、握把锚定、平滑/异常帧限步、断流/松手复位、trigger 夹爪映射和最小
  WebXR 页面；VR 只发布 `/rm75/ee_target` 与 `/rm75/gripper_target`，不写
  `/joint_command`。
- 宿主机验证：`python3 -m unittest discover -s tests -v` 共 21 项通过；
  `python3 scripts/validate_rm75_image.py` 通过并确认 `rm75_vr_teleop` 已纳入派生
  镜像构建门禁；`git diff --check` 通过。完整 ROS 2 workspace/Isaac/Mink 端到端
  VR 闭环仍待后续部署门禁。
- 新增 `control/rm75_target_mux_core.py`/`rm75_target_mux_node.py`：VR 夹爪目标只缓存，
  只有新鲜 Mink 七轴目标到达时才发布 `/rm75/joint_target_merged`，避免夹爪消息续命
  过期臂部目标；目标适配器默认改订阅合并话题。全套宿主机测试增至 25 项并通过。
- 4090 已按 `5e42a94` 快进同步并离线重建派生镜像，镜像为
  `sha256:686fb52283afa4219b945f6808995b6597a961e5faf5d5b9416d14814ec6a495`；容器内
  `RM75_VR_IMAGE_OK`、VR WebSocket 握手/84 字节帧回调和 `RM75_MINK_RUNTIME_OK`
  均通过。随后停止旧 GUI 并以新镜像重启，容器 `goofy_benz` 到 `app ready`，49100/TCP
  正常监听；ROS 2 Bridge 日志显示内部 Jazzy `rclpy` 已加载。
- 目标合并层提交 `42ddcae` 已推送 `origin/main`，4090 以 `git pull --ff-only` 快进到同一
  提交；离线重建派生镜像为
  `sha256:4b55b87ea131304747e795b0d1dba87d08ae9516f2925aa67e1d9459240ab805`。容器内
  `RM75_MUX_IMAGE_OK`、`RM75_MINK_RUNTIME_OK` 和 wheelhouse 清理检查通过；新 GUI 容器
  `bold_chaplygin` 已到 `app ready`，49100/TCP 监听，RTX 4090 D 显存约 501 MiB。

## 2026-08-20（RM75 Mink 独立 IK 契约）

- 新增 `control/rm75_mink_ik.py`：MuJoCo/Mink 独立单臂 differential-IK 核心；规划
  URDF 加载后为 `nq=8/nv=8`，七轴顺序为 `joint1..joint7`，夹爪为独立
  `gripper_joint`，末端任务 frame 固定为 MuJoCo 的 `link7` body。
- 新增 `control/rm75_mink_ik_node.py` 与 `ros2_ws/src/rm75_mink_ik/`：固定
  `/rm75/ee_target` → `/rm75/joint_target` 的 ROS 2 契约，工具偏移为
  `[0, 0, 0.0735] m`，默认 90 Hz；Mink 只输出目标，不直接写 Isaac `/joint_command`。
- `scripts/validate_rm75_mink_model.py`、`scripts/validate_rm75_mink_config.py` 和
  `tests/test_rm75_mink_ik.py` 通过；全套 RM75 测试共 15 项通过，`git diff --check`
  通过。
- 固定基础 FASIM 镜像缺少 `mink`（本机探测为 `mujoco=True, mink=False`），因此这一
  项先只证明模型/坐标/配置契约；随后由派生镜像门禁补上一次实际 QP smoke。正式
  运行前仍要在完整 ROS 2 工作区增加 FK 误差、碰撞和连续性门禁。
- 官方依据：[Mink quickstart](https://kevinzakka.github.io/mink/tutorial/quickstart.html)、
  [Mink solve_ik API](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)、
  [Mink tasks/limits example](https://github.com/kevinzakka/mink/blob/main/examples/docs/tasks_and_limits.py)。

## 2026-08-20（RM75 FASIM 派生镜像门禁）

- 新增 `docker/Dockerfile.fasim-isaac-rm75`、`docker/requirements.rm75-mink.txt` 和
  `.dockerignore`；基础 `fasim-isaac:5.1.0` 保持不变，派生标签为
  `fasim-isaac:5.1.0-rm75`。镜像复制 RM75 控制核心、规划 URDF、三个 ROS 2 源包和
  静态验证脚本，使用 `--chown=ubuntu:ubuntu` 确保默认运行用户可读。
- 本机构建成功，安装 `mujoco==3.3.6`、`mink==1.1.0`、`qpsolvers[daqp]==4.8.2`、
  `daqp==0.7.2`；Dockerfile 内置 `RM75_MINK_IMAGE_OK` 和一次零误差
  `RM75_MINK_RUNTIME_OK` 门禁，运行用户为 `ubuntu`。
- 额外的容器运行检查通过：派生镜像内模型 `nq=8/nv=8`、`link7` body、
  `base_footprint`→MuJoCo `world` 折叠语义和 `0.0735 m` 工具偏移均通过；未把
  `ros2_control/controller_manager` 写成已安装，完整 Jazzy workspace 仍是后续门禁。
- 4090 首次在线构建受 DNS 限制，改用临时 13-wheel 离线 wheelhouse；在远端以
  `DOCKER_BUILDKIT=0 RM75_OFFLINE=1` 构建成功。远端容器实际运行
  `RM75_MINK_RUNTIME_OK`，wheel 已移出工作树，`git status --short` 干净，基础镜像
  `fasim-isaac:5.1.0` 仍保留未覆盖。

## 2026-08-20（正式 ros2_control bringup 契约）

- 新增 `ros2_ws/src/rm75_ros2_control/`：固定 RM75 七轴加 `gripper_joint` 的 200 Hz
  `joint_trajectory_controller` 配置，position command、position/velocity state、
  超时和启动状态策略；Scout 轮子明确不进入控制链。
- 新增 `description/rm75_ros2_control.xacro`，使用官方 Jazzy
  `joint_state_topic_hardware_interface/JointStateTopicSystem`，把标准接口映射到
  Isaac 的 `/joint_command` 与 `/joint_states`；不把 ROS 2 control 标签写进 USD。
- 新增 `scripts/validate_rm75_ros2_control.py`，宿主机静态门禁通过：YAML、Xacro XML、
  package 依赖、关节顺序、插件名、话题和接口组合均符合契约。
- 当前 FASIM 镜像仍无 `colcon`、`controller_manager`、`ros2_control_node` 和 `xacro`，
  所以本次没有伪造构建成功；正式运行门禁留到完整 ROS 2 Jazzy workspace。
- 官方依据：[ROS 2 control Jazzy ControllerInterfaceBase](https://control.ros.org/jazzy/doc/api/classcontroller__interface_1_1ControllerInterfaceBase.html)、
  [Jazzy JointTrajectoryController](https://control.ros.org/jazzy/doc/ros2_controllers/joint_trajectory_controller/doc/userdoc.html)、
  [Jazzy topic-based hardware](https://control.ros.org/jazzy/doc/topic_based_hardware_interfaces/doc/index.html)。

## 2026-08-20（RM75 JTC 目标适配器核心）

- 新增 `control/rm75_control_defaults.py`，统一仿真兼容桥和正式目标适配器的八关节
  顺序、限位、速度和加速度安全默认值，避免两套配置漂移。
- 新增 `control/rm75_target_adapter_core.py`：把 `JointTarget` 的安全整形结果变成
  JTC 所需的完整 `JointTrajectory` 单点；即使上层目标是部分关节，也会每周期发出
  完整八关节点，避免未指定关节失去控制。
- 新增 `control/rm75_target_adapter_node.py`：ROS 2 壳订阅中性 `JointTarget`，发布
  `/rm75_joint_trajectory_controller/joint_trajectory`，并复用同一 soft-estop 服务。
  当前节点依赖尚未在 FASIM 构建的 `rm75_control_msgs`，只完成源码/语法门禁。
- 新增 `tests/test_rm75_target_adapter_core.py`；目标平滑、完整 JTC 点、最短持续时间
  和急停保持测试通过，连同控制核心共 10 项单元测试通过。

## 2026-08-20（4090 主机 ROS 2 源包构建门禁）

- 复用 4090 主机已有的 `/opt/ros/humble` 与 `colcon`，将构建输出放在临时目录，未改动
  FASIM 镜像，也未把主机 Humble 结果冒充 FASIM/Jazzy 运行结果。
- `colcon build` 成功构建 `rm75_control_msgs` 和 `rm75_ros2_control` 两个源包；生成的
  `rm75_control_msgs/msg/JointTarget` Python 消息可导入并写入 `minimum_duration`。
- 主机 Humble 当前没有 `joint_state_topic_hardware_interface`，因此这次只证明消息包、
  CMake 安装和配置资源可构建；Controller Manager + topic hardware + Isaac v002 的
  运行门禁仍需完整 Jazzy workspace/依赖后执行。

## 2026-08-20（总体规划模型阶段 A）

- 用户确认采用 ROS 2 control 长期路线，并批准“规划 URDF/碰撞场景”和 Isaac USD 分层；
  本阶段不改现有 v002 USD。
- 从当前 Scout/RM75 USD 计算并固化固定底座事实：Scout base frame 高度
  `0.181030472 m`、RM75 安装面 `0.250238710 m`、Scout→RM75 相对偏移
  `0.069208238 m`、link7→OmniPicker 固定偏移 `0.0735 m`。
- 新增 `models/rm75_scout_planning/rm75_scout_planning.urdf` 和
  `planning_scene.json`：包含七轴关节链、夹爪主关节、D405 支架和底盘/支架/手柄
  primitive 碰撞体；Scout 第一阶段没有轮子自由度，冰壶手柄的预期接触对显式保留。
- 新增 `scripts/validate_rm75_scout_planning.py`，使用 Python 标准库检查 XML 连接图、
  关节轴/原点/限位、primitive 碰撞和场景标定字段。当前模型状态为
  `usd_derived_pending_physical_calibration`，因为 USD joint7=`0.115 m` 与官方 Xacro
  默认 Link7=`0.144 m` 尚未完成实体/资产标定。
- 官方参考：[Isaac Sim URDF importer 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/importer_exporter/import_urdf.html)、
  [RealMan RM75 Xacro](https://raw.githubusercontent.com/RealManRobot/ros2_rm_robot/humble/rm_description/urdf/rm_75.urdf.xacro)、
  [Mink collision limits](https://kevinzakka.github.io/mink/api/limits.html)。

## 2026-08-20（ROS 2 control 阶段 B：纯 Python 控制核心）

- 新增 `control/rm75_controller_core.py`，先把正式 ROS 2 controller 必须具备的语义
  从 middleware 中解耦出来：命名关节目标、限位钳制、首次实测状态初始化、速度/加速度
  斜率、watchdog、soft-estop、部分关节目标和夹爪主关节。
- 新增 `tests/test_rm75_controller_core.py`，6 项宿主机单元测试通过；核心不依赖
  `rclpy`、Isaac Sim、`controller_manager` 或厂商 SDK，后续 sim/real hardware
  interface 共用同一状态机。
- 明确边界：该核心只生成平滑 position/velocity target，不实现 PID/力矩环；PhysX
  Drive 或 RealMan 伺服器仍是执行端内环。
- 新增 `control/rm75_controller_node.py` 作为第一阶段 FASIM 兼容桥：临时用
  `sensor_msgs/msg/JointState` 接收 `/rm75/joint_target`、输出 `/joint_command`，并提供
  `/rm75/controller/estop`；宿主机完成语法检查，FASIM 内的 Jazzy import/live smoke
  需在下一步和运行中的 v002 Isaac 进程一起验证。
- 新增 `scripts/test_rm75_controller_v002.py`，单进程启动 Isaac v002、ROS 2 Bridge 和
  控制桥，检查 `joint1`/`gripper_joint` 的 `/joint_states` 回读；脚本已完成宿主机
  语法检查，待同步到 4090 后进行实际仿真闭环。
- 新增 `ros2_ws/src/rm75_control_msgs/` 源包和 `JointTarget.msg`，字段与既有 OpenArm
  目标语义一致但包名中立；XML、消息字段和 Git diff 门禁通过。当前 FASIM 没有完整
  `colcon`/`ros2_control` workspace，尚未宣称已构建安装。

## 2026-08-20（RM75 解耦控制方案与参考仓库审计）

- 完整下载 `fiveages-sim/arms_ros2_control` 主分支工作树到隔离目录
  `/home/lyj/reference/arms_ros2_control_full`，对应远端提交
  `fe44c9daccbb64370abb599e1b539b6c266f0e94`；未把可选硬件子模块混入当前项目，
  也未创建当前仓库的嵌套 Git。
- 读取并审计 `topic_based_ros2_control::TopicBasedSystem`、测试 URDF、
  `JointTrajectoryController` 配置和 OCS2/Basic controller。确认该仓库的正确复用点
  是“标准 ros2_control 控制器 + topic hardware backend”，不是直接复制某个厂商驱动。
- 对照 `/home/lyj/openarm_ros2_docker` 的 `MitModeController`，确定 RM75 的连续
  控制器必须在 ROS 2 侧实现目标保持、轨迹平滑、限位、watchdog 和急停；Isaac v002
  的 PhysX drive 只作为执行器内环。
- 当前 FASIM 容器实测无 `ros2` CLI、`ros2_control_node` 和 Mink，未重建镜像；解耦
  设计、接口提案和分阶段验收写入
  `docs/decisions/2026-08-20-rm75-decoupled-control.md`。
- 官方依据：[Isaac Sim ROS 2 joint control 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)、
  [ROS 2 reference architecture 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)、
  [arms_ros2_control topic hardware](https://github.com/fiveages-sim/arms_ros2_control/tree/main/hardwares/topic_based_ros2_control)。

## 2026-08-20（v002 手柄碰撞、夹爪材料与 ROS 2 live 闭环）

- 在 `fasim-isaac:5.1.0` 内生成
  `outputs/gui_assembly/RM75_scout_curling_scene_v002.usd`，冰壶保持原尺寸
  `scale=1.0`。静态校验入口为 `scripts/validate_rm75_scout_curling_scene_v002.py`。
- 校验通过：手柄 `HandleBar` Capsule、`HandleHub` Cylinder 均有
  `PhysicsCollisionAPI`；`HandleContact` 为静/动摩擦 `0.60/0.45`；四个运动指 link
  的 `FingerContact` 为 `0.80/0.60`；最终只有
  `/World/RM75Mount/RM75/root_joint` 一个 15-DOF articulation，夹爪源 root 已停用。
- ROS 2 图通过静态检查：`/Graph` 发布/订阅 `/joint_states`、`/joint_command`；
  `/GraphGripper` 发布/订阅 `/gripper/joint_states`、`/gripper/joint_command`；两者
  targetPrim 都是同一 RM75 root，夹爪图不重复发布 `/clock`。
- 以唯一 Isaac Sim 进程运行 `scripts/test_rm75_curling_ros2.py`，容器环境为
  `ROS_DISTRO=jazzy`、`RMW_IMPLEMENTATION=rmw_fastrtps_cpp`。收到两个状态话题，
  `joint1` 从约 `0.023463` 移到 `0.103432 rad`（delta `0.079968`），
  `gripper_joint` delta `0.095816 rad`，输出 `ROS2_LIVE_TEST_OK`，Docker 退出码 `0`。
- 这次只证明 ROS 2 能读状态并驱动机械臂/夹爪；手柄低速推动时的接触力、静摩擦和视觉
  穿模仍需在 WebRTC GUI 的 Play 状态单独验收，不能由 live 关节测试替代。
- 官方依据：[ROS 2 Joint Control 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_manipulation.html)、
  [ROS 2 Reference Architecture 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)、
  [Physics Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)。

## 2026-08-20（固定底盘 RM75 + 原尺寸冰壶组合 v001）

- 将 `curling_stone.usd`（SHA-256
  `b73a507b83cb646cca770d9798176327a14c6b78717e0c7a6af1e22d24305b14`）作为 output-only
  资产放入 4090 的 `outputs/gui_assembly/`，保持原始 `scale=1.0`、质量 `19 kg` 和
  冰面摩擦参数；未修改源文件。
- 用 `scripts/build_rm75_scout_curling_scene.py` 在 `fasim-isaac:5.1.0` 的 USD 0.24.5
  环境内生成 `RM75_scout_curling_scene_v001.usd`。自动计算 Scout 地面偏移
  `-0.410781698 m`、RM75 安装高度 `0.250238714 m` 和冰壶局部落地偏移
  `0.057500001 m`，而不是覆盖供应商根节点变换。
- 容器静态验证通过：唯一有效 `/World/physicsScene`、底盘 8 个刚体均为 kinematic、
  `RM75ScoutFixedJoint` 连接两个 `base_link`、Scout 与冰壶最低点均为 `Z=0`，RM75
  基座底面与 Scout 主体顶面重合。验证入口为
  `scripts/validate_rm75_scout_curling_scene.py`。
- 组合文件 SHA-256 为
  `3d6c761f088e498507726a008433bbdc000cbdae0502f071065f7aef76551dbf`；真实 GUI 像素、
  播放和冰壶抓取物理仍待用户在 WebRTC 中检查，未提前标记为通过。

## 2026-08-20（固定底盘基线与 WebRTC 崩溃修复）

- 将第一阶段目标固定为“Scout Mini 静态底座”：不启用轮驱动、`cmd_vel`、底盘
  articulation 或 ROS 2 底盘运动；底盘只负责承载 RM75，并参与接地/碰撞。
- 上一会话崩溃日志位于 4090 的 `.cache/isaac-sim/webrtc-launch.log`，栈落在
  `libusd_usdGeom.so` 的 `UsdGeomXformCache::GetOrderedXformOps`，且主机仍有约
  87 GB 可用内存、GPU 只占 16 MiB，排除显存 OOM。
- 原纯底盘文件曾由本机 USD 0.26 生成，而 Isaac Sim 5.1 容器的 USD 为 0.24.5；已在
  `fasim-isaac:5.1.0` 容器内重生成自包含文件，新的 canonical SHA-256 为
  `654d632157455f6217fe7e23172f83df914a684bb4f2b75faba255e8c2fdc938`，大小
  `16,830,289` 字节。容器内 headless Isaac Sim 5.1 加载、必需 Prim 检查和短步进通过。
- 旧文件保留为 `scout_mini_chassis_only_host_usd026.usd` 仅作回溯；GUI 重启时保持空
  Stage，不自动加载任何 USD，避免再次触发坏文件或过重的完整 Scout 场景。
- 已重新启动 4090 空 Stage WebRTC GUI（当前容器由 Docker 分配名称），运行约一分钟后
  仍存活；本机 TCP `172.31.7.235:49100` 连通，显存约 `823 MiB`，日志无新的
  `Fatal`/`Aborted`。Mac 客户端现在可以重新 Connect。

## 2026-08-20（Scout Mini 纯底盘提取与 WebRTC 恢复）

- 完整 `scout_mini.usd` 加载到 GUI 后，Kit 进程约占用 11.8 GB 主机内存、CPU 约
  138%；日志正在解析 Isaac Sim 4.5 的 Warehouse、RealSense、Ouster 外部引用，GPU
  仅约 2.1 GB，并非显存 OOM。WebRTC 端口仍监听但画面无响应，确认是资产组合过重。
- 已停止失去响应的 GUI 容器，使用 `scripts/extract_scout_chassis.py` 生成自包含
  `outputs/gui_assembly/scout_mini_chassis_only.usd`。静态验证：Default Prim
  `/ScoutMiniChassis`、1 个 Physics Scene、8 个刚体、7 个碰撞体、0 个 Camera、0 个
  Action Graph、0 个外部资产依赖。
- 纯底盘文件已通过 SHA-256
  `654d632157455f6217fe7e23172f83df914a684bb4f2b75faba255e8c2fdc938` 同步到 4090；
  新 WebRTC GUI 容器启动完成，`49100/TCP` 可连通，日志出现
  `Isaac Sim Full Streaming App is loaded.`。下一次只加载纯底盘文件。

## 2026-08-20（最新 USD、Scout Mini 与 WebRTC 复核）

- 4090 上 `fasim-isaac:5.1.0` GUI 容器保持运行，日志出现 `Streaming server started`、
  `rclpy loaded`、`app ready` 和 `Isaac Sim Full Streaming App is loaded.`；TCP `49100`
  正在监听，Mac WebRTC 客户端填写 `172.31.7.235`。
- 当前最新 RM75 输入为
  `outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd`；根层选择
  `EE=OmniPicker_physics_ready`，所以已包含 OmniPicker，不能再次叠加一份夹爪。
  最新相机路径为 `.../d405/wrist_cam/wrist_camera`；静态检查未代替真实像素验收。
- Scout Mini `scout_mini.usd` 已存在于 `outputs/scout-mini/isaac-sim_scout-mini/`，
  SHA-256 为 `3bb4d2c7fccd20696daba8337f3f3d40ab3c0e247fec1fedac45738929f34dcc`。
  它有 1 个 Physics Scene、1 个 articulation root、8 个刚体和 7 个碰撞体；当前只
  作为底盘物理起点，不能把其 `ouster/points` 激光图当作 `cmd_vel` 控制器。
- ROS 2 目前只完成 bridge 启动日志和 USD Action Graph 静态审计：RM75 authored
  `/joint_states`、`/joint_command` 和 Clock 节点，Scout 没有底盘驱动图；尚未完成
  Play 状态下外部 ROS 2 节点的 live topic/运动回读，故不标记为链路通过。

## 2026-08-14（腕部相机与 Physics Scene 基线）

- 新增 `scripts/prepare_rm75_camera_physics.py`，从
  `outputs/gui_assembly/Realman_RM75.usd` 生成不覆盖源文件的
  `Realman_RM75_camera_physics_ready.usd`。
- 静态 USD/PhysX 检查通过：Default Prim `/Realman_RM75`、唯一
  `/physicsScene`，重力 `(0,0,-1)`、`9.81 m/s²`、60 steps/s、场景 CCD 开启；
  腕部 `Camera` 位于 D405 外壳下，内参/裁剪范围/局部外参均 authored。
- 试启动独立 headless 渲染容器时，整套组合资产加载超过预期且未及时产出像素；
  临时容器已停止，未影响 WebRTC GUI，也没有把未查看的构图标记为通过。下一步在
  当前 GUI 打开输出文件，按教程完成腕部视口和全局视角真实像素交叉验收。
- 官方依据：[Add Camera and Sensors to a Robot 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup_tutorials/tutorial_gui_camera_sensors.html)、
  [Physics Simulation Fundamentals 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)、
  [ROS 2 Cameras 5.1.0](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/tutorial_ros2_camera.html)。

## 2026-08-14（Scout Mini 外部底盘下载）

- 外部仓库 `Donok53/isaac-sim_scout-mini` 的 `master` 提交
  `89da5fdec8b871a21038b3ac37be1260548ae3ff` 已通过 Git over SSH 放入
  4090 的 `outputs/scout-mini/isaac-sim_scout-mini/`；主仓库 `git status` 保持干净。
- `scout_mini.usd` 静态加载通过：Default Prim `/scout_mini`、Z-up、米制、1 个
  Physics Scene、1 个 articulation root、8 个刚体、7 个碰撞体。
- `new.usd` 没有 Physics Scene，并含作者机器绝对路径；两个 USD 的 RealSense/Ouster/
  Warehouse/Office 依赖指向 Isaac Sim 4.5 远程资产，当前网络不可解析，不能直接宣称
  相机/激光雷达完整可用。后续先做资产路径迁移和 5.1.0 传感器验收。

## 2026-08-12（OmniPicker 物理审计与两阶段装配流程）

- 读取 `robots/grippers/OmniPicker/OmniPicker.usd` 的默认 PhysX 变体：9 个刚体均有
  质量/惯量/质心，8 个指关节碰撞网格启用 `convexHull`；`gripper_joint` 的 drive
  为 stiffness `10`、damping `1`、maxForce `50`、max velocity `180 deg/s`。
- 确认当前资产没有显式 Physics Material 或摩擦/恢复参数，`gripper_base/collisions`
  为空；articulation 自碰撞关闭，独立 Physics Scene 的 CCD 不能替代每个动态刚体的
  CCD 验收。因此当前不能把夹爪声明为抓取物理已完成。
- 将 GUI 教程改为“先独立配置并测试 OmniPicker，再加载 RM75、启用内置
  `ee_fb_405` D405 支架外观、最后 Robot Assembler 总装”的两阶段流程；没有修改
  两个供应商源 USD。

## 2026-08-12（双端 Git 同步基线）

- 将本机 `/storage1t/isaac_sim` 与核心 4090 `/home/manba/lyj/isaac_sim` 的代码远程统一为
  `ssh://git@172.31.10.10:2222/lyj/isaac-sim-rm75.git`，两端 `main` 快进到同一提交。
- 使用 4090 更新后的 `/home/manba/.ssh/id_ed25519` 通过 SSH 2222 成功读取
  `refs/heads/main`；本次同步只执行 Git 的 push、fetch、pull 和分支跟踪配置，没有
  使用 SCP、rsync 或手工复制覆盖仓库代码。

## 2026-08-12（4090 远端部署）

- 只读盘点确认 `manba@172.31.7.235` 为 Ubuntu 22.04.5，RTX 4090 D（49,140 MiB）
  和 91 GiB 内存；Docker 29.5.2、NVIDIA Container Toolkit 1.19.1 已存在，无需重装
  容器运行时。`docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04
  nvidia-smi` 通过。
- 本机 `fasim-isaac:5.1.0` 导出为 15,652,602,880 字节归档，经 SSH 传输后 SHA-256
  `df88e6c1388beda680fc5a1820bd7ab5279ccc8405c972b4062bec6539ecc27e` 匹配，并在远端
  `docker load` 成功；容器版本为 `5.1.0-rc.19+release.26219.9c81211b.gl`。
- NoMachine 9.8.2 使用官方 DEB 安装并启用，服务监听 TCP 4000；SSH TCP 22 和
  NoMachine TCP 4000 均从本机连通。服务器图形 target/display manager active。
- 生成本机 Ed25519 密钥并将公钥安装到远端 `manba`；本机 `isaac4090-manba` 别名
  无密码登录通过。项目同步到唯一代码根 `/home/manba/lyj/isaac_sim`，排除
  `outputs/` 与 `.cache/`。
- 网络结论：NVIDIA 官方文档可访问，Docker Registry 请求超时；后续大型镜像/依赖
  走本机下载、SHA-256 校验、SSH/SCP 传输路线。官方 Isaac Sim 文档仍按固定 5.1.0
  页面核验：[系统要求](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)、
  [容器部署](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)。

## 2026-08-12（指导文档迁移到核心服务器）

- README、PROJECT_SETUP、ROS 2-first 架构/参考、GUI 装配教程和任务 mode 已统一为
  `isaac4090-manba` 默认运行位置；GUI 的 USD Reference 改用容器路径
  `/workspace/FaSim-Isaac/...`，服务器宿主机路径仅用于同步和取回输出。
- 明确当前 GUI 入口为 `scripts/run_isaac_gui.sh`，旧 `run.sh` 仅作历史参考；ROS 2
  description、Isaac Sim 和控制节点默认先在同一个 FASIM 容器内运行，避免无必要的
  跨容器 DDS 链路。
- 按固定版本官方页面复核容器部署与系统要求后完成 Markdown 语法/路径审计；未改变
  原始 USD、资产或运行产物。

## 2026-08-12（4090 WebRTC 无头服务实测）

- 在核心服务器启动后台容器 `fasim-isaac-webrtc`，使用 `--gpus all`、`--network host`、
  `fasim-isaac:5.1.0` 和项目只读挂载；传入 `publicEndpointAddress=172.31.7.235`
  与信令端口 `49100`。
- 容器保持 running，日志出现 `Streaming server started`、`app ready` 和
  `Isaac Sim Full Streaming App is loaded.`；GPU 为 RTX 4090 D，启动后显存约 731 MiB。
- 本机 TCP 49100 连通；客户端媒体按官方要求使用 UDP 47998。Mac WebRTC 客户端填写
  `172.31.7.235` 进行连接测试；NoMachine TCP 4000 仍仅用于维护。
- 启动脚本新增 `ISAACSIM_HOST` 与 `ISAACSIM_LIVESTREAM_PORT` 参数，并默认设置
  `PRIVACY_CONSENT=Y`，避免后续重启依赖手工拼接 Isaac Sim 参数。

## 2026-08-12（GUI 装配教程与资产路径审计）

- 按固定 Isaac Sim 5.1.0 官方页面复核 Stage Setup、Robot Assembler、Asset Validator、
  URDF、Physics、Sensors 和 ROS 2 教程，重写
  `docs/tutorials/rm75_omnipicker_gui_assembly.md`，补齐容器/宿主机/本机三套路径、
  GUI 菜单、Stage 根路径、停止点、回退动作和保存位置。
- 在本地 `fasim-isaac:5.1.0` 的 `SimulationApp(headless=True)` 中打开实际 USD，确认
  `Realman_RM75.usd` 默认 Prim 为 `/Realman_RM75`，包含七个关节、`link7/ee/ee_fb_405`
  和普通 `link7/visuals`；三个末端外观分支默认均为 `invisible`，普通 `link7/visuals`
  默认 `inherited`。教程现明确隐藏普通 link7 外观、只显示完整 `ee_fb_405`，不再错误
  地隐藏 `ee_fb_405/R_Link_7_001`。
- 同一检查确认 `OmniPicker.usd` 默认 Prim 为 `/OmniPicker`，主要安装点为
  `/OmniPicker/gripper_base`，主关节为 `/OmniPicker/joints/gripper_joint`，并存在
  `root_joint`；`robots/sensors/d405.usd` 仅含 `/World/d405` 外观层，没有可直接发布
  图像的 Camera Prim。此次只做结构读取和文档审计，没有写回源 USD 或生成场景产物。

## 2026-08-11（重启基线）

- 固定运行镜像 `fasim-isaac:5.1.0`，容器 `/isaac-sim/VERSION` 为
  `5.1.0-rc.19+release.26219.9c81211b.gl`，Python 3.11.13。
- 实测镜像内嵌 Humble `rclpy`、`sensor_msgs`、`geometry_msgs`、`tf2_ros` 可创建
  节点并发布消息；确认没有 `ros2` CLI、`robot_state_publisher`、`xacro`、RViz2、
  MoveIt 2。第一阶段采用单容器 ROS 2-first 路线。
- 读取并抽帧检查 Bilibili FaSim 导入视频；可复用关节驱动、夹爪碰撞/材质、mesh
  scale、Robot Assembler 和 ROS 2 Graph 的验收经验，但视频导入入口不是 ROS 2
  URDF node。
- 将当前架构和上下文路由切换到 ROS 2-first → MimicGen；旧抓放实现明确标为 legacy。
- 新增 `scripts/run_isaac_gui.sh`，删除旧的 `scripts/run_fruit_scene.sh`；空 Stage GUI
  使用 `fasim-isaac:5.1.0` WebRTC streaming 启动，项目只读挂载，
  `outputs/gui_assembly/` 单独可写。Shell 语法和帮助命令通过。
- 停止旧的 `fasim-rm75-fruit` 场景容器后启动新空 Stage 容器；日志确认
  `Streaming server started`、Isaac Sim `5.1.0-rc.19` 和 `app ready`，未加载任何项目场景。

## 2026-08-07

- `508ddba`：完成 RM75 原 D405 支架与 OmniPicker 的腕部相机校准。
- 验证：`capture_cameras.py` 生成 1280×720 场景/腕部截图；腕部图中夹爪位于下方且香蕉、苹果可见。
- 验证：`validate_scene.py` 确认 RM75、link7、D405 Camera、OmniPicker 固定关节、苹果和香蕉 Prim 有效，并完成物理短步进。
- 建立 Context OS 核心记忆、任务路由、自动提交规则以及问题防复发记录；本条随对应记忆功能提交保存。
- 查明双相机外观均来自 RM75：停用 `RM75_aidal.usd` 直挂的 AIDAL 末端，只保留 D405；全局图和腕部图完成物体身份交叉验证。
- 恢复 RM75 原生 D405/link7 安装点与 `flange_basic`，对齐 OmniPicker 作者态和固定关节；启动前、步进后锚点间距分别为 `3.34e-9 m`、`1.03e-7 m`。
- 按官方资产重新建模末端拓扑：完整 `ee_fb_405` 替换 link7 外观，OmniPicker 作为兄弟实例直接固定到 link7；根据 D405 法兰几何将锚点改为 `73.5 mm`，近距离渲染确认不再悬空。

## 2026-08-08

- 重新渲染 1280×720 全局/腕部图并读取物理步进后的实际关节角；确认 D405 光轴与 OmniPicker 工作轴平行，但夹爪因 `133.22 mm` 侧向偏置仍未进入腕部画面。
- 完成夹爪绕工具轴 `+90°` 的对照渲染；全局图确认夹爪滚转生效，腕部图基本不变，排除“夹爪滚转差 90°”这一原因并恢复原安装角。

## 2026-08-11

- 使用未改动的原版 `grasp_fruits.usd` 跑通 RM75 + Inspire 苹果抓取放置：
  抬升 `0.1706 m`，放置水平误差 `0.00894 m`，结果 `success=true`。
- 查看 1280×720 全局相机真实像素并交叉确认：抬升帧中苹果随夹爪离开原位，
  末帧苹果位于新目标区域、机械臂已撤离；截图属于可再生产物，不进入 Git。
- 确认原版 Inspire 子树缺少 CollisionAPI；本阶段只在 session layer 使用临时固定
  约束完成技能闭环，原始 USD 未写入改动。
- 录制并校验一集面向 MimicGen 的原版场景示教：136 个时间步、7 维动作、
  13 维关节状态、640×360 RGB 和完整 `datagen_info`；HDF5 为 87.82 MiB，
  抓取/放置首次 0→1 跳变分别位于第 61/90 个样本，成功标志为真。
- 数据集元数据将环境标为 `isaac_sim_raw`；当前产物尚未冒充可由官方 MimicGen
  直接回放，下一阶段需补 Isaac Sim 的 robomimic wrapper 与 MimicGen interface。
- 给原版 Inspire 左右 pad 在 session layer 补 convex-hull collision，抓取中心和
  闭合力重新标定；真实像素确认夹指不再穿过苹果，接触闭合时苹果位移为 `0`。
- 修复固定约束释放冲量：抬升 `0.1958 m`，放置前水平误差 `0.00744 m`，自然
  落稳后误差 `0.03341 m`，完整流程 `success=true`。
- 全局相机 roll 数值诊断为 `83.9°`；截图和数据统一逆时针旋转 90°。成功轨迹
  录制 233 个样本，并导出 360×640、10 FPS、23.3 秒的 H.264 MP4；ffprobe 和
  完整解码通过，中间帧真实像素已查看。
- 建立框架无关的 FaSim MimicGen pose/action 适配器并通过独立往返自测；修正
  HDF5 的 `target_pose` 为 action 实际表达的单步目标。最终 233 帧数据逐帧反算
  最大误差为 `1.19e-7`，低于 `1e-5` 验收门限。
- 本地镜像探测确认 `mimicgen`、`robomimic`、`h5py` 均未安装；因此当前完成的是
  可复用接口核心和源数据闭环，官方 MimicGen 在线生成循环仍需依赖部署。
# 2026-08-25（RM75 安装基座前移 5 cm）

- v002 构建器默认把 `/World/RM75Mount` 沿世界 `+X` 放到 `0.05 m`；固定关节显式保存
  body0/body1 local anchor，避免 PhysX Play 时把有偏移的两个刚体原点强制拉到一起。
- 固定 Scout 规划 URDF 的 `scout_to_rm75_mount` 同步改为
  `xyz="0.05 0 0.069208238"`，`planning_scene.json` 同步保存 5 cm 标定字段。
- 本机重新生成 `outputs/gui_assembly/RM75_scout_curling_scene_v002.usd` 并通过 v002
  静态审计：RM75 mount translation=`(0.05, 0, 0.250238714...)`，Scout/冰壶最低点
  均为 Z=0，单 PhysicsScene、固定 joint、手柄/指尖材料、单 articulation 和两组 ROS 2
  graph 均通过。规划、Mink、配置门禁及 30 个宿主机单测通过。
- 本轮未运行 PhysX Play、WebRTC 或真实渲染验收；4090 恢复后仍需确认固定关节稳定、
  机械臂没有回弹/穿底盘，以及腕部/全局真实像素构图。

## 2026-08-25（官方 Mimic S3 环境壳）

- 新建 `source/rm75_curling_mimic/`，冻结单末端、单对象、单段 `grasp_handle` 和
  7 维 IK-relative action；实现 Isaac Lab 2.3.2 `ManagerBasedRLMimicEnv` 六个适配
  方法以及连续 10 个 action step 的抓持成功判定核心。
- 7 项 Mimic 宿主机单测通过：动作 pose 往返、官方 noise/clamp 语义、批次夹爪抽取、
  成功持续时间、双环境独立复位、冰壶位移/倾斜和底盘/地面碰撞失败条件均通过；
  全仓共 32 项 Python 单测通过，Mimic S3 和派生镜像静态门禁通过。
- 当前没有注册 Gym task，也没有运行 Isaac Lab/PhysX/VR。S4 仍需在 4090 上补齐
  manager scene、同步 reset/step、接触 observation，并完成 100 次 reset 门禁。
