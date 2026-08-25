# 核心文档阅读顺序

以下编号是项目当前唯一的主线阅读顺序。详细实现仍写在各自唯一归属文档中，核心文档
只冻结范围、接口和验收顺序，避免把同一参数复制到多处。

1. [`01_task_scope.md`](01_task_scope.md)：第一阶段任务和明确不做的内容。
2. [`02_scene_contract.md`](02_scene_contract.md)：最终 USD、规划模型和 5 cm 安装偏移。
3. [`03_vr_teleop_readiness.md`](03_vr_teleop_readiness.md)：VR 数据流与明日实测清单。
4. [`04_mimic_official_pipeline.md`](04_mimic_official_pipeline.md)：从 Isaac Lab 官方 Mimic
   接口开始的实现路线。
5. [`05_acceptance_sequence.md`](05_acceptance_sequence.md)：按顺序执行的阶段门禁。
6. [`06_collection_state_and_dataset.md`](06_collection_state_and_dataset.md)：VR 示教的
   episode 状态机、reset/保存/丢弃语义和 Isaac Lab HDF5 数据契约。

维护规则与恢复入口是仓库根目录的 [`AGENTS.md`](../../AGENTS.md)、
[`docs/cache/kernel.md`](../cache/kernel.md) 和
[`docs/cache/context_index.md`](../cache/context_index.md)。稳定场景路径、运行命令和参数只在
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md) 维护。
