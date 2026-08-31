# 核心文档阅读顺序

以下编号是项目当前唯一主线；核心层只冻结目标、接口和验收，稳定参数由
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md) 维护。

0. [`00_project_plan.md`](00_project_plan.md)：目标、边界、阶段状态和停止条件。
1. [`01_environment_setup.md`](01_environment_setup.md)：本机环境、场景、相机和启动前检查。
2. [`02_vr_collection.md`](02_vr_collection.md)：真人 Quest 启动、操作、reset、A/B 和输出。
3. [`03_scripted_collection.md`](03_scripted_collection.md)：自动抓取 source 的辅助路径。
4. [`04_mimic_pipeline.md`](04_mimic_pipeline.md)：两种 source 共用的 annotation/generation/replay。
5. [`05_validation_delivery.md`](05_validation_delivery.md)：L0/L1/L2、视频和交付清单。
6. [`06_troubleshooting.md`](06_troubleshooting.md)：常见故障、恢复和停止条件。
## 维护者入口

- [`新机器交接`](../plans/2026-08-31-rm75-new-machine-handoff.md)：镜像打包、GitHub 安装与验收。

维护恢复入口是 [`AGENTS.md`](../../AGENTS.md)、[`kernel.md`](../cache/kernel.md) 和
[`context_index.md`](../cache/context_index.md)。历史事实不属于当前入口，以 Git 历史追溯。
