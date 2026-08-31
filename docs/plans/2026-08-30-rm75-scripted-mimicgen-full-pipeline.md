# RM75 脚本化 MimicGen 可行性与收敛计划

状态：**R0 已完成，下一步 R1；工程 smoke 已跑通，数据增强有效性未验收**。

最后更新：2026-08-31。

本文件是当前 S5A/S6 的唯一活动计划。旧版详细设计保留在 Git 提交 `8cebb71`，首次执行实现
保留在 `a1419f5`，首次结项记录保留在 `1cda484`；后续不得另建一份并行计划来分散状态。

## 1. 当前结论

当前实现是**有用但用途受限**的：

- 可用作 RM75 抓取任务、Recorder、官方 annotation、官方 DataGenerator 和动作回放的
  集成 smoke baseline；
- 可证明固定/近固定冰壶位姿下，机械臂能够经速度 IK 与 PhysX 接近并夹住把手；
- 不能证明 MimicGen 已产生有意义的对象位姿泛化或可训练的数据增强集；
- 不能把当前 `s5c` 十条生成数据作为“完整 MimicGen 验收”或后续训练集质量证明。

放行结论：

```text
工程链路可执行：GO
标称抓取物理可行：GO
Mimic 数据增强有效：NO-GO
计划全部完成：NO-GO
```

## 2. 已完成内容（压缩记录）

以下事实已有代码、HDF5 和回放报告支撑，后续只保留摘要，不再重复展开旧执行步骤：

1. 正式抓取 success、双指接触、石体位移/倾角、关节限位和 Scout/地面碰撞门禁已接入。
2. 脚本轨迹读取实际把手 pose，经任务空间目标、速度 IK、`env.step()` 和 PhysX 生成；未发现
   episode 内 teleport、离线编造 action/state 或直接伪造生成 HDF5。
3. `s5c` 已产出 source 1+10、annotation 10、官方 DataGenerator 1+10，以及对应逐 demo
   动作回放；host `verify-all --resume` 当前返回成功。
4. RTX 4060 Ti 单环境 state-only 生成未出现 OOM/Xid；当前脚本数据有明确 `scripted`
   provenance，不冒充真人 Quest 数据。

这些完成项只证明基础设施和标称任务闭环，不覆盖下一节的有效性门禁。

## 3. 2026-08-31 真实性审计

| 审计项 | 实际证据 | 当前判定 |
| --- | --- | --- |
| 源数据覆盖 | 10 条 source 的 X 全为 `-10 mm`、yaw 全为 `0°`，只覆盖 Y `-9~+5 mm` | 仅保守一维子包络 |
| 生成对象分布 | 10 条 generated 全为 `(-10 mm,-7.5 mm,0°)` | 无生成场景多样性 |
| 生成轨迹多样性 | 10 条 generated action 只有 3 个唯一 SHA256，存在完全重复组 | 不可作为有效十条增强 |
| Mimic 变换证明 | validator 只检查相对标称位姿非零，不比较被选 source 与 target | 非恒等对象变换未证明 |
| 噪声与鲁棒性 | generation 显式把 `action_noise` 和 interpolation noise 设为 0 | 只属于确定性 smoke |
| 控制器一致性 | VR 跟踪误差约 `0.0055~0.018 rad`，脚本 profile 放宽为七轴 `2 rad` | 需标准 profile 对照 |
| 抓取标定 | 默认姿态偏移硬编码为 `(0.5,0,0) rad`，没有候选搜索 3/3 记录 | 自动标定条目未完成 |
| 相机交叉验收 | `global.png` 是 `scene` RGB 的再次保存，文件哈希完全相同 | 独立全局视角未完成 |
| host validator | 上述条件下仍能通过 `verify-all --resume` | validator 只能证明结构 smoke |

因此，旧版 P2、P4、P6、P7 的完整放行条件没有真正满足；旧版 P3/P5 与回放物理门禁可保留
为已完成。当前结果不是数据造假，但存在明显的验收分布收窄和验证器漏检。

## 4. 本地视频复核

2026-08-31 已从同一 HDF5 动作回放链生成两段本地 H.264 视频：

- `outputs/videos/rm75_mimic/source_demo_0_scene_h264.mp4`：119 帧，720×640，10 FPS，
  11.9 s；回放 formal success，状态/速度最大误差 `0.0/0.0`；
- `outputs/videos/rm75_mimic/generated_demo_0_scene_h264.mp4`：118 帧，720×640，10 FPS，
  11.8 s；回放 formal success，状态/速度最大误差 `0.0/0.0`。

抽帧实际查看结论：两段视频均显示 RM75 从预抓取位姿下降并夹住黄色把手，未看到明显推石、
抬石或穿模；这支持“标称抓取可行”。两段运动几乎相同，也直观支持“当前 Mimic 数据缺少
有效增强”的审计结论。视频属于 `outputs/` 可再生产物，不进入 Git。

视频证据模式只把原本唯一的 60 Hz simulation step 同拍设为 `render=True`，不插入额外物理
step；两次视频回放仍由逐步状态误差门禁验证为 `0.0/0.0`。

## 5. 下一阶段工作包

按 R0→R5 顺序执行。每完成一个工作包，立即更新本文件的状态、证据和下一步，再形成独立
提交；不得等到整个阶段结束后一次性补文档。

### R0：冻结 smoke 基线并修正文档口径

目标：把 `s5c` 固定为诊断基线，阻止它继续被描述为完整增强集。

执行：

- 保留现有 `s5c` outputs，不删除诊断产物；
- 所有核心文档统一使用“工程 smoke 通过、增强有效性未通过”；
- 记录本次两个视频和审计量化结果；
- 后续正式产物使用新 tag，不覆盖 `s5c`。

验收：核心记忆、计划、官方 Mimic 路线和运行日志不再互相矛盾。

状态：**已完成**。证据为本次计划/核心文档口径修正、审计日志和两段本地视频；下一步 R1。

### R1：先修验收器，禁止再次用窄条件自证

状态：**未开始（唯一下一工作包）**。

目标：在重新生成数据前，让 validator 能识别当前已知漏洞。

执行：

1. generation manifest 记录每条 selected source demo、source object pose、target object pose
   和完整 `T_source_object_to_target_object`；不能用字符串声明代替运行证据。
2. 每条正式生成 demo 相对所选 source 至少满足 `XY >= 2 mm` 或 `|yaw| >= 1°`，且仍在源
   覆盖包络内。
3. 十条正式集至少有 5 个不同 target object pose、至少选中 3 个不同 source demo；不得有
   任一完全相同 action payload 出现超过 2 次。
4. validator 检查 scene/global 的相机 prim、外参和像素哈希；同 prim、同外参或相同字节
   直接失败。
5. 把 deterministic smoke 与 robustness acceptance 分成不同 stage；关闭噪声只能通过
   smoke，不能通过最终验收。

验收：当前 `s5c` 必须在“增强有效性”stage 下按预期失败，同时继续通过结构 smoke stage。

### R2：补齐抓取与控制器可行性

状态：**未开始，等待 R1**。

目标：证明成功不是只依赖手工姿态和 `2 rad` 跟踪放宽。

执行：

1. 实现并记录小范围抓取位姿候选搜索；冻结候选必须固定 seed 连续 3/3 物理成功。
2. 记录无接触、单指和双指力分布，重新确认 `0.5 N` 阈值，而不是只保留工程初值。
3. 在相同对象位姿和动作目标下做标准 VR profile 与 scripted `2 rad` profile 对照；记录
   成功率、关节误差、接触力和失败原因。
4. 若标准 profile 不能执行脚本轨迹，把 scripted controller 明确定义为独立数据生成配置，
   不再宣称与 VR controller 等价。

验收：标定证据、阈值证据和 profile 对照均进入运行日志；任何失败不得通过放宽 success
条件处理。

### R3：冻结测试分布后再生成

状态：**未开始，等待 R1/R2**。

目标：消除“看到失败后删除测试点”的自由度。

执行：

- 在运行前冻结至少 9 个 holdout reset，覆盖 X 正/零/负、Y 正/零/负和 yaw `-3°/0/+3°`；
- 逐点报告成功/失败，不允许失败后替换样本；总体至少 8/9 成功，且正 Y、正 yaw、负 yaw
  各至少有一个成功点；
- 正式 source 仍只接受真实 PhysX 成功 episode，但 manifest 同时保留全部尝试和失败分类；
- 正式 Mimic-ten 不传 `--fixed-reset-index 0`，至少覆盖 5 个 target pose；
- robustness stage 使用任务默认 `action_noise=0.01`，如需改值必须先写计划再运行。

验收：新的 source 与 generated 数据满足 R1 diversity gate，并全部从 reset 动作回放通过正式
success、状态误差 `<=0.01`、速度误差 `<=0.02`。

### R4：独立视觉证据与两类视频

状态：**未开始；现有两段 scene 视频只作为标称 smoke 证据**。

目标：用连续画面证明接近、闭合、稳定保持，而不是只看末帧和数字。

执行：

- 增加真正独立的 global camera prim，保留现有 scene 与 wrist；
- source-one 和 generated-one 各生成 scene + wrist 视频，global 至少生成完整短视频或
  接近/闭合/保持三阶段帧；
- 实际观看画面，确认双指围绕把手、没有夹壶体、没有悬空、穿模、推石或抬石；
- 视频报告写入帧数、分辨率、FPS、对应 demo、回放 success 和状态误差。

验收：三相机具有不同 prim/合理外参；scene/global 不同字节；画面和物理指标一致。

### R5：代码整理、文档收敛和最终验收

状态：**未开始，等待 R1～R4**。

目标：在真实性门禁通过后整理代码，避免先搬文件再掩盖行为变化。

执行顺序：

1. 盘点 source/annotate/generate/replay/merge/validate 脚本职责和重复逻辑；
2. 把 reset profile、manifest schema、相机规格和 HDF5 group 合并规则收敛到单一模块；
3. 保留稳定 shell 入口兼容层，再按职责整理 `scripts/`，不一次性重写算法；
4. 为 transform、diversity、相机独立性、噪声 stage、拒绝覆盖和 merge 增加 host 单测；
5. 更新 `PROJECT_SETUP.md`、核心文档、问题日志、运行日志和记忆路由；
6. 用新 tag 从干净工作树执行 source→annotation→generation→replay→video→verify 全链。

最终完成定义：R1～R4 全部通过、新十条生成集有可量化多样性、两类视频实际查看通过、
全部回放成功、文档一致、最新提交已推送且工作树干净。只有到此才能把本计划重新标记完成。

## 6. 持续更新规则

每次独立功能结束后必须在本文件顶部更新“最后更新”和总状态，并按以下格式写回对应工作包：

```text
状态：未开始 / 进行中 / 已完成 / 阻塞
证据：提交、命令、产物、核心指标
剩余：尚未满足的验收条件
下一步：唯一下一动作
```

已完成工作包压缩为 1～3 行结论和证据入口；失败和试验过程下沉到 `docs/problem_log.md` 与
`docs/run_log.md`，不让本计划重新膨胀成流水账。任何人不得只修改 `kernel.md` 或运行日志而
不更新本计划状态。

## 7. 官方版本依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html)
- [Isaac Sim 5.1.0 Camera Sensors](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/sensors/isaacsim_sensors_camera.html)
- [Isaac Sim 5.1.0 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
