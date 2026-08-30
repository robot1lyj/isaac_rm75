# RM75 脚本化源示教与 MimicGen 全流程执行计划

状态：已完成（S5A 脚本化兜底，2026-08-30）；真人 Quest 复验和双 RGB/并行扩展仍按边界
保留为后续工作。

日期：2026-08-30。

基线：`main` 的 `69cf714`，本机 `/storage1t/isaac_sim`，RTX 4060 Ti 8 GB，镜像
`fasim-isaac:5.1.0-rm75-lab232`。

## 1. 执行目标

在操作者暂时不能进行 Quest 真人复验的情况下，使用仿真内实际冰壶把手位姿构造脚本化源
示教，完成以下可复现闭环：

```text
读取把手位姿
  → 构造把手坐标系下的抓取轨迹
  → 现有速度 IK 驱动 PhysX
  → RecorderManager 记录源示教
  → 确定性回放
  → Isaac Lab 官方 annotate_demos
  → Isaac Lab 官方 Mimic DataGenerator
  → 生成数据逐条回放和物理验收
```

本计划称为 `S5A`。它是当前无法开展真人 S5 时的脚本化兜底路线，不得把脚本数据描述成
真人数据，也不永久取消以后对 Quest 跟手、A/B 和真实 VR 示教的复验。

本计划的“完整 MimicGen 全流程”截止于生成 HDF5、逐条回放、物理成功率和显存报告；不包含
Robomimic/BC 训练、双 RGB 数据扩展或规模化并行生成。

## 2. 冻结决策

1. “用正向运动学生成轨迹”修正为“读取对象位姿并生成任务空间轨迹，由现有速度 IK 执行，
   FK/环境观测只用于闭环反馈和验收”。FK 不能从目标末端位姿反求关节运动。
2. 所有示教必须真实调用同步 `env.step(action)`，由 PhysX 产生关节、接触和石体状态；不得
   离线拼动作、直接写关节状态或伪造 HDF5。
3. 第一阶段任务仍是“接近、闭合、稳定夹住把手”，不推动、不抬起冰壶；水平推石不是本轮
   S5A/S6 的成功条件。
4. action 固定为 `base_footprint` 下 7D relative pose + gripper，action/physics 均为 60 Hz，
   `decimation=1`。
5. 原始、标注和生成数据均先做 state-only、单环境；只有完整回放通过后才讨论 RGB、大范围
   随机化或并行环境。
6. VR 数据的成功仍由右 A 确认；脚本数据只能由正式物理 success term 确认。两类数据必须
   记录不同 provenance，禁止混称。标准 HDF5 attrs 保持官方兼容，来源至少在按 demo key
   索引的 manifest 中记录；只有官方 handler 能无损保留时才增加额外 attrs。
7. 脚本化源示教的录制从 reset/settle 后、任何运动之前开始，避免未记录的 stateful IK 状态；
   同时继续保存 `initial_controller_state`。
8. 生成时只在源示教覆盖范围内做对象变换，不对工作空间进行外推。

## 3. 当前可复用基础与已知缺口

### 3.1 已有基础

- 环境 ID：`Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0`。
- `ManagerBasedRLMimicEnv` 的六个接口已经实现：EEF pose、target/action 双向转换、gripper
  action、对象 pose 和 subtask signals。
- v003 场景、固定 Scout、RM75、OmniPicker、冰壶及双指 ContactSensor 已接入 manager。
- 速度 IK 已通过静止、下行、35 s 持位和固定 VRP1 前 50 s 回放门禁。
- RecorderManager 已通过 ROS A 导出、ROS B 丢弃、HDF5 flush/reopen 和 9 步移动回放。
- 当前 Mimic 配置为单 EEF、单对象、单最终技能段，`selection_strategy` 为
  `nearest_neighbor_object`。

### 3.2 执行前必须补齐

1. `TerminationsCfg` 目前没有名为 `success` 的正式 termination；Isaac Lab 2.3.2 官方
   annotator/generator 会读取该 term，缺失时不能进入官方流程。
2. 抓持质量逻辑中的 `base_collision` 和 `ground_collision` 仍为零值 fail-open，不能据此
   自动确认成功。
3. `contact_force_threshold_n=0.5` 仍是工程初值，需要通过无接触噪声和真实双指接触自动
   标定，不得凭空降低阈值。
4. 仓库尚无脚本化抓取轨迹生成器、官方标注/生成的自定义任务注册入口和统一流水线入口。
5. 官方脚本只自动导入内置任务；执行 Agent 必须先验证当前 PYTHONPATH/extension 是否能
   注册 RM75 task。若不能，只增加最薄 bootstrap，不复制或改写 Mimic 算法。

## 4. 禁止事项

执行 Agent 不得使用以下手段换取“通过”：

- 直接构造动作数组并写 HDF5，而不执行 `env.step()`；
- episode 中 teleport 机械臂、夹爪或冰壶；
- 把冰壶设成 kinematic、关闭碰撞、删除正常 collider；
- 直接写 `success=true`，而物理 success term 未连续成立；
- 用更高 stiffness/damping 掩盖控制、接触或轨迹错误；
- 只验证 HDF5 schema，不回放动作；
- 只看 Prim、位姿或接触数字，不查看首条源示教和首条 Mimic 生成示教的真实渲染像素；
- 为追求吞吐提前启用多环境、双 RGB 或另一台机器；
- 修改官方 Isaac Lab 安装树或重新构建 Isaac Sim 基础镜像；
- 提交 `outputs/`、数据集、截图、cache 或其他可再生产物。

## 5. 预期交付物

文件名允许执行 Agent 按仓库风格微调，但职责不得合并得不可测试：

- `source/rm75_curling_mimic/.../scripted_grasp.py`：框架内轨迹状态机、把手相对抓取变换和
  轨迹参数；
- `scripts/generate_rm75_scripted_sources.py`：启动仿真、标定、录制一条或十条源示教；
- 对应 `.sh`：以默认镜像、本机 GPU、只读项目挂载和独立可写 outputs/cache 运行；
- `scripts/annotate_rm75_mimic.py` 或最薄官方入口包装：注册自定义 task 后调用官方标注逻辑；
- `scripts/generate_rm75_mimic_dataset.py` 或最薄官方入口包装：调用官方 generation API；
- `scripts/validate_rm75_mimic_pipeline.py`：统一检查 raw/annotated/generated 数据与 manifest；
- `scripts/run_rm75_mimicgen_pipeline.sh`：可按 stage 执行和恢复的总入口；
- 与纯数学、轨迹状态机、provenance、success/collision gate 和数据验证对应的针对性测试；
- `outputs/datasets/` 下的 raw、annotated、generated HDF5 与 JSON manifest；
- `outputs/screenshots/` 下首条源示教、首条生成示教的场景、腕部和全局交叉视角；
- `docs/run_log.md` 中最终成功率、回放误差、显存和耗时证据。

建议输出名称：

```text
outputs/datasets/rm75_scripted_source_raw.hdf5
outputs/datasets/rm75_scripted_source_annotated.hdf5
outputs/datasets/rm75_mimic_generated_one.hdf5
outputs/datasets/rm75_mimic_generated_small.hdf5
outputs/datasets/rm75_mimic_pipeline_manifest.json
```

流水线不得静默覆盖已有数据；默认使用新文件，或要求显式 `--resume`/`--output-file`。

## 6. 分阶段执行计划

### P0：恢复、版本和基线门禁

执行：

1. 按 `AGENTS.md` 恢复：核对 `pwd`、Git 根、状态、最近五个提交、核心记忆和
   `ros2_mimicgen` mode。
2. 核对 Isaac Sim 5.1.0、Isaac Lab 2.3.2、当前派生镜像和 v003 runtime layer。
3. 运行现有 Mimic/VR validator 和与 manager、Recorder 直接相关的测试。
4. 确认工作树干净；若有用户改动，保护并避开，不得混入本计划提交。

放行：现有 `69cf714` 基线可复现，镜像和 task 可加载，Recorder 回放门禁仍通过。

### P1：正式 success 与禁止碰撞门禁

执行：

1. 为 Mimic 环境增加名为 `success` 的正式 `DoneTerm`，复用与
   `obs_buf["subtask_terms"]["grasp_handle"]` 一致的物理条件。
2. 保证 success term 与 subtask signal 每个 action step 只推进一次或严格同拍；增加测试
   排除第 9/10/11 步错位和 reset 后计数残留。
3. 接入真实禁止碰撞信号。至少区分：
   - 机械臂/夹爪与地面碰撞；
   - 机械臂/夹爪与 Scout 底盘的非预期碰撞；
   - 允许的双指与冰壶接触。
4. 不得把 Scout 自身固定在地面上的正常关系算作机器人撞地；必须用明确 prim/filter 契约。
5. 采集/人工 VR runtime 显式关闭自动 `success` termination，保持只有 B reset、A finalize
   的原语义。脚本源示教入口也必须提取并手动评估 success、关闭其自动 reset，避免成功帧
   尚未导出就被环境清场；官方 annotator/generator 继续按其标准流程提取 success term。
6. 在未接触、单指接触和双指接触条件下记录力值。阈值必须高于无接触噪声上界并低于成功
   双指接触的保守下界；选择过程写入运行日志。

放行：

- 官方配置能找到 `terminations.success`；
- 连续 10 步才成功，任何条件中断立即清零；
- base/ground 信号不再以常量 false fail-open；
- reset 后 tracker 清零；
- VR runtime 的 A/B/无时限持位语义不回归。

### P2：脚本化抓取原语和自动标定

轨迹生成器必须直接读取环境中的实际把手 pose，并构造
`T_base_eef_target = T_base_handle × T_handle_eef_grasp`。实际关节运动仍由现有
`target_eef_pose_to_action()`、速度 IK 和 PhysX 完成。

每次候选尝试按以下状态机执行：

```text
RESET/SETTLE
  → OPEN_HOLD
  → MOVE_TO_PREGRASP
  → APPROACH_HANDLE
  → CLOSE_GRIPPER
  → STABLE_HOLD
  → SUCCESS 或 DISCARD
```

约束：

- 录制从 settle 后、第一步运动之前开始；
- pre-grasp 位于把手上方的无碰撞位置，优先沿世界/把手 `+Z` 低速下探；
- 相邻目标平移不超过 `2.5 mm/step`，旋转不超过 `0.02 rad/step`；
- 闭合期间末端目标保持不动，至少等待 30 步；
- 成功后继续保留足够的稳定 hold step，不推动或抬起冰壶；
- target、action、关节、Jacobian、接触和石体状态必须 finite；
- 出现关节软限位、禁止碰撞、石体异常移动/倾斜或非 success termination，立即 discard。

抓取变换不得凭单个猜测固化。先在固定石体位姿上对小范围 EEF 偏移和姿态候选做由粗到细
搜索；候选必须在相同 seed 下连续 3 次通过物理 success 才能冻结为默认抓取变换。搜索
结果、失败原因和最终 `T_handle_eef_grasp` 写入唯一技术归属文档。

放行：固定场景连续 3/3 抓取成功；双指真实接触、无禁止碰撞、无穿模或异常石体运动。

### P3：一条真实源示教门禁

执行：

1. 使用冻结抓取变换生成并录制一条完整 raw episode。
2. manifest 中该 demo 的 provenance 至少包含 `source_kind=scripted`、seed、脚本版本和
   轨迹参数；不得使用 `source_kind=human`。
3. 导出后 flush、关闭文件并重开验证。
4. 用当前确定性回放入口重放完整动作和状态。
5. 在抓取接触和稳定保持时保存场景相机、腕部相机和全局视角截图，并由执行 Agent 实际
   查看像素，确认夹爪、把手、冰壶和任务区域关系正确。

放行：

- raw HDF5 只有一个成功 demo，字段长度与 `num_samples` 一致；
- action shape 为 `(T, 7)`，所有逐步数据 finite；
- success term 连续成立至少 10 步；
- 回放完成同样的物理成功，并达到状态误差 `<=0.01`、速度误差 `<=0.02`；
- 三个视角的真实像素均通过交叉检查。

一条示教不能回放时，禁止生成剩余九条或启动 annotator。

### P4：十条脚本化源示教

第一条通过后，在 reset 边界引入保守的小范围变化：

- 冰壶 X：默认位姿附近 `±10 mm`；
- 冰壶 Y：默认位姿附近 `±15 mm`；
- 冰壶 yaw：`±5°`；
- 不随机化 Z、高度、roll 或 pitch；
- pre-grasp/approach 偏移可变化 `±5 mm`；
- 接近姿态变化不超过 `±3°`；
- 轨迹速度和 close/hold 时长可小幅变化，但仍保持 60 Hz 同步语义。

对象变换只允许发生在 reset/init state，episode 内不得 teleport。使用固定 seed 列表，使十条
示教可完全复现。先覆盖边界和中心，再补中间值；不得只复制同一条动作十次。

放行：

- 单一 raw HDF5 中至少有 10 条 `success=true` 的 episode，manifest 中对应来源全部为
  `source_kind=scripted`；
- 10 条均使用真实 PhysX 执行并逐条确定性回放；
- 每条均重新满足 P1 物理门禁；
- 10 条成功最多允许 30 次总尝试，超过即停止并定位失败类型；
- manifest 记录每条 seed、对象初始 pose、抓取参数、步数和回放误差。

### P5：Isaac Lab 官方标注闭环

优先直接使用 Isaac Lab 2.3.2 的
`scripts/imitation_learning/isaaclab_mimic/annotate_demos.py --auto`。若自定义环境没有被官方
CLI 自动注册，建立最薄项目包装入口：先按 AppLauncher 正确顺序启动，再导入
`rm75_curling_mimic.tasks`，然后调用官方数据集、Recorder 和标注 API。不得复制整套官方
脚本或自行实现另一套标注格式。

单一最终子任务继续保持 `subtask_term_signal=None`；episode 成功结尾就是该段终点，不增加
伪造的尾段或分割信号。

放行：

- annotated HDF5 含与 raw 相同的 10 条成功 demo；
- 每条至少包含 canonical 字段：
  - `obs/datagen_info/eef_pose/rm75`；
  - `obs/datagen_info/object_pose/curling_handle`；
  - `obs/datagen_info/target_eef_pose/rm75`；
- shape、长度和 finite 检查通过；
- 官方 `DataGenInfoPool` 能加载全部 demo 并得到合法的单段边界；
- 标注回放后的任务 success 成立；失败 demo 不进入 annotated 输出。

### P6：一条可视化 Mimic 生成门禁

执行：

1. 使用 annotated 数据和当前 `nearest_neighbor_object(nn_k=3)`、相对对象变换配置。
2. `num_envs=1`、state-only，但保留 GUI/渲染用于第一条目视验收。
3. 生成环境的对象初始 pose 选择在 P4 源示教包络内，并至少有一个非零 XY/yaw 偏移，证明
   实际执行了对象中心变换，而不是原样回放同一 reset。
4. 记录源 demo 选择、对象 transform、插值步数、action noise、成功信号和失败原因。
5. 保存接近、闭合和稳定保持时的真实像素，并用全局视角交叉确认。

放行：

- 输出文件只有一条成功生成 demo；
- 生成轨迹经过 `env.step()`、PhysX 和正式 success term；
- 逐条回放后仍成功，且达到同一状态/速度误差门槛；
- 未发生关节越限、禁止碰撞、石体异常运动或非有限值；
- 实际像素显示夹爪夹在把手上，而不是碰到壶体或悬空误判。

### P7：十条 Mimic 小批生成

执行：

1. 固定 `num_envs=1`、headless、state-only；不要直接采用官方示例的 10/1000 环境规模。
2. `generation_num_trials=10`，`generation_guarantee=true`，失败不进入最终数据集。
3. 对象 reset 只在 P4 的覆盖范围内采样；若边界成功率明显下降，先分析源覆盖和抓取变换，
   不放宽 success 条件。
4. 记录 attempted、success、discard、失败分类、总耗时、每条平均耗时、GPU 峰值和控制周期。
5. 对最终 10 条成功 episode 逐条执行确定性回放和物理 success 复核。

放行：

- `rm75_mimic_generated_small.hdf5` 恰有 10 条成功、可重开 demo；
- 10/10 回放完成并满足 P1/P3 的物理和误差门槛；
- 为得到 10 条成功累计失败不得超过当前 `max_num_failures=25`；
- RTX 4060 Ti 无 OOM/NVRM Xid，报告实际峰值显存；
- 输出 manifest 能从 raw → annotated → generated 追溯版本、seed 和统计。

### P8：统一入口、文档和记忆审计

统一入口至少支持：

```bash
./scripts/run_rm75_mimicgen_pipeline.sh --stage source-one
./scripts/run_rm75_mimicgen_pipeline.sh --stage source-ten
./scripts/run_rm75_mimicgen_pipeline.sh --stage annotate
./scripts/run_rm75_mimicgen_pipeline.sh --stage mimic-one
./scripts/run_rm75_mimicgen_pipeline.sh --stage mimic-ten
./scripts/run_rm75_mimicgen_pipeline.sh --stage verify-all
```

每个 stage 必须失败返回非零、打印唯一成功标志、输出实际文件路径，并能在已有上游产物时
安全恢复。总入口不得用成功退出码掩盖 Isaac 关闭阶段异常。

完成后更新：

- `PROJECT_SETUP.md`：稳定入口、参数、输出和复现实例；
- `docs/core/00_project_plan.md`、`05_mimic_official_pipeline.md`、
  `06_acceptance_sequence.md`：实际阶段状态；
- `docs/cache/kernel.md`：只保留最新热事实和下一步；
- `docs/problem_log.md`：有意义的新故障、根因和防复发；
- `docs/run_log.md`：源示教、标注、生成、回放、像素和显存的真实结果。

## 7. 统一物理与数据验收标准

### 7.1 每条 episode 的物理成功条件

以下条件必须同时连续成立至少 10 个 60 Hz action step：

- `gripper_joint <= 0.10 rad`；
- EEF 到把手中心距离 `<=0.06 m`；
- 左右夹指均超过经 P1 校准的接触力阈值；
- 冰壶相对 initial state 的水平位移 `<=15 mm`；
- 冰壶高度变化 `<=10 mm`；
- 冰壶倾角 `<=5°`；
- 七个臂关节均在 soft limits 内；
- 没有地面、Scout 底盘或其他禁止碰撞；
- 没有 termination、穿模、物理发散或非有限状态。

success 只是布尔结果，执行日志还必须保存各分量的最差值；不得只记录最终 `true`。

### 7.2 HDF5 统一条件

- `data/demo_*` 数量与 manifest 一致；
- attrs 至少包含 `num_samples`、`seed`、`success=true`；
- 脚本源数据在按 demo key 对齐的 manifest 中保留可审计 provenance；
- 所有逐步字段第一维等于 `num_samples`；
- action 为 `(T,7)`，数据 finite；
- initial state、必要的 controller state、states 和 observations 存在；
- raw、annotated、generated 文件均完成关闭后重开验证；
- 每个最终 episode 都执行动作回放，不以 `reset_to(states)` 冒充动作回放。

### 7.3 回放统一条件

- 回放步数等于 `num_samples`；
- 非速度状态最大误差 `<=0.01`；
- 速度状态最大误差 `<=0.02`；
- 回放末段重新满足连续 10 步抓持 success；
- 不因回放工具未恢复 stateful velocity-IK 状态而静默放宽误差；若发生，先修复 reset/初始
  controller state 契约。

## 8. 最小验证集合

每个独立功能只运行与风险直接相关的最小验证：

1. 纯数学/状态机：对应 host 单测；
2. Python/Shell：修改文件的 `py_compile`、`bash -n`；
3. 契约：`validate_rm75_curling_mimic.py` 与受影响的 VR validator；
4. success/contact：单环境真实 Isaac manager 门禁；
5. Recorder：一条 raw HDF5 flush/reopen/replay；
6. annotation：官方 DataGenInfoPool 加载一条，再扩展十条；
7. generation：先一条 GUI/像素，再十条 headless；
8. 提交前：`git diff --check` 和 diff 范围审查。

不要因普通源码修复重复下载依赖、重建基础镜像或运行无关全量构建。

## 9. 停止条件与失败处理

遇到以下任一情况必须停止当前阶段，保留输出和日志，定位后再继续：

- 固定场景候选无法达到连续 3/3 成功；
- success term、subtask signal 和接触事实不一致；
- 禁止碰撞信号无法明确区分允许/禁止接触；
- 一条源示教无法确定性回放；
- annotator 无法提取正式 success 或 canonical datagen info；
- 一条 Mimic 生成示教无法通过像素或物理验收；
- 十条生成累计失败超过 25；
- 出现 OOM、NVRM Xid、CUDA error、控制频率持续异常或非有限状态；
- 需要越过本计划边界，例如修改任务定义、使用另一台机器或改成直接关节轨迹。

失败时不得删除有诊断价值的 `outputs/`；将有意义的根因写入 `docs/problem_log.md`。显存不足
时按单环境 state-only、关闭非必要 viewport、分开生成与像素检查的顺序降载，不更换机器。

## 10. Git 提交与执行纪律

执行 Agent 必须按独立功能提交，不能把整个流水线堆成一个大提交。建议边界：

1. `功能：补齐Mimic抓持成功与禁止碰撞门禁`；
2. `功能：实现冰壶把手脚本化源示教`；
3. `功能：接通Mimic官方标注入口`；
4. `功能：接通Mimic官方数据生成与回放`；
5. `功能：实现Mimic全流程分阶段入口`；
6. 最终运行结果随对应功能或单独形成 `文档：记录Mimic全流程验收结果`。

每个提交前运行对应最小验证和 `git diff --check`，使用固定作者
`linyongjia / 991348580@qq.com`，通过项目自动提交入口提交，随后推送唯一远程
`origin/main`。禁止强推、改写历史或提交生成数据。

## 11. 最终完成定义

只有以下全部成立，执行 Agent 才能宣布本计划完成：

- 正式 success、双指接触和禁止碰撞门禁已接通且真实运行；
- 10 条脚本源示教成功、可重开、可逐条回放；
- 10 条源示教已由 Isaac Lab 2.3.2 官方流程标注并可加载；
- 1 条可视化 Mimic 示教通过真实像素和物理验收；
- 10 条 Mimic 小批示教全部成功并逐条回放；
- attempted/success、失败分类、回放误差、耗时和显存已报告；
- 一键分阶段入口可从干净仓库复现；
- 文档、问题日志、运行日志和核心记忆完成唯一归属写回；
- 最新提交已推送，工作树干净，未提交 `outputs/` 或大文件。

若只完成轨迹脚本、只生成 HDF5、只运行官方 CLI 或只得到一条成功轨迹，都只能报告对应
阶段完成，不能称为“MimicGen 完整全流程已跑通”。

## 12. 官方版本依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 annotate_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/imitation_learning/isaaclab_mimic/annotate_demos.py)
- [Isaac Lab 2.3.2 generate_dataset.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/imitation_learning/isaaclab_mimic/generate_dataset.py)
- [Isaac Lab 2.3.2 replay_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/tools/replay_demos.py)
- [Isaac Sim 5.1.0 Articulation Controller](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html)

## 13. 实际执行结果（2026-08-30）

| 阶段 | 结果 |
| --- | --- |
| P1 | 正式 `success`、双指接触、石体运动/倾角、关节限位和 Scout/地面禁止碰撞门禁真实运行；未用 fail-open 常量。 |
| P2 | 读取实际把手 pose，经把手相对抓取变换、速度 IK 和 PhysX 执行；冻结参数满足 60 Hz、`2.5 mm/step`、`0.02 rad/step`、闭合 30 步和稳定保持。 |
| P3 | source-one `1/1`，714 samples；动作回放和 global/scene/wrist 像素检查通过。 |
| P4 | source-ten `10/10`，总 attempts `10`（门槛 `30`）；每 demo 真实执行并逐条回放，最终状态/速度误差均为 `0.0`。当前采用已物理验证的保守 XY 子包络，未宣称名义 yaw 边界全部通过。 |
| P5 | annotated `10/10`；每条经官方 `ActionStateRecorderManager`/`DataGenInfoPool`，canonical pose 字段均为 `[T,4,4]`，最终 pool 可加载 10 条。 |
| P6 | official DataGenerator `1/1`；使用 `(-10 mm,-7.5 mm,0°)` 非零 reset-only 偏移，独立回放成功，误差 `0.0/0.0`，真实三视角像素通过。 |
| P7 | official DataGenerator `10/10`，attempts/successes/failures=`10/10/0`；最终 7155 samples，10/10 独立物理回放成功，误差均 `0.0/0.0`。 |
| P8 | 分阶段入口、resume/拒绝覆盖、host validator、问题/运行日志、核心记忆和稳定命令已写回；最终 `verify-all --resume` 通过。 |

本轮因该场景的进程内 PhysX 接触历史，P4/P5/P7 的十条数据均使用独立 Isaac Sim 进程，
再由 host 侧只复制已验证 HDF5 group 合并；这不改变官方 annotator/DataGenerator 的算法或
动作执行链。官方实现依据仍为 [Isaac Lab 2.3.2 Mimic teleoperation/imitation](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)、
[Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)、
[annotate_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/imitation_learning/isaaclab_mimic/annotate_demos.py)、
[generate_dataset.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/imitation_learning/isaaclab_mimic/generate_dataset.py)
和 [replay_demos.py](https://github.com/isaac-sim/IsaacLab/blob/v2.3.2/scripts/tools/replay_demos.py)。
