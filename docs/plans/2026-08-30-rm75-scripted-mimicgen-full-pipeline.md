# RM75 Mimic 项目交付减肥计划

状态：**P0～P4 已完成；P5 C0～C5 已完成。脚本数据链路已跑通，VR 采集和
VR→Mimic 接口已具备；真人 Quest 数据仍是最终 L2 验收边界。本轮继续在不改变现有行为和
验收口径的前提下收敛冗余、注释和文档。**

最后更新：2026-08-31。本文件是唯一活动执行计划；已完成过程只保留摘要，运行证据见
`docs/run_log.md`，问题见 `docs/problem_log.md`，历史实现由 Git 追溯。

新机器镜像与本地安装交接按
[`2026-08-31-rm75-new-machine-handoff.md`](2026-08-31-rm75-new-machine-handoff.md) 执行；
该任务必须同时迁移精确代码提交和被 Git 忽略的最小 runtime 资产，不能只交付镜像。

## 1. 交付目标与边界

交付时只向用户展示两条路径，且两条路径复用同一套 reset、Recorder、annotation、Mimic、
replay 和 validator：

1. 正式主线：VR 采集 `vr_teleop` source → VR 数据一键进入 Mimic；
2. 辅助路径：自动抓取生成 `scripted` source → 一键进入 Mimic。

自动抓取只用于无人 smoke、回归和演示，不能写成最终产品目标，也不能冒充 VR 数据。
`outputs/`、数据集、视频、截图、缓存和权重只保留在本机，不进入 Git。

本轮不做以下工作：

- 不重跑 D2C 100 条数据，不继续追查 `demo_83`，不调整 success 或控制器；
- 不重构已通过的 Mimic 核心算法，不引入工作流框架或新的配置系统；
- 不要求“每行代码都有注释”，不注释第三方、生成文件或显而易见的语句；
- 不以仓库变小为理由删除仍被主线、测试、文档或诊断门禁调用的文件；
- 不把自动门禁写成真人 Quest 验收，D3B/L2 缺口保持诚实。

## 2. 已完成摘要

- D1/D2A：共享 reset event 与 production region 已冻结，9 个 source anchors 可复用；
- D2B/D2C：scripted 1→10→100 已完成，100 条 target XY 不同，抽样物理回放 `9/10`，
  `demo_77`/`demo_69` 视频门禁通过；
- D3A/P2：VR Recorder、A/B、production reset、`vr_teleop` manifest 及下游 provenance 已闭合；
- P3/P4：三个一键入口和 `docs/core/00～06` 已建立，全仓库单测基线为 `113/113`；
- 未完成：真人 Quest 至少 10 条 source 及其 VR→Mimic 实跑，留到现场 L2 验收。

## 3. 必须保留的交付主线

### 3.1 用户入口

- `scripts/run_rm75_vr_collection.sh`：启动 VR 采集；
- `scripts/run_rm75_vr_to_mimic.sh`：真实 VR source 进入 Mimic；
- `scripts/run_rm75_scripted_to_mimic.sh`：自动抓取辅助链路；
- `README.md` → `docs/core/README.md` → `docs/core/00～06`：唯一用户阅读路线。

### 3.2 核心能力

以下能力必须通过调用关系保留，不以文件大小或命名新旧判断是否删除：

- v003 runtime scene、RM75 manager 环境、production reset event；
- VR mapper/runtime、单 writer、速度 IK、Grip/Trigger/A/B 和 5-term Recorder；
- source annotation、DataGenerator、merge、physical replay、视频与 batch validator；
- manifest 中 `source_kind`、demo/reset/seed、target pose 和 selection provenance；
- 直接覆盖上述契约的单元测试、host fixture 和 live 门禁。

## 4. 文档审查结论与修改要求

当前文档已经较简洁，`docs/core/00～06` 均不超过 80 行；问题不是内容不足，而是入口重复、
历史过程暴露过多。执行 Agent 只做以下收敛，不新增同主题文档。

### 4.1 根 README

- 保留项目简介、版本基线、两条 Quick Start、完成度、输出不上传和文档入口；
- 把 `run_rm75_vr_to_mimic.sh` 移到“VR 正式主线”下，形成“采集 → 进入 Mimic”的连续步骤；
- “自动抓取辅助路径”只放 `run_rm75_scripted_to_mimic.sh`，避免读者误判主次；
- 不加入长参数表、阶段历史、问题复盘或内部文件清单。

### 4.2 编号核心文档

- `docs/core/README.md` 的用户编号只到 `00～06`；活动计划和历史计划另设简短“维护者入口”，
  不继续编号为 7、8；
- `00_project_plan.md` 只保留目标、两条路径、当前交付状态和真人 L2 缺口；内部 P0～P4 过程
  压成几行，不重复运行日志；
- `05_validation_delivery.md` 删除 `demo_83` 连续失败、替代视频等历史细节，只保留 D2C 最终
  结论、当前验收标准和 `run_log`/`problem_log` 链接；
- `02`、`03`、`04` 中可各保留一次必要的 `source_kind` 边界，但不要逐段复述同一说明；
- 命令只在负责该任务的文档中完整维护，其他文档只给相对链接。

### 4.3 文档路由与稳定参考

- `docs/README.md` 缩成两级路由：用户使用文档指向 `docs/core/README.md`；维护者资料指向
  `PROJECT_SETUP.md`、日志和 reference 索引，不重复列一遍 `00～06`；
- 审查 452 行的 `PROJECT_SETUP.md`：只保留当前稳定环境、路径、参数和可复制命令；已经结束的
  调试步骤与运行结果移除并链接到日志/Git，不建立第二套教程；
- 检查全部相对链接、脚本名和示例参数；被删除脚本不得残留在 README、core 或 setup 中。

## 5. P5 执行计划（预计 5～6 小时）

### C0：冻结基线并建立去留清单（约 45 分钟）

1. 记录当前提交、干净工作树、`113/113` 单测基线和三个入口的 `--help`；
2. 从三个用户入口向下追踪 shell 调用、Python import、文档引用和测试引用；
3. 给所有受 Git 管理的自研脚本/模块分类：
   `公开入口 / 主线内部实现 / 必要诊断与测试 / 候选删除`；
4. 候选删除项必须写明“替代者、零调用证据、删除风险”，没有证据的先保留；
5. 另列本机 `outputs/` 清理清单：绝对路径、大小、类型、保留/删除理由。

产物不新增永久文档；去留表放在本次提交说明或临时 `outputs/cleanup_audit/`，执行后删除临时表。

放行标准：三个入口及其完整调用树已被标为保留；没有开始批量删除。

### C1：清理本机失败与过期输出（约 30 分钟）

优先候选包括：名称含 `stale`、`incomplete`、`first_attempt` 的数据，失败的旧 replay JSON，
S5A/S5B/S5C 早期 smoke 副本，以及不再被使用的旧 colcon build/log/overlay 备份。

必须保留：

- 正式 runtime 仍引用的 v003 场景；
- D2A production manifest/anchors；
- D2B/D2C 最终 HDF5、manifest、验证报告和 `demo_77`/`demo_69` 视频；
- 当前 VR 采集与回归仍需的 fixture；
- `demo_83` 的最终问题记录；原始失败大文件只有在日志足以复盘且无代码引用时才可删除。

删除前核对没有相关进程写入，先按明确文件列表移动到
`outputs/.trash/<timestamp>/`；完成 C5 回归后再删除该目录并记录回收空间。禁止对整个
`outputs/`、workspace root、通配变量或未解析路径执行递归删除。

放行标准：保留项仍可被 validator 找到；`git status --short` 不出现输出文件；记录清理前后大小。

执行结果（2026-08-31）：C0 调用树和去留表已冻结；C1 将 4,683 个普通文件按明确 allowlist
移动到 `outputs/.trash/20260831T194951/`，其中恢复了 D2B `generated-one` 所需的 3 个
global/scene/wrist pixel files。最终保留 416 个正式文件；待 C5 销毁的原始过期项为 4,680
个、518,362,922 bytes，D2A/D2B/D2C、v003、当前 overlay、VR fixture、像素证据和三段视频
均已复验存在。D2B `verify-all --resume` 与 D2C `verify-batch --resume` 均通过；详细清单为
本次临时 `outputs/cleanup_audit/C0_call_output_audit.md`，完成 C5 后删除。

### C2：清理冗余代码与脚本（约 90 分钟）

先审计、后删除。重点候选仅表示“需要核对”，不等于授权直接删除：

- v002/v003 的重复 scene builder、旧测试入口与一次性导出/截图脚本；
- 已被三个新入口取代的旧 start/replay collection shell；
- 仅服务 S5A/S5B/S5C 早期 smoke 的兼容分支；
- `fixed-reset-index`、`legacy_diagnostic_sequence`、旧 reset-only 诊断模式；
- 无 import、无 shell 调用、无文档引用、无测试引用且已有明确替代者的工具。

每批删除遵循：

1. 用 `rg`、import/call graph 和 Git 历史确认用途；
2. 若主线仍调用，保留并改正命名/说明，不复制替代实现；
3. 删除文件时同步删除死参数、死分支、无效测试和文档引用；
4. 不合并职责差异明显的大脚本，不为减少文件数新建“万能脚本”；
5. 每个独立清理批次单独验证、单独中文提交并推送。

放行标准：三个公开入口不变，`rg` 找不到已删路径，单测与针对性 host 门禁不回归。

执行结果（2026-08-31）：删除 `export_episode_mp4.py`、`test_rm75_curling_s4_preflight.py` 和
`validate_scout_chassis_isaac.py` 三个无 import/call/doc/test 引用的旧工具；v002/v003 依赖的
未版本化基础 scene validator 经门禁发现并恢复保留。删除名称在当前代码/README/core/setup
无残留；contract 门禁、v003 scene 门禁、三入口语法和 unittest `113/113` 通过。

### C3：补齐有价值的注释（约 60 分钟）

只覆盖交付主线中自研且仍在使用的文件：

- 三个 shell 入口：文件头说明用途、输入、输出、副作用和退出清理边界；
- Python 主线模块：模块 docstring；公开类/函数说明契约、关键参数和返回值；
- 非显然逻辑重点说明：共享 reset 坐标定义、Recorder 写入顺序、A/B 原子边界、provenance
  传播、formal physical success、进程隔离和 `--resume`；
- 删除被注释掉的废代码、过期 TODO 和与现状冲突的注释。

不要注释语法，不逐行翻译代码，不补第三方/生成文件，不为了 docstring 改公开接口。

放行标准：新读者能从入口定位主线和关键副作用；注释与实现一致，代码行数没有因空泛注释
显著膨胀。

执行结果（2026-08-31）：为三条公开入口、下层 pipeline、Recorder、collection、reset sampler、
Mimic recorder、replay 和 provenance validator 补充输入/输出/副作用、A/B 原子边界、同一步
写入顺序、reset 坐标、formal physical success、进程隔离和 resume 契约注释；未改变接口或
运行逻辑。三入口 help/语法和 unittest `113/113` 通过。

### C4：按第 4 节收敛文档（约 60 分钟）

修改现有 README、`docs/core/00～06`、`docs/README.md` 和必要的 `PROJECT_SETUP.md`；不新建
教程，不复制命令，不把计划过程写回用户文档。完成后检查：

- VR 是第一主线，scripted 明确为辅助；
- README 的 VR 路径连续覆盖“采集 → Mimic”；
- 用户阅读从 README 到 core 没有多个分叉；
- 最终状态和真人 Quest 缺口诚实；
- 失败历史只在日志/问题记录/Git 中出现。

放行标准：根 README 保持短小，core 每篇单一职责，所有链接与命令存在。

执行结果（2026-08-31）：根 README 已形成“正式 VR 采集→VR source→Mimic”和“scripted 辅助”
两段 Quick Start；core 用户编号收敛为 `00～06`，计划移到维护者入口；`docs/README.md` 只做
用户/维护者二级路由。`00` 和 `05` 去除过程性 fallback 细节，`PROJECT_SETUP.md` 从 452 行
压缩为当前稳定环境、reset/相机契约、一键命令、只读复验和 Git/官方依据。相对链接、脚本
路径、过期名称门禁均通过；详见 C4 提交及本次运行日志。

### C5：最小交付回归与提交（约 45～75 分钟）

按实际改动风险执行，不重跑 100 条：

```bash
bash -n scripts/run_rm75_vr_collection.sh
bash -n scripts/run_rm75_vr_to_mimic.sh
bash -n scripts/run_rm75_scripted_to_mimic.sh
./scripts/run_rm75_vr_collection.sh --help
./scripts/run_rm75_vr_to_mimic.sh --help
./scripts/run_rm75_scripted_to_mimic.sh --help
git diff --check
git check-ignore outputs/
git status --short
```

此外运行全仓库现有 unit tests，并复用已有 D2B `verify-all`、D2C `verify-batch` 做只读验证。
只有运行链代码发生实质变化时，才补一个 source/demo 的对应 host 或 live 门禁；只改注释/文档
不得启动无关 Isaac 全流程。

提交前确认：

- `git ls-files` 中没有 `outputs/`、HDF5、MP4、权重、缓存或临时审计文件；
- 已删除名称无残留引用，三个公开入口及底层文件均存在；
- 最新运行结果写 `run_log.md`，有意义的新问题写 `problem_log.md`；
- `kernel.md`、`context_index.md`、mode 行数满足预算；
- 每个独立功能/清理形成中文提交，推送 `origin/main`，最后工作树干净。

执行结果（2026-08-31）：C5 的三入口 shell/help、contract/v003 host 门禁、全仓库 unittest
`113/113`、D2B `verify-all --resume` 和 D2C `verify-batch --resume` 均通过，未重跑 100 条。
本次 trash 已按 `4,681` 个普通文件、`12` 个符号链接、无特殊文件校验后销毁，临时 C0 清单
同步删除；`outputs/` 从约 `597M` 降至约 `86M`，最终保留 416 个普通文件。Git 产物、链接、
入口、文档预算和状态检查均通过，P5 完成；真人 Quest D3B/D4/L2 仍是现场边界。

## 6. P5 验收标准

P5 只有同时满足以下条件才算完成：

1. 文档明确以 VR 采集→Mimic 为正式主线，scripted 仅为辅助；
2. README、core、setup 无重复长命令、死链接和过时脚本名；
3. 受 Git 管理的候选文件均有去留依据，已删项没有调用或引用残留；
4. 本机失败/过期输出已按明确清单处理，正式产物和 runtime scene 未损坏；
5. 主线 shell/Python 的关键契约有准确注释，无大量语法式注释或注释废代码；
6. 三个一键入口、`113/113` 基线和已有 D2B/D2C validator 不回归；
7. Git 不包含运行产物，提交粒度清楚，最终工作树干净。

P5 完成后可以交付“代码、脚本、文档和 scripted 演示链路”。真人 Quest 的 D3B/L2 仍单独
标记为现场验收项，不阻塞本轮仓库整理，也不能被写成已完成。

## 7. 给执行 Agent 的约束

先做 C0 清单并给出拟删项，不要一上来删除；随后按 C1→C5 依次执行。保持三个公开入口和
已通过的核心行为，不重跑 100 条、不调参、不引入框架。删除必须有零调用/明确替代证据，
注释只解释契约和非显然逻辑，文档按第 4 节收敛且不新增分叉。每个独立批次完成最小验证后
立即中文提交并推送，最终报告删除项、保留项、回收空间、验证结果、提交号及真人 VR 剩余边界。

## 8. 官方依据

- [Isaac Lab 2.3.2：Teleoperation and Imitation Learning with Isaac Lab Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2：isaaclab_mimic.datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Sim 5.1.0：Physics Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
