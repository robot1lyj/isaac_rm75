# 脚本职责索引

脚本保留在单一目录，避免改变已验证入口和容器挂载路径。文件名前缀用于区分职责；用户应
优先使用下表中的正式入口，不直接组合底层脚本。

## 正式入口

| 脚本 | 职责 |
| --- | --- |
| `run_rm75_vr_collection.sh` | 启动 Quest 遥操作采集运行时与 VR 映射节点 |
| `run_rm75_vr_to_mimic.sh` | 校验 Quest 数据来源并执行完整 Mimic 数据处理 |
| `run_rm75_scripted_to_mimic.sh` | 执行自动轨迹采集及完整 Mimic 工程验证 |
| `run_rm75_mimicgen_pipeline.sh` | 为上述入口提供公共阶段调度，不作为普通用户首选入口 |

## 支撑工具分类

| 前缀 | 职责 | 说明 |
| --- | --- | --- |
| `generate_` | 数据生成 | 自动 source 与官方 Mimic DataGenerator 适配 |
| `annotate_` | 数据标注 | 通过 Isaac Lab 环境生成 `datagen_info`（Mimic 轨迹标注信息） |
| `merge_` | 分片合并 | 只复制已验证 HDF5（分层二进制数据文件）分片，不生成或修改轨迹 |
| `replay_` | 物理回放 | source 严格回放、生成数据物理成功检查和视频采集 |
| `select_` | 样本选择 | 固定抽样和两个不同目标位置的视频样本选择 |
| `validate_` | 静态与运行校验 | 镜像、资产、配置、数据和批量报告验证 |
| `test_` | 集成诊断 | 需要 Isaac 或 ROS 2 运行时的针对性测试 |
| `start_` | ROS 2 支撑栈 | VR 映射和普通控制诊断，不替代正式采集入口 |

`run_isaac_gui.sh` 用于空场景 GUI 诊断，`vr_signal_tool.py` 及其 shell 包装用于记录和分析
Quest 原始输入。reset 区域扫描脚本仅用于重新标定，不属于日常数据采集流程。

reset 区域扫描脚本生成的配置只供主线入口读取，不需要在日常采集时单独执行。

所有脚本应满足以下约束：

- 仓库在容器内只读挂载，生成文件只写入 `outputs/` 或 `.cache/`；
- 同一时刻只有 Isaac Lab 采集环境写入 articulation；
- 已有产物默认拒绝覆盖，恢复操作仅复用完整且验证通过的文件；
- 关键输入、输出和来源字段应在模块说明或接口注释中明确；
- 修改后执行对应 `--help`、语法检查、针对性测试和 `git diff --check`。
