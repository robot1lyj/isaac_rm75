# 文档总目录

测试人员从仓库根 [README](../README.md) 开始；以下顺序用于进一步定位，不需要从头读完
所有冷资料。

## A. 当前主线（必须按顺序）

0. [项目总计划](core/00_project_plan.md)
1. [第一阶段任务](core/01_task_scope.md)
2. [场景与规划模型契约](core/02_scene_contract.md)
3. [本机 VR 实测](core/03_vr_teleop_readiness.md)
4. [采集状态机与数据格式](core/04_collection_state_and_dataset.md)
5. [官方 Mimic 路线](core/05_mimic_official_pipeline.md)
6. [实施与验收顺序](core/06_acceptance_sequence.md)

## B. 运行和操作

- [稳定路径、版本、命令和参数](../PROJECT_SETUP.md)
- [从空 Stage 组装完整机器人](tutorials/rm75_omnipicker_gui_assembly.md)
- [本机派生镜像](../docker/README.md)
- [ROS 2 workspace](../ros2_ws/README.md)
- [Mimic 环境包](../source/rm75_curling_mimic/README.md)

## C. 架构理由

- [ROS 2 遥操作到 Isaac Lab Mimic](architecture/ros2_mimicgen.md)
- [VR 包、IK 和控制节点边界](architecture/vr_teleop.md)
- [长期设计决策](decisions/README.md)

## D. 稳定参考

- [参考资料索引](reference/00_reference_index.md)
- [Isaac Sim 5.1 官方资料路由](reference/isaac_sim_5_1_ros2_first.md)
- [物理与 ROS 2 契约](reference/rm75_scout_curling_v002_ros2.md)
- [v003 相机契约](reference/rm75_scout_curling_v003_cameras.md)

## E. 维护记录

- [当前问题和防复发](problem_log.md)
- [当前有效运行验证](run_log.md)
- [旧实现隔离说明](legacy/README.md)

维护者热上下文位于 `cache/`。历史精确事实和已删除旧记录使用 Git 历史追溯，不重新放回
当前测试入口。
