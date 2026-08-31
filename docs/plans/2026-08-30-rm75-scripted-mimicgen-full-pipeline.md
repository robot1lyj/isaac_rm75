# RM75 数据采集与 Mimic 一键流程交付计划

状态：**脚本代理已完成多位置 source→annotation→Mimic 1→10，并已生成 D2C 的 100 条成功
数据；P0 已按授权保留 demo_83 诊断证据、改用 demo_69 补齐第二段视频并通过 verify-batch，
P1 已修复 VR Recorder 与 production reset 并通过自动门禁，P2 已完成 provenance 和
VR→Mimic 输入接口，P3 三个一键入口和 P4 编号文档收敛均已完成。当前停在 P5：真人 Quest
采集仍是最终硬边界。**

最后更新：2026-08-31。本文件是唯一活动执行计划；已完成过程只保留摘要，详细证据由
`docs/run_log.md`、`docs/problem_log.md` 和 Git 历史追溯。

## 1. 最终交付

项目必须提供两条清楚、可复现、共享底层实现的路径。

### 路径 A：正式 VR 主线

```text
一键启动 VR 采集
  → production region 内 reset 冰壶
  → 真人 Quest 抓取，A 保存/B 放弃
  → RecorderManager 输出 vr_teleop HDF5 + manifest
  → 一键 annotation + Mimic 1/10/100
  → 抽样物理回放、视频和报告
```

### 路径 B：自动抓取辅助路径

```text
一键运行自动抓取
  → 从同一 production manifest 选择 source reset
  → 读取 reset 后实时把手 pose 并生成 scripted source
  → annotation + Mimic 1/10/100
  → 抽样物理回放、视频和报告
```

路径 B 用于无人测试、回归和演示，必须标记 `source_kind=scripted`；路径 A 才是最终产品，
必须标记 `source_kind=vr_teleop`。两条路径共享环境、reset event、Recorder、annotation、
DataGenerator、replay 和 validator，不复制第二套核心逻辑。

## 2. 当前真实进度

| 工作包 | 状态 | 已有证据 / 缺口 |
| --- | --- | --- |
| D1 共享 reset 机制 | 完成 | VR runtime 与脚本使用同一 Isaac reset event；9 点 reset-only `9/9` |
| D2A production region | 完成 | `[-15,+15]×[-15,0] mm`，区域 `14/15`，source anchors `9/9` |
| D2B 脚本 1→10 | 完成 | source/annotation/Mimic、generated physical replay `10/10` |
| D2C 脚本 100 条 | 完成 | 100 条成功、191 次尝试、100 个不同 XY、抽样回放 `9/10`；`demo_77`/`demo_69` 视频门禁通过，`demo_83` 三次失败证据保留 |
| D3A VR 代码就绪 | 完成 | 5-term Recorder A/B/HDF5 重开和 D2A production 9-anchor reset-only 均通过 |
| D3B 真人 VR source | 等待真人 | 至少 10 条成功、覆盖至少 5 个 reset、抽 3 条回放 |
| D4 VR→Mimic | 等待 D3B | annotation、1→10→100、回放和视频 |
| D5 脚本/文档交付 | 完成 | 三个一键入口、README、`docs/core/00～06` 单一路线已收敛 |

D2C 当前产物真实存在：100 条生成成功，共 `191` 次尝试、`91` 次失败，100 个 target XY
全部不同；固定随机抽样物理回放 `9/10`，达到 `>=8/10`。`demo_77` 和替代的 `demo_69`
已生成 `720×640、10 FPS` global scene 视频，selection provenance 记录了 fallback 原因和
`25.681 mm` target XY 距离；实际像素能同时看到机械臂、夹爪、把手和任务区域。`demo_83`
的 MP4 与三次 formal physical failure 记录均保留为诊断证据，不再继续调查。

## 3. 已确认的接口现状

### 3.1 reset 是否一致

结论：**底层机制和正式 source reset 配置已一致；fixed 仍保留兼容回归。**

- 一致：VR 与 scripted source 都在 `env.reset()` 前安装 `ResetSample`，最终由
  `mdp.reset_curling_stone_pose()` 相对 stone 默认 root 写入 XY/yaw；episode 内不移动冰壶。
- 一致：VR `reachable_xy` 现在要求读取已完成的 D2A production manifest，并从其中的
  `source_anchor_offsets` 建立 3×3、9 点 sampler；scripted source 使用同一组 anchors，Mimic
  target 仍在同一 rectangle 内连续采样。
- reset manifest 记录 production manifest、region、profile source、每次请求/实际 stone pose
  和 handle pose，保留随机顺序但不改变坐标定义、允许区域或 reset event。

### 3.2 VR 自动采集是否已经可交付

结论：**控制与 A/B 状态机、5-term Recorder 自动门禁已通过；真人 Quest 仍未验收。**

- 已有：VR runtime 自动加载场景/Play、单 writer、Grip/Trigger/A/B、持位、B reset、
  RecorderManager、HDF5 flush/reopen 基础实现。
- 回归已修复：VR runtime 检查 5 个 terms，并在每个录制 `env.step` 前写入绝对 EEF target；固定
  reset 的 A/B/HDF5 重开门禁已产生 9 个 action、9 个 `target_eef_pose` samples。
- 仍需：真人 Quest A live、真实 source 回放和后续 `vr_teleop` manifest 交接；自动门禁不能冒充
  真人结果。

### 3.3 VR 数据是否已经接入 Mimic

结论：**代码接口已闭合；真实 VR source 仍等待真人 Quest，不能把自动门禁当作 VR 结果。**

- live VR runtime 在 Recorder 成功 export 后写入 `stage=vr_teleop_source`、
  `source_kind=vr_teleop`、`dataset_file`，并为每个成功 demo 保存 `reset_sample`、reset offset、
  seed、sample 数和 HDF5 demo 名称的一一映射；Recorder 同时记录 reset controller state。
- `annotate_rm75_mimic.py`、source/annotation/generated merge、Mimic generation 和 replay
  按显式 source kind 选择既有 profile 并传播 provenance；`validate_rm75_mimic_pipeline.py`
  会拒绝 `runtime_reset_gate`、缺失映射或 demo/reset/seed 不一致的输入。
- 自动 Recorder 门禁仍输出 `source_kind=runtime_reset_gate`，主机 fixture 只验证 schema 和拒绝
  边界，不产生或声称 VR 成功数据；既有 scripted D2B `verify-all` 未回归。

## 4. 一键脚本布局

具体代码由执行 Agent 编写。只增加三个用户入口，内部复用现有脚本。

### S1：VR 启动与录制

建议入口：`scripts/run_rm75_vr_collection.sh`

职责只有：

1. 检查 GPU、镜像、场景、production manifest、输出路径和已有冲突进程；
2. 启动 Quest HTTP/WebSocket mapper 与唯一 Isaac Lab collection runtime；
3. 自动选择新的 HDF5/manifest 文件名，默认写入 `outputs/`；
4. 显示 Quest URL、当前 reset 编号、A/B 语义和最终数据路径；
5. `trap` 退出时只清理由本脚本启动的子进程，不杀无关 ROS/Docker 进程；
6. 失败保留 HDF5、manifest 和日志，不覆盖旧数据。

推荐接口：

```bash
./scripts/run_rm75_vr_collection.sh --tag <name>
```

验收：`--help`、参数拒绝、重复文件拒绝、退出清理、fixed smoke、production 9 点 synthetic B、
三位置 synthetic A/B + HDF5 重开通过；真人结果不属于该自动门禁。

### S2：VR 数据一键进入 Mimic

建议入口：`scripts/run_rm75_vr_to_mimic.sh`

推荐接口：

```bash
./scripts/run_rm75_vr_to_mimic.sh \
  --source <vr_source.hdf5> \
  --manifest <vr_source.json> \
  --count 100 --resume
```

职责只有：

1. 输入必须是 `source_kind=vr_teleop`，demo、reset、seed 和 HDF5 一一对应；
2. 复用现有 annotation、DataGenerator、merge、replay、video 和 validator；
3. 按 1→10→目标数量执行，target 使用独立 seed 和 production region；
4. 支持 `--resume`，只续跑缺失分片，不覆盖完整产物；
5. 输出最终 HDF5、manifest、抽样 replay、两个 global 视频和一份摘要报告。

没有真实 VR 成功数据时，只验证 CLI、provenance 拒绝和 host fixture，不能伪造端到端成功。

### S3：自动抓取数据一键进入 Mimic

建议入口：`scripts/run_rm75_scripted_to_mimic.sh`

推荐接口：

```bash
./scripts/run_rm75_scripted_to_mimic.sh --tag <name> --count 100 --resume
```

职责只有：

1. 读取 D2A production manifest 和 9 个 source anchors；
2. reset 后读取实时 handle pose，调用现有 scripted grasp 生成 source；
3. 复用与 S2 完全相同的 annotation、generation、replay 和 batch validator；
4. 所有产物保持 `source_kind=scripted`，文档明确其用途是 smoke/回归/演示；
5. 默认顺序 source→annotation→Mimic 1→10→N，不重新扫描 D2A、不调抓取参数。

现有 `run_rm75_mimicgen_pipeline.sh` 作为底层实现保留；新入口应是薄封装和清晰参数，不复制
其 1→10→100 调度代码。

## 5. 文档信息架构

### 5.1 用户阅读入口

仓库根 `README.md` 是唯一第一入口，只保留：项目是什么、环境基线、两条 Quick Start、当前
完成度、输出不上传说明和编号文档索引。README 不承载长参数表或故障历史。

用户文档统一收敛到 `docs/core/`，编号固定、每篇只负责一件事：

| 编号 | 建议文件 | 唯一职责 |
| --- | --- | --- |
| 00 | `00_project_plan.md` | 目标、边界、阶段状态和交付定义 |
| 01 | `01_environment_setup.md` | 本机环境、镜像、GPU、场景与启动前检查 |
| 02 | `02_vr_collection.md` | VR 启动、操作、reset、A/B、输出与恢复 |
| 03 | `03_scripted_collection.md` | 自动抓取 source、适用边界、命令与产物 |
| 04 | `04_mimic_pipeline.md` | 两种 source 共用的 annotation/generation/replay |
| 05 | `05_validation_delivery.md` | L0/L1/L2 验收、视频、manifest 和交付清单 |
| 06 | `06_troubleshooting.md` | 常见失败、恢复命令和问题日志入口 |

不要在 `docs/core/` 之外再新建同主题教程。现有内容按职责迁移后，旧文件要么删除，要么移入
`docs/legacy/`，不能让新旧两套命令同时出现在 README 路由中。

### 5.2 维护文档边界

- `AGENTS.md`：硬规则，不放操作教程；
- `PROJECT_SETUP.md`：稳定路径与机器可复制命令，用户文档只链接，不复制整段；
- `docs/run_log.md`：真实运行结果；
- `docs/problem_log.md`：问题、根因和防复发；
- `docs/cache/`：Agent 热记忆，不进入用户阅读路线；
- `docs/reference/`：版本固定的长参考；
- `docs/legacy/`：历史内容，不作为当前入口。

所有新增用户文档必须有编号；更新链接后运行死链检查。一个命令只在一个权威位置维护，其他
文件通过链接引用，避免分叉。

## 6. `outputs/` 与交付边界

当前 `.gitignore` 已包含 `outputs/`，数据集、视频、截图、日志和权重不会上传 Git。后续 Agent
不得修改这一规则，也不得使用 `git add -f outputs/...`。

所有一键脚本默认只把运行产物写入：

```text
outputs/datasets/
outputs/videos/
outputs/screenshots/
outputs/logs/
```

代码和文档提交前必须执行：

```bash
git check-ignore outputs/
git status --short
git diff --cached --name-only
```

验收：暂存区和最新提交中不存在 `outputs/`、HDF5、MP4、权重或运行日志；README 明确说明
如何在本机生成这些产物。

## 7. 执行顺序与验收

### P0：关闭 D2C

- 保留现有 `demo_83.mp4` 和三次 formal failure 记录为诊断证据；使用已有 formal physical
  replay 成功且与 `demo_77` 距离最大的 `demo_69` 生成第二段视频；
- 更新 selection provenance 并运行既有 `verify-batch`；不得重跑 100 条、修改 success、控制器
  或新增恢复框架；
- batch validator 必须确认 100 条、至少 20 个不同 XY、抽样至少 8/10、两个不同 target 视频。

当前执行结果：100 条合并、抽样 `9/10` 和 `demo_77`/`demo_69` 两段 MP4 均保留；`demo_83`
按原定参数连续 3 次失败且未被继续调查，`demo_69` 按相同参数 replay 成功并生成
`119` 帧视频。selection provenance 已从 `[77,83]` 更新为 `[77,69]`，`verify-batch` 返回
`RM75_MIMIC_BATCH_VALIDATE_OK`（视频帧数 `124/119`），P0 已关闭并进入 P1。

### P1：修 VR recorder 与 production reset

- 修复 5-term/EEF target 回归；
- VR 正式采集读取 D2A production manifest，使用与 scripted source 相同的 9 anchors；
- fixed、D1 reset-only 与 scripted D2B/D2C 不回归。

当前执行结果：主机单测 `101/101` 通过；固定 reset 的 Recorder A/B+HDF5 重开门禁返回
`RM75_COLLECTION_RUNTIME_OK`（9 个 60 Hz samples，`target_eef_pose` 为 `(9,4,4)`，B 未增加
demo）；production reset-only 从 `d2a_reset_scan.json` 读取并使用 9 个 source anchors，返回
`RM75_VR_RESET_RUNTIME_OK`（9/9 reset、最大 stone position error `0.720 mm`、单 writer）。
既有 D2B `verify-all` 仍通过，未重跑任何 D2A/D2B/D2C 数据；P1 已关闭，进入 P2。

### P2：完成 provenance 和 VR→Mimic 输入接口

- VR manifest 建立成功 demo 与 reset 一一映射；
- annotation/merge/generation/validator 严格传播显式 source kind；
- 现有 pipeline 支持外部 source HDF5/manifest，不复制第二套 DataGenerator 逻辑。

当前执行结果：validator 已支持 `scripted` 与 `vr_teleop` 两种 source stage；live runtime 的
manifest 会记录成功 demo、reset sample、seed、offset、HDF5 文件和 `vr_teleop` provenance，
而 `--auto-record-steps` synthetic 仍保留 `runtime_reset_gate` 并被 source gate 拒绝。annotation、
Mimic generation、merge、replay 和 batch validator 已按 source kind 传播；新增主机 provenance
fixture 3/3 通过，新增 9-step Recorder 门禁返回 `RM75_COLLECTION_RUNTIME_OK`，HDF5 含
`reset_controller_state`。既有 D2B `verify-all` 仍通过，没有重跑 D2C 100 条或修改其数据。

### P3：编写三个一键入口

- 依次完成 S1、S2、S3；每个入口有 `--help`、输入校验、`--resume` 或明确的不可恢复提示；
- shell 只做编排，Python 继续承担已有的数据和 manifest 逻辑；
- 不增加通用工作流引擎、配置框架或后台服务。

当前执行结果：S1 `run_rm75_vr_collection.sh` 只启动唯一 collection runtime 和 Quest
mapper，自动分配 HDF5/manifest、保存两个子进程日志并只回收自身 PID；S2
`run_rm75_vr_to_mimic.sh` 在 Docker 前拒绝非 `vr_teleop` source，并复用底层
annotation、Mimic 1/10/N、replay、video 和 batch validator；S3
`run_rm75_scripted_to_mimic.sh` 固定 `scripted` provenance，读取 D2A anchors 并复用同一
底层阶段。三个入口各自的 help/参数测试均为 `3/3`，全仓库 unittest 为 `113/113`，Shell
语法和 `git diff --check` 通过；S2 对现有 synthetic `runtime_reset_gate` 返回预期拒绝，
既有 D2B `verify-all --resume` 未启动新生成且通过。S1/S2/S3 分别提交并推送为
`21abb90`、`4693586`、`ed7e16a`。没有真实 Quest source，因此 D3B/D4/P5 仍未开始。

### P4：收敛 README 与编号文档

- 先建立编号目录和迁移表，再逐篇迁移；
- README 同时展示 VR 正式路径和 scripted 辅助路径，并明确 provenance；
- 删除/归档被替代的并行文档，修复全部链接；
- 以三个一键脚本的 `--help` 和 dry/preflight 输出校对文档命令。

当前执行结果：根 `README.md` 已收敛为项目边界、环境基线、两条 Quick Start、完成度、输出
边界和编号索引；`docs/core/00～06` 分别承担计划、环境、VR、scripted、Mimic、验收和排障
职责。旧的 `01_task_scope.md`、`02_scene_contract.md`、`03_vr_teleop_readiness.md`、
`04_collection_state_and_dataset.md`、`05_mimic_official_pipeline.md`、
`06_acceptance_sequence.md` 已删除，当前文档链接检查返回 `MARKDOWN_RELATIVE_LINKS_OK`，
旧编号文件名无残留。全仓库单测 `113/113`、三个入口和底层 pipeline 的 Shell 语法、文档
行数预算和 `git diff --check` 均通过；没有重跑数据或写入 Git 的 `outputs/`。P4 已关闭，
按停止边界进入 P5，等待真人 Quest 的 D3B。

### P5：真人与最终闭环

- D3B：真人采集至少 10 条 `vr_teleop` 成功 source，覆盖至少 5 个 reset，抽 3 条回放；
- D4：用 VR source 完成 Mimic 1→10→100，100 条至少 20 个不同 target XY，抽样至少 8/10，
  两个 global 视频通过；
- 完成后达到 L2，才能宣称“VR→Mimic 全流程完成”。

## 8. 防臃肿规则

- 不重写已经通过的控制器、抓取轨迹、DataGenerator、replay 或 batch 逻辑；
- 不新建与现有 pipeline 等价的第二套大型脚本；三个新入口只负责编排和来源约束；
- 不扩展 yaw、RGB、并行环境、跨机器训练和研究级参数消融；
- 修改某模块时只顺手删除该模块内直接重复的分支，不进行全仓库重构；
- 一个工作包一个提交，验证只覆盖当前风险；不为补文档重跑 100 条；
- 不放宽 formal success、不删除失败点、不复制数据、不伪造 provenance。

## 9. 给执行 Agent 的任务说明

> 你负责按 P0→P4 连续实施，P5 在真人到场后再做。先读取 `AGENTS.md`、核心记忆和本计划。
> P0 保留 `demo_83` 诊断证据，改用已有 formal physical replay 成功的 `demo_69` 补齐第二段视频
> 并通过 `verify-batch`，不重跑 100 条。随后修复 VR recorder
> 的 5-term/EEF target 回归，让 VR 正式采集读取 D2A production manifest，并把成功 demo、
> reset、seed 和 `source_kind=vr_teleop` 写成可供 annotation 使用的 manifest。
>
> 在此基础上编写三个薄的一键入口：VR 启动录制、VR 数据进入 Mimic、自动抓取数据进入 Mimic。
> 两种 source 必须复用同一 annotation/DataGenerator/replay/validator，不复制核心 pipeline。
> 最后从根 README 开始收敛 `docs/core/00～06` 编号文档，一篇只负责一件事；旧的重叠文档迁移
> 后删除或归档，不能保留两套入口。`outputs/` 已被 Git 忽略，严禁强制加入提交。
>
> 每完成 P0、P1、P2、P3、P4 中一个工作包，做针对性测试、`git diff --check`、更新计划与日志，
> 独立中文提交并推送。不要重写控制器，不做 yaw/RGB/并行环境，不建通用框架，不为指标放宽
> success。D3B 真人 Quest 是停止边界，synthetic/scripted 不能冒充 `vr_teleop`。

## 10. 官方版本依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html)
- [Isaac Sim 5.1.0 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1.0 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
