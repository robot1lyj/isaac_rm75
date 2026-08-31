# RM75 VR 遥操作到 Mimic 数据生成交付计划

状态：**D0 已完成，唯一下一工作包为 D1；当前只能交付工程 smoke，最终产品仍须使用 VR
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
| L1 当前可交付 | 随机 reset 接入 VR runtime，并用脚本代理证明多位置和批量链路 | 未完成 |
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
把手 pose 和 DataGenerator reset 接点足以支撑增量实现；第二轮删除旧计划中的姿态搜索、控制器
对照、噪声消融等非当前阻塞项，只保留 XY、单环境、state-only 和必要抽样验收。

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
维护三份坐标表。第一版只做 XY 平移，保持 `yaw=0`：

```text
候选区域：x ∈ [-10, 0] mm，y ∈ [-8, +5] mm，yaw = 0
源位置门禁：运行前冻结 3×3 共 9 个锚点
Mimic target：在同一区域用固定 seed 独立采样
```

该区域是保守起点，不是永久产品边界。若冻结锚点存在真实物理不可达，可以根据完整失败记录
整体缩小一次；不得逐点删除失败样本或运行后挑选好看的位置。reset 只允许发生在 episode 边界，
episode 内禁止移动、传送或重置冰壶。

## 4. 工作包与顺序

每次只完成一个工作包，验证、更新本计划、独立提交并推送后再继续。不要为了“顺手整理”提前
改写后续模块。

### D0：冻结脚本 smoke 和正确口径

状态：**已完成**。

证据：`s5c` 的 source/annotation/DataGenerator/replay、两段本地视频及提交 `2b65aad`。结论仅为
工程链可执行，数据增强有效性未通过。

### D1：把统一随机 reset 接入 VR 采集 runtime

状态：**未开始，唯一下一工作包**。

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

### D2：用脚本代理验证多位置完整链路和批量能力

状态：**未开始，等待 D1**。

目标：在真人不在场时，证明同一 reset 契约能支撑“多位置 source→annotation→官方
DataGenerator→replay”，为 VR 正式数据排除基础设施故障。

执行：

1. 复用现有“reset 后读取实时把手 pose”自动抓取，不重写控制器和抓取算法；
2. 对冻结的 9 个源锚点逐点运行并保留全部尝试；至少 8/9 完成正式物理 success；
3. 标注成功脚本源，Mimic 生成时移除 `--fixed-reset-index 0`，使用独立 target seed；
4. 先做 1 条、10 条门禁，再生成 100 条 state-only 成功数据；失败计数不得丢失；
5. 随机抽 10 条生成数据物理回放，至少 8/10 通过；查看两个不同 target 位置的视频，其中至少
   一个独立全局视角能同时看到夹爪、把手和任务区域。

最小验收：100 条 generated 至少覆盖 20 个不同 target XY；manifest 明确
`source_kind=scripted`；不存在整批固定 reset；结构校验、抽样回放和真实像素检查通过即达到 L1。
动作噪声、yaw 泛化和研究级成功率不阻塞本阶段。

### D3：真人 VR 随机位置源示教

状态：**等待操作者回场；不阻塞 D1/D2**。

目标：把脚本代理替换为正式 VR source，而不是继续增加脚本数据规模。

执行：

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

当前时间紧张交付达到 L1 即可提交：

- D1、D2 完成；
- 随机 reset 已接入 VR runtime，但真人 Quest 门禁明确标记 pending；
- 脚本代理完成 100 条多位置 smoke，并明确不是正式训练数据；
- 文档第一入口讲 VR 主线，脚本只作为 fallback；
- 验证、运行证据、提交、推送和工作树状态完整。

最终项目达到 L2 才算产品闭环：D3、D4 完成，Mimic 的 source 必须来自真实 VR 遥操作。

## 6. 明确暂缓项

以下内容不应抢占 D1～D4：

- yaw、动作噪声、更大工作空间和复杂物体分布；
- 双 RGB 写入大规模数据集、并行环境和跨机器扩容；
- 抓取姿态搜索、控制器重写和研究级参数消融；
- 通用配置框架、全目录重构或为了漂亮指标修改 success 条件。

这些内容只有在 XY 的 VR→Mimic 主链完成后，才能另行排期。

## 7. 持续更新和防特调规则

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

## 8. 给执行 Agent 的开工指令

> 你是本计划的执行 Agent。先读取 `AGENTS.md`、核心记忆、Mimic mode 和本文件，只执行当前
> 唯一工作包 D1，不要继续优化旧 `s5c`，也不要重写现有脚本抓取或控制器。目标是建立一份
> 可复现的 XY reset profile，把它接入 VR 采集 runtime，并在每次 A/B 后应用新样本；同时保留
> fixed 回归模式、A/B、Grip 重武装、单 writer 和 Recorder 语义。先写最小 sampler 单测，再跑
> 9 个冻结位置的 headless reset 门禁，记录请求/实际 pose 和全部失败。通过后更新本计划、相关
> 唯一归属文档与运行日志，执行 `git diff --check` 和针对性测试，按仓库规则独立提交并推送。
> 不要扩展 yaw、RGB、噪声、控制器调参或通用框架；D1 通过后先独立提交并把 D2 标为唯一
> 下一动作，不要把 D2 混入同一提交。
> 所有脚本数据必须标记 `source_kind=scripted`，最终产品方向始终是随机 reset 下的 VR 示教
> →官方 Mimic 标注→DataGenerator 批量生成。

## 9. 官方版本依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html)
- [Isaac Sim 5.1.0 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
- [Isaac Sim 5.1.0 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
