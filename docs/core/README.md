# 核心文档阅读顺序

以下编号是项目当前唯一主线；核心层只冻结目标、接口和验收，稳定命令由
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md) 维护。

0. [`00_project_plan.md`](00_project_plan.md)：4060 Ti 优先的总计划、架构和阶段状态。
1. [`01_task_scope.md`](01_task_scope.md)：第一阶段任务和明确不做的内容。
2. [`02_scene_contract.md`](02_scene_contract.md)：USD、规划模型、相机和 5 cm 安装偏移。
3. [`03_vr_teleop_readiness.md`](03_vr_teleop_readiness.md)：本机 Quest/ROS/Isaac 实测流程。
4. [`04_collection_state_and_dataset.md`](04_collection_state_and_dataset.md)：episode 状态机、
   reset、保存和 HDF5 数据契约。
5. [`05_mimic_official_pipeline.md`](05_mimic_official_pipeline.md)：官方 Mimic 接入和扩展顺序。
6. [`06_acceptance_sequence.md`](06_acceptance_sequence.md)：不可跳过的阶段验收门禁。
7. [`../plans/2026-08-28-rm75-velocity-ik.md`](../plans/2026-08-28-rm75-velocity-ik.md)：
   `f732842` 基线之后的速度 IK 设计、实施阶段、回退和验收指标。
8. [`../plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md`](../plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md)：
   唯一活动计划：可达区域随机 reset 下的 VR 采集→官方 Mimic 主线；脚本仅作离线代理 smoke。

维护恢复入口是 [`AGENTS.md`](../../AGENTS.md)、[`kernel.md`](../cache/kernel.md) 和
[`context_index.md`](../cache/context_index.md)。历史事实不属于当前入口，以 Git 历史追溯。
