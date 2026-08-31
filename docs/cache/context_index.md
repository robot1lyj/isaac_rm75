# 上下文索引

本文件只负责路由，不保存命令细节、参数历史或问题结论。

## 预算

- 本文件最多 100 行。
- 没有明确归属缺口时不新增 mode；优先压缩或下沉到冷文档。

## 模式路由

- 修改代码、USD、脚本、文档并提交：`docs/cache/modes/code_change.md`。
- ROS 2-first 模型、控制、数据和 MimicGen：`docs/cache/modes/ros2_mimicgen.md`。
- 调整 RM75、OmniPicker、腕部/全局相机或截图：`docs/cache/modes/simulation_camera.md`。
- Docker、镜像、启动、端口、cache 映射：`docs/cache/modes/deployment.md`。
- 排查失败、错误判断、黑屏、遮挡、回归：`docs/cache/modes/incident_review.md`。

## 冷层真相

- 文档总目录与分层：`docs/README.md`。
- 场景资产、相机路径、运行与验证命令：`PROJECT_SETUP.md`。
- v003 继承的 v002 物理/ROS 2 契约与 v003 相机契约：`docs/reference/rm75_scout_curling_v002_ros2.md`、
  `docs/reference/rm75_scout_curling_v003_cameras.md`。
- 问题、根因、修复和防复发：`docs/problem_log.md`。
- 日期化验证和重要功能提交：`docs/run_log.md`。
- 稳定设计决策：`docs/decisions/`。
- RM75 VR/Mink/连续控制器解耦决策：`docs/decisions/2026-08-20-rm75-decoupled-control.md`。
- RM75 + 固定 Scout 总体规划 URDF/碰撞场景：`models/rm75_scout_planning/`。
- RM75 中性 ROS 2 消息源：`ros2_ws/src/rm75_control_msgs/`。
- RM75 ros2_control 标准控制器/话题硬件契约：`ros2_ws/src/rm75_ros2_control/`。
- RM75 Mink 独立 IK 契约、配置和节点 shell：`ros2_ws/src/rm75_mink_ik/`、
  `control/rm75_mink_ik.py`、`control/rm75_mink_ik_node.py`。
- 当前重启架构：`docs/architecture/ros2_mimicgen.md`。
- RM75 冰壶 Mimic 前置门禁与采集契约：`source/rm75_curling_mimic/README.md`、
  `docs/core/02_vr_collection.md`、`docs/core/04_mimic_pipeline.md`。
- 编号核心文档与当前阶段门禁：`docs/core/README.md`。
- RM75 冰壶 VR 链路、`isaac_vr` 包、语义与门禁：`docs/architecture/vr_teleop.md`。
- 速度 IK 改造基线、数学结构和分阶段门禁：
  `docs/plans/2026-08-28-rm75-velocity-ik.md`。
- 随机 reset 下的 VR 采集→官方 Mimic 主线、脚本代理 smoke 与代码/文档收敛活动计划：
  `docs/plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md`。
- 派生镜像打包、新机器 GitHub 安装和非 Git runtime 资产交接：
  `docs/plans/2026-08-31-rm75-new-machine-handoff.md`。
- GUI 从空 Stage 装配 RM75、D405 和 OmniPicker：
  `docs/tutorials/rm75_omnipicker_gui_assembly.md`。
- 历史实现隔离：`docs/legacy/README.md`。
- 长技术资料入口：`docs/reference/00_reference_index.md`。

## 快速路由

- 用户说“改功能/修代码/提交”：读取 `code_change.md`。
- 用户说“重新开始/ROS 2 导入/控制/MimicGen”：读取 `ros2_mimicgen.md`。
- 用户说“腕部相机/夹爪画面/全局相机/VLA 数据”：读取 `simulation_camera.md`。
- 用户说“启动/容器/镜像/端口”：读取 `deployment.md`。
- 用户说“从空 Stage 装配机械臂/夹爪/支架”：读取
  `docs/tutorials/rm75_omnipicker_gui_assembly.md` 和 `deployment.md`。
- 用户指出“又错了/看不到/遮挡/方向不对”：读取 `incident_review.md` 和 `docs/problem_log.md`。
