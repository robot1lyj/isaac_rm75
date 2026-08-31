# RM75 VR 遥操作到 Mimic 数据生成交付计划

状态：**D1、D2A 物理扫描、D2A-F 冻结修正和 D2B scripted source/annotation/
Mimic 1→10 链路已完成；唯一下一动作是 D2C 的 100 条批量与视觉抽查。最终产品仍须使用 VR
遥操作源数据**。

最后更新：2026-08-31。

本文件是当前 RM75 冰壶 Mimic 工作的唯一活动计划。文件名保留 `scripted` 只是为了维持既有
链接；它不代表产品方向。旧版设计和审计由 Git 历史追溯，后续不得另建平行计划。

## 1. 最终目标与当前替代路径

最终产品只有一条主线：

```text
冰壶在机械臂可达区域随机 reset
  → 操作者通过 VR 完成抓取
  → RecorderManager 保存成功示教
  → 官方 Mimic 标注
  → Mimic 在新 reset 位置生成轨迹
  → 物理执行、成功判定和抽样回放
  → 大规模 VR-source Mimic 数据集
```

固定脚本自动抓取只是一条临时替代路径，用于真人不在场时验证 reset、数据格式、标注、官方
DataGenerator、回放和批量运行。它不能替代 VR 源示教，不能被写成最终数据采集方案，也不能
冒充 `vr_teleop` 数据。

| 交付层级 | 含义 | 当前状态 |
| --- | --- | --- |
| L0 工程 smoke | 固定/近固定位置的脚本源能跑通 Recorder→标注→Mimic→回放 | 已完成 |
| L1 当前可交付 | 随机 reset 接入 VR runtime，并用脚本代理证明多位置和批量链路 | 进行中（D2C 100 条） |
| L2 最终产品 | 真实 VR 随机位置示教作为源数据，完成 Mimic 批量生成 | 等待真人复验 |

执行者必须在报告中标明当前达到 L0、L1 或 L2；L1 不得写成“VR 全流程已完成”。

## 2. 已完成内容（压缩记录）

以下事实已有代码、HDF5、提交和视频支撑，不再重复优化：

1. RM75 环境、速度 IK、正式抓取 success、A/B 采集状态机、60 Hz RecorderManager、HDF5
   重开和动作回放基础链已经接通。
2. 官方 annotation 与 `isaaclab_mimic.datagen.DataGenerator` 已由脚本源跑通；没有在 episode
   中 teleport 对象，也没有离线编造 action/state。
3. 脚本抓取在每次 reset 后已经读取实时把手 pose 再规划；这一能力只需复用和验证，不应重写。
4. `s5c` 十条数据全部使用相同生成 reset，且只有 3 个唯一 action payload；它只保留为 L0
   诊断基线，不能作为泛化或训练数据质量证明。
5. 两段现有场景视频证明标称抓取可行，也证明 source/generated 运动几乎相同；产物保留在
   `outputs/videos/rm75_mimic/`，不进入 Git。

本计划已做两轮自审：第一轮确认现有 reset-only event、VR runtime 集中 reset 入口、脚本实时
把手 pose、自动 A/B 和 DataGenerator 接点足以连续实施 D1→D2→D3A；第二轮冻结真人边界并删除
姿态搜索、控制器对照、噪声消融等非当前阻塞项。2026-08-31 执行后复审又发现 D2A 冻结器偏离
既定矩形规则；这属于验收代码缺陷，不应先调抓取或重跑 50 个物理点。

## 3. 两次随机化必须同时存在

### 3.1 VR 采集随机化

每次启动新 episode 前，由 Isaac Lab runtime 在 reset 边界采样冰壶位置；机器人、夹爪、控制器、
VR 锚和 Recorder 仍按既有安全顺序清零。settle 完成后核对“请求位置与实际位置”，再允许新的
Grip 开始录制。A 成功写盘或 B 放弃后，都进入下一次随机 reset。

### 3.2 Mimic 生成随机化

标注后的 VR 成功示教作为 source pool。官方 DataGenerator 每次 trial 使用独立随机种子在同一
可达区域采样新的 target reset；正式批量入口不得传固定 reset index。源示教和生成目标使用不同
随机序列，manifest 记录 selected source、source pose、target pose、seed 和失败原因。

### 3.3 统一 reset 契约

VR runtime、脚本代理和 Mimic generation 必须复用同一份小型 reset profile/采样逻辑，不能各自
维护三份坐标表。这里的 `Δx/Δy` 是相对于冰壶默认 root pose 的 world/env XY 偏移，不是绝对
世界坐标，也不是机械臂的完整工作空间。第一版只做 XY 平移，保持 `yaw=0`：

```text
D1 机制门禁：Δx = {-10, -5, 0} mm，Δy = {-8, -1.5, +5} mm，共 9 点
D2 候选扫描：Δx/Δy = {-30, -15, 0, +15, +30} mm，共 25 点
第一版姿态：Δyaw = 0
```

D1 的厘米级范围只验证 sampler、reset 和状态机，不作为数据泛化范围。D2 先运行上述
`60 mm × 60 mm` 候选扫描。冻结器必须枚举由**连续已测网格线**组成、包含默认 `(0,0)`、每轴
至少 3 个已测值的轴对齐矩形；矩形内所有已测点都计入，正式成功率至少 `8/9`。按面积最大、
成功率更高、成功点更多、bounds 字典序更小的顺序唯一选择。source anchors 再从所选矩形内按
覆盖范围最大和成功数优先确定 3×3，至少 8/9 成功。不得先要求固定“中心 3×3”通过，也不得
跨过中间失败网格线只拼接远端成功点。

若全包络不存在合格矩形，允许整体缩小候选包络一次并重新完整扫描。所有扫描结果必须保留，
不能逐点删除失败样本或运行后只挑好看的位置。修冻结器不改变 formal success、接触阈值、轨迹
或任何物理结果。

后续脚本 source、VR source 和 Mimic target 都使用冻结后的 production region：source 使用
3×3 锚点，Mimic target 用独立 seed 在矩形内连续采样。reset 只允许发生在 episode 边界，episode
内禁止移动、传送或重置冰壶。

## 4. 工作包与顺序

每次只完成一个工作包，验证、更新本计划、独立提交并推送后再继续。不要为了“顺手整理”提前
改写后续模块。

### D0：冻结脚本 smoke 和正确口径

状态：**已完成**。

证据：`s5c` 的 source/annotation/DataGenerator/replay、两段本地视频及提交 `2b65aad`。结论仅为
工程链可执行，数据增强有效性未通过。

### D1：把统一随机 reset 接入 VR 采集 runtime

状态：**已完成**。

目标：让 VR 采集入口在每次 A/B 后得到新的可达冰壶位置，同时保持现有 A/B、Grip 重武装、
单 writer 和 Recorder 语义不变。

执行：

1. 建立唯一 reset profile 和确定性 sampler，支持 `fixed` 与 `reachable_xy` 两种模式、显式 seed；
2. `run_rm75_vr_reset_runtime.py` 在 `env.reset()` 前安装本次样本，settle 后读取实际 stone/handle
   pose，reset audit 改为比较请求值与实际值，而不是要求每次 handle pose 完全相同；
3. 每次成功或放弃后推进 sampler；控制器、机器人默认姿态和 Grip release→press 门禁不变；
4. manifest/运行日志记录每次 attempt 的 reset index、seed、请求值、实际值和最终结果；
5. 保留 fixed 模式作为回归入口，现有固定 reset 小测试不得被破坏。

最小验收：

- host 单测覆盖同 seed 可复现、不同 index 有变化、越界拒绝和 fixed 兼容；
- headless 连续执行冻结的 9 个 reset，9 个请求位置均被实际应用，位置误差不超过 `1 mm`；
- reset 只发生在边界，机器人 reset、单 writer、A/B 与 Grip 重武装门禁继续通过；
- 不要求真人 Quest 在本工作包内到场。

证据：`python3 tests/test_rm75_vr_reset.py` 34/34、全仓库单测 96/96、Python/Shell 语法、
`validate_isaac_vr.py` 和 `git diff --check` 通过。使用
`RM75_RESET_MODE=reachable_xy RM75_RESET_SEED=20260826 RM75_RESET_ONLY=1
RM75_AUTO_RESET_COUNT=8` 完成初始 reset 加 8 次 synthetic B，共 9/9 个 D1 锚点；
manifest 为 `outputs/datasets/rm75_vr_reset_d1_final.json`，所有 attempt 为 `ready`，
请求/实际位置最大误差 `0.720 mm`，旋转误差 `0.691 mrad`，机器人参考 EEF/关节最大误差
`0.0175 mm/0.000205 rad`。fixed 模式的 reset-only 回归也通过。

剩余：D2A 已完成全包络与半包络各 25 点，D2A-F 已从现有 manifest 冻结
`[-15,+15]×[-15,0] mm` production region（`14/15`、anchors `9/9`）；D1 不包含真人 Quest
验收。下一步为 D2B，不调物理、不重扫 Isaac。

### D2：扩大可达区域并用脚本代理验证完整链路

状态：**进行中：D2A、D2A-F、D2B 已完成，当前唯一工作包为 D2C**。

目标：在真人不在场时，证明同一 reset 契约能支撑“多位置 source→annotation→官方
DataGenerator→replay”，为 VR 正式数据排除基础设施故障。

#### D2A：可达区域扫描与冻结

状态：**已完成：物理扫描与冻结结论均已完成**。

证据：使用本机 RTX 4060 Ti、`fasim-isaac:5.1.0-rm75-lab232`、v003 场景、独立 Isaac Sim
进程和 `scan_rm75_reset_region.py --seed 20260831 --resume` 完成两次 25 点清单。全包络
`±30 mm` 为 `14/25` 正式成功；按规则唯一重扫的半包络 `±15 mm` 为 `15/25` 正式成功。50 个
点均记录 requested/actual reset pose、settle
后 pose、handle pose、到达状态、双指接触、formal success、失败原因和运行时长；半包络复跑用于
恢复一次收尾脚本故障，结果与首次物理运行逐点一致。清单为
`outputs/datasets/rm75_mimic/d2a_reset_scan.json`，失败点和首次中断产物均保留在 outputs。

复审发现旧 `freeze_production_region()` 先用固定中心 3×3 作前置门禁，错误拒绝了非中心可行
矩形。D2A-F 已删除该门禁，按连续已测网格和区域内全部点的 `>=8/9` 成功率选择；现有
manifest 正式选中 `Δx=[-15,+15] mm、Δy=[-15,0] mm`，连续网格 `14/15` 成功，覆盖边界的
3×3 source anchors 为 `9/9`。50 个原始点记录未变。

#### D2A-F：修正冻结器

状态：**已完成**。

证据：`freeze_production_region()` 已实现连续网格矩形、区域 `>=8/9` 成功率和确定性
boundary-covering 3×3 anchors；回归测试证明旧中心门禁会得到 `6/9` 但新规则选择半包络
`[-15,+15]×[-15,0] mm`、`14/15`、anchors `9/9`。`--select-only` 只重算现有 manifest，
未启动 Isaac Sim；50 点原始 `points` 记录逐点不变。reset 单测 `37/37`、全仓库 unittest
`99/99`、Python 编译、`git diff --check` 和文档写回均已完成。

D2A-F 验收：50 点原始结果保持不变；修正后的 manifest 有唯一 production region，区域每轴至少
3 个已测值、内部已测成功率至少 `8/9`，source anchors 至少 8/9 成功。若仍无区域，保留证据并
停止数据放大，不得改阈值或重跑后挑点。

#### D2B：1 条与 10 条完整链路

状态：**已完成（脚本代理路径，不能替代 VR source）**。

证据（`RM75_MIMIC_OUTPUT_TAG=d2b`，本机 RTX 4060 Ti、
`fasim-isaac:5.1.0-rm75-lab232`、单环境、60 Hz）：

- source-one 与 source-ten 使用冻结的 9 个 source anchors，分别为 `1/1`、`10/10` 成功；
  source replay 保持严格状态/速度门禁并通过。
- annotation 为 `10/10`，canonical `eef_pose`、`object_pose`、`target_eef_pose` 均完整；
  `source_kind=scripted` 和 production region provenance 贯穿合并文件。
- Mimic-one 为 `1` 条成功（`2` 次尝试、`1` 次失败）；Mimic-ten 为 `10` 条成功
  （`24` 次尝试、`14` 次失败），每条 selected source、target pose、seed 和失败计数均进入
  manifest；10 条 target XY 全部不同，均在 `[-15,+15]×[-15,0] mm` 内。
- 生成数据从各自 reset 重新执行并完成正式 physical success：`10/10`；生成回放明确使用
  `replay_from_reset + preserve_reset_object_state + reencode_targets + physical_success_only`。
  该模式只放宽官方生成轨迹的逐状态一致性，不放宽 formal success；source replay 仍为严格
  状态/速度门禁。generated-one 的 scene/global/wrist 真实像素门禁已通过。
- 期间修正了 `--demo-name` 单 demo 回放按局部索引套用错误 reset 的缺陷，并保留旧报告作为
  诊断证据；未重跑 D2A 物理点、未改变 success 条件。

1. 用冻结的 source anchors 生成脚本成功源，manifest 明确 `source_kind=scripted`；
2. 完成 annotation、Mimic-one、replay-one，再完成 Mimic-ten 和抽样回放；
3. generation 移除 `--fixed-reset-index 0`，target 使用独立 seed 在 production region 采样；
4. 十条 generated 至少覆盖 5 个不同 target XY，失败尝试和 selected source 均进入 manifest；
5. 通过后独立提交 D2B，再进入 D2C，不重复调优已经通过的 one/ten。

#### D2C：100 条批量与视觉抽查

状态：**下一工作包：待执行**。

1. 复用现有跨 demo 进程隔离，扩展数量参数和 `--resume` 即可；不新建并行调度框架；
2. 顺序生成 100 条 state-only 成功数据，保留失败计数、随机种子和每条 target pose；
3. 随机抽 10 条物理回放，至少 8/10 通过；失败项按真实原因报告，不临时换样本；
4. 查看两个不同 target 位置的视频，其中至少一个独立全局视角能同时看到夹爪、把手和任务区域；
5. 记录总耗时、成功/失败数和峰值显存，独立提交 D2C。

最小验收：100 条 generated 至少覆盖 20 个不同 target XY；manifest 明确
`source_kind=scripted`；不存在整批固定 reset；结构校验、抽样回放和真实像素检查通过即达到 L1。
动作噪声、yaw 泛化和研究级成功率不阻塞本阶段。

### D3：VR 随机位置采集预检与真人示教

状态：**D3A 等待 D2C；D3B 等待操作者回场**。

目标：把脚本代理替换为正式 VR source，而不是继续增加脚本数据规模。

#### D3A：无需真人的采集预检

1. 在 production region 下用 synthetic B 连续 reset，验证样本推进、实际 pose、Grip 重武装、
   机器人固定 reset 和单 writer；
2. 用现有自动 Recorder A/B 门禁在至少 3 个不同位置分别完成保存、放弃、flush 和 HDF5 重开；
3. 自动门禁产物标记 `source_kind=synthetic_gate`，不得标记 `vr_teleop`；
4. 准备一份最短真人操作清单：启动命令、画面检查、Grip/Trigger/A/B、当前 reset 编号、数据文件、
   失败后如何保留现场；稳定命令写入 `PROJECT_SETUP.md`；
5. D3A 通过后独立提交；没有真人时把 D3B 保持 pending，不得模拟人类成功证据。

验收：不同位置的 synthetic A/B、HDF5 重开、provenance、随机 reset 和 fixed 回归全部通过；
执行者可以声明“VR 随机采集代码已就绪”，不能声明“VR 真人采集已完成”。

#### D3B：真人 Quest 随机位置示教

1. GUI/Quest 下复验三轴方向、Trigger、Grip、A、B、暂停持位和 reset 后重武装；
2. 在 `reachable_xy` 下采集至少 10 条成功 VR 示教，覆盖至少 5 个不同 reset 位置；
3. A 只在操作者确认抓取后提交，B 和失败尝试进入统计但不写入成功 source dataset；
4. 每条成功示教保存 `source_kind=vr_teleop`、请求/实际 reset pose、seed 和 Recorder 字段；
5. 抽取至少 3 条从 initial state 做完整动作回放，确认动作、状态和任务 success 一致。

验收：Quest live 证据、10 条真实 VR 成功示教、位置覆盖和 3 条回放均通过，才能声明“VR 数据
采集完成”。录到固定位置的 10 条不能替代该门禁。

### D4：使用 VR source 完成 Mimic 批量生成

状态：**等待 D3**。

目标：完成最终产品定义中的 VR→Mimic 闭环。

执行与验收：

1. 对 VR 成功示教运行官方 annotation，输入 manifest 必须为 `source_kind=vr_teleop`；
2. 依次生成 1 条、10 条、100 条，target reset 使用独立 seed 且覆盖至少 20 个 XY；
3. 100 条均为 DataGenerator 经 `env.step()` 物理执行后保存的成功 episode，失败尝试单独统计；
4. 随机抽 10 条回放至少 8/10 成功，并查看两个不同位置的真实视频；
5. 数据集、manifest、运行报告和命令齐全后达到 L2，才允许写“VR-source Mimic 全流程完成”。

### D5：代码和文档收敛

状态：**与 D1～D4 随功能渐进更新，最终在 D4 后关闭**。

文档重心必须始终是 VR 主线，脚本路径放到“离线 smoke/故障排查”小节。每完成相关功能就更新
唯一归属，不能等最后一次补写：

- `PROJECT_SETUP.md`：只维护可复制的 VR 采集、标注、生成、回放和批量命令；
- `docs/architecture/vr_teleop.md`：VR 输入、A/B、随机 reset 和 Recorder 数据流；
- `docs/core/04_collection_state_and_dataset.md`：episode、reset、provenance 和 HDF5 契约；
- `docs/core/05_mimic_official_pipeline.md`：VR source pool、annotation 和 DataGenerator 顺序；
- `source/rm75_curling_mimic/README.md`：最短运行入口及 scripted fallback 的明确边界；
- 本计划：只保留当前状态、已完成摘要、证据和唯一下一动作。

代码整理只消除直接阻碍主流程的重复 reset 配置和入口歧义。暂不大规模搬文件、改名、重写控制器
或建设通用实验框架；稳定 shell 入口尽量兼容。

## 5. 当前与最终完成定义

当前时间紧张交付达到 L1 即可提交，但本轮尚未达到：

- D1、D2A、D2A-F、D2B 已完成；D2C、D3A 尚未完成，故 D2 尚未整体关闭；
- 随机 reset 已接入 VR runtime，但真人 Quest 门禁明确标记 pending；
- 脚本代理完成 100 条多位置 smoke，并明确不是正式训练数据；（D2C 仍待执行）
- 文档第一入口讲 VR 主线，脚本只作为 fallback；
- 验证、运行证据、提交、推送和工作树状态完整。

最终项目达到 L2 才算产品闭环：D3、D4 完成，Mimic 的 source 必须来自真实 VR 遥操作。

## 6. 5～6 小时连续执行规则

执行 Agent 获准在一次长任务中按以下优先级连续推进，但每个子工作包仍须独立验证、提交并推送：

```text
优先级 1：D2B source/annotation/Mimic 1→10
优先级 2：D2C 100 条批量 + 抽样回放 + 两段视频
优先级 3：D3A 无人值守 VR 采集预检和真人操作清单
优先级 4：D3B 真实 Quest 操作（停止边界）
```

先复用已冻结的 D2A production region 完成 D2B；不得重跑已完成的 50 点，也不得借机调整抓取
轨迹。随后完成 D2C 并尽量完成 D3A。若 100 条批量在时限内未结束，必须保留
可恢复的分片、manifest 和续跑命令，报告已完成数量，不能把部分结果写成 100 条完成。

下游只在上游门禁通过后继续。当前先修验收器与计划不一致的问题；只有修正后的规则仍找不到
区域，才重新讨论物理抓取。遇到真人缺席只暂停 D3B，继续完成 D3A、文档和结果整理。不得重建
基础镜像、启用并行环境、改变 success 条件或跨过失败门禁。

## 7. 明确暂缓项

以下内容不应抢占 D1～D4：

- yaw、动作噪声、更大工作空间和复杂物体分布；
- 双 RGB 写入大规模数据集、并行环境和跨机器扩容；
- 抓取姿态搜索、控制器重写和研究级参数消融；
- 通用配置框架、全目录重构或为了漂亮指标修改 success 条件。

这些内容只有在 XY 的 VR→Mimic 主链完成后，才能另行排期。

## 8. 持续更新和防特调规则

每完成一个独立工作包，必须立即更新本文件并提交：

```text
状态：未开始 / 进行中 / 已完成 / 阻塞
证据：提交、命令、产物和最小指标
剩余：尚未满足的验收条件
下一步：唯一下一动作
```

已完成项压缩为 1～3 行；详细失败写 `docs/problem_log.md`，重要运行证据写 `docs/run_log.md`。
固定 seed 和 9 个锚点必须在运行前声明；报告全部尝试，不能删失败点、放宽 success、复制数据或
把 provenance 改成 VR。validator 只做必要的 pose 覆盖、数据结构、回放和 provenance 检查，
不把 action 哈希、噪声消融或完美视频变成当前阻塞项。

## 9. 给执行 Agent 的长任务指令

> 你是本计划的执行 Agent，本轮可以继续工作 5～6 小时。D1、D2A、D2A-F 和 D2B 已完成；唯一下一
> 工作包是 D2C：复用 manifest 中冻结的 `[-15,+15] mm × [-15,0] mm` production region 和
> 已通过的 source/annotation/Mimic 1→10 链路，完成 100 条 state-only 生成、抽样回放和两个
> 不同 target 的视频。
> generation 必须移除 `--fixed-reset-index 0`，target 使用 production region 内独立 seed，并
> 在 manifest 记录 selected source、target pose、seed 和失败原因。不得重跑 D2A 物理点、不调抓取、
> 不改 success；脚本数据始终标记 `source_kind=scripted`。D2C 通过后继续 D3A。
> 后续 scripted source 仍需完成
> annotation、Mimic 1→10→100、抽样回放和两个不同
> target 视频；脚本数据始终标记 `source_kind=scripted`。如果时间允许，继续 D3A，在多个位置跑
> synthetic A/B、Recorder/HDF5 重开并完善真人操作清单，产物标记 `synthetic_gate`。D3B 必须
> 等真人 Quest，绝不能用脚本或合成事件冒充。不要优化旧 `s5c`，不要扩展 yaw、RGB、噪声、
> 并行环境、控制器调参或通用框架，不放宽 success，不删除失败点。100 条未跑完时保留分片和
> `--resume` 命令并如实汇报。最终产品方向始终是随机 reset 下的 VR 示教→官方 Mimic 标注→
> DataGenerator 批量生成。

## 10. 官方版本依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html)
- [Isaac Sim 5.1.0 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1.0 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
