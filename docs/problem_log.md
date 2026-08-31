# 当前问题与防复发

本文只保留会影响 4060 Ti VR 采集和后续 Mimic 的问题。旧环境事故由 Git 历史追溯。

## P5-20260831-01 清理 allowlist 首次遗漏 D2B pixel gate（已修复）

- 症状：C1 移动旧截图后，D2B `verify-all --resume` 报告缺少
  `pipeline_generated_one_replay_d2b` 的 global pixel evidence。
- 根因：初始 outputs allowlist 只保留了 D2C/v003 像素证据，未从 validator 的 manifest 路径
  反查 D2B generated-one 的三张 global/scene/wrist 截图。
- 处理：未重跑数据；从本次专用 trash 恢复该目录，随后 D2B `verify-all` 和 D2C `verify-batch`
  均通过。最终保留 D2B pixel gate，并在 C5 销毁其余 trash。
- 另：旧 root-owned build/log 目录不能由宿主用户直接 rename，使用现成 BuildKit 容器对已
  核对的精确路径移动/清理；没有改权限、代码或运行参数。

## MIMIC-20260831-09 P0 demo_83 视频 replay 三次 formal physical failure（已按 fallback 收敛）

- 状态：已按授权关闭 P0；`demo_83` 不再调查，D2C batch validator 已通过并进入 P1。
- 事实：已有 `pipeline_generated_100_d2c.hdf5` 为 100 条成功、191 次尝试、91 次失败、100
  个不同 target XY；固定抽样 replay 为 `9/10`。`demo_77.mp4` 和 `demo_83.mp4` 均保留，后者
  为中断留下的 `11.9 s` incomplete MP4，未被覆盖。
- 复现：对同一 `demo_83` 只补 replay JSON，使用
  `--replay-from-reset --preserve-reset-object-state --reencode-targets --physical-success-only`
  连续执行 3 次，均返回 `formal physical success=false`；末段 instantaneous history 出现
  单步 false，虽然最终接触/把手区域信号恢复，tracker 未形成合格连续成功。结果脚本在无
  `--record-failure` 时 abort，因此 JSON 不落盘。
- 影响：原 selection `[77,83]` 的 `verify-batch` 正确失败于
  `pipeline_generated_100_d2c_video_reports/demo_83.json` 缺失；不能手工补 JSON、修改 success
  或把失败报告当视频通过。
- 处理：按授权改用已有 formal physical replay 成功且与 `demo_77` 距离最大的 `demo_69`，按
  原参数生成 `119` 帧、`11.9 s`、`10 FPS` 视频；selection provenance 已更新为 `[77,69]`，
  明确记录 `demo_83` 三次失败、MP4 保留和 fallback 理由。100 条数据、success、控制器均未改动。
- 结果：`verify-batch` 返回 `RM75_MIMIC_BATCH_VALIDATE_OK`，100/100 生成成功、抽样 9/10，
  视频 `demo_77`/`demo_69` 分别为 `124/119` 帧；两段 global scene 视频抽帧可见机械臂、夹爪、
  黄色把手和任务区域。P0 关闭，继续 P1。

## VR-20260831-02 VR production reset、Recorder target 与下游 provenance 未闭合

- 状态：P1/P2 已修复并通过自动门禁；仍不能宣称真人 Quest source 或 L2 已完成。
- reset：VR 和 scripted source 继续共用 `reset_curling_stone_pose()`；VR `reachable_xy` 现在
  强制读取完成的 D2A production manifest，并从冻结的 `source_anchor_offsets` 使用相同 9 个
  anchors，不再回落到 D1 小网格。reset manifest 保存 manifest/region/profile provenance。
- Recorder：公共 recorder 的第五个 `target_eef_pose` term 已接入 VR runtime；runtime 检查 5
  terms，并在每个录制 `env.step` 前写入绝对 target。固定 A/B 门禁已验证 9 个 target samples、
  HDF5 重开和 B 丢弃不增 demo。
- 下游根因已处理：live runtime 在成功 export 后生成 `vr_teleop_source` manifest，写入成功
  demo→reset sample/offset/seed/HDF5 映射；annotation、merge、generation、replay 和 validator
  不再硬编码 `scripted`，而是严格传播 `source_kind`。
- synthetic Recorder 仍明确输出 `runtime_reset_gate`，主机验证拒绝它进入 source pipeline；没有
  真实 Quest 数据时只做 schema/拒绝边界测试，不用 synthetic/scripted 冒充 `vr_teleop`。

## MIMIC-20260831-08 D2C 第二段视频报告在收尾时中断

- 状态：待收尾；100 条生成和 10 条抽样回放有效，不重跑整批。
- 事实：100 条成功来自 191 次尝试，100 个 target XY 均不同；固定抽样 physical replay 为
  `9/10`。`demo_77/demo_83` 两段 global scene MP4 已存在且像素可见，只有
  `pipeline_generated_100_d2c_video_reports/demo_83.json` 缺失。
- 影响：host batch validator 正确报 missing replay result，D2C 尚不能标为完成。
- 处理：保留 incomplete MP4，只重跑 demo_83 视频回放并执行既有 `verify-batch`；不为一次
  中断增加恢复框架，不改 success，不重跑 100 条。

## MIMIC-20260831-01 D2B 生成回放 reset 选择与像素门禁

- 状态：已修复并通过 D2B；残留的渲染器问题不影响 state-only 批量，D2C 通过专用视频门禁处理。
- 症状：对合并的十条 generated HDF5 使用 `--demo-name demo_N` 单独回放时，旧实现按筛选后
  列表的局部 `index=0` 取 reset offset；`demo_1` 可能误用 `demo_0` 的物体位置，`demo_2`
  曾因此在正式 physical success 末端失败。
- 根因与修复：回放器改为按 manifest 中的 episode name 建立 `demo_N → reset_offset` 映射；
  重新按正确 target 位置回放后 generated `10/10` formal success。旧报告保留在
  `outputs/datasets/rm75_mimic/pipeline_generated_ten_d2b_parts_replay/` 的
  `*.stale-before-reset-map.json`，未作为验收输入。
- 另一个现象：generated replay 的 canonical target 经 stateful IK/contact dynamics 后不保证与
  录制的 states 逐元素一致，但可保持正式抓取 success。新增的 `physical_success_only` 只对
  generated replay 显式开放，仍要求从 reset、保留 reset object state、重编码 canonical targets
  和 formal success；source replay 仍严格比较 state/velocity。
- 在批量 generated-ten replay 的结束像素采集上，Isaac Sim 5.1 Replicator 偶发报告
  `datawindow_overscan_* is None`。因此 D2B 的 generated-one 负责 scene/global/wrist 像素门禁，
  generated-ten 只做逐 demo physical replay；D2C 按计划用两个独立 target 视频完成视觉门禁，
  不把失败的渲染读取伪装成有效像素。

## MIMIC-20260831-06 D2A 冻结器错误使用中心锚点前置门禁

- 状态：已修复；50 个物理点有效，D2A-F 已从现有 manifest 完成冻结重算。
- 症状：`±30 mm` 5×5 扫描 formal success 为 `14/25`、中心 3×3 为 `5/9`；缩小到 `±15 mm`
  后为 `15/25`、中心 3×3 为 `6/9`。冻结器据此直接拒绝，但活动计划要求选择包含默认位置、
  成功率至少 8/9 的最大连续网格矩形，而不是要求固定中心 3×3 先通过。
- 证据：`outputs/datasets/rm75_mimic/d2a_reset_scan.json` 保留 50 个点的请求/实际 pose、
  settle 后把手 pose、contact、formal success、失败原因和运行时长；两轮均为独立 Isaac Sim
  进程、同一 v003 场景和同一 success 条件。独立枚举半包络得到
  `Δx=[-15,+15] mm、Δy=[-15,0] mm`，区域内连续网格 `14/15`、source anchors `9/9`。
- 根因：`freeze_production_region()` 在枚举矩形之前调用 `central_anchor_offsets()` 并以其
  `8/9` 作为全局前置条件，偏离提交 `36ffad0` 已冻结的最大矩形规则。
- 处理：D2A-F 删除中心前置门禁，按区域内全部已测点成功率选最大连续矩形，并确定性选择覆盖
  bounds 的 3×3 source anchors；用现有 JSON 重算，未改 success/轨迹/接触阈值，也未重跑 50 点。
  正式 manifest 已选中 `shrunk_half` 的 `[-15,+15]×[-15,0] mm` 区域（`14/15`、anchors
  `9/9`），D2B 解除该冻结器阻塞。

## MIMIC-20260831-07 D2A 扫描收尾重试列表未终止

- 状态：已修复；不影响物理点结果，但中断了第一次半包络清单的主机侧收尾。
- 根因：`for` 循环在 full 冻结失败后追加半包络 profile；半包络冻结再次失败时没有停止条件，
  导致同一 profile 被无限追加并反复打印冻结拒绝。
- 修复：失败 profile 为 `shrunk_half` 时终止，resume 时跳过 `artifact_exists` 的非完成记录；
  首次半包络目录保留为 `shrunk_half.first_attempt/`，随后用同 seed 完成规范的 25 点清单。

## MIMIC-20260831-04 D1 reset 审计过严且旧综合门禁混入位置响应

- 状态：D1 已修复；旧 legacy 综合门禁仍单独保留，不作为 D1 reset-only 证据。
- 症状：可达位置切换时旧 audit 把每次 handle pose 当作固定值比较；同一机器人 reset 的数值
  变化约 `0.0175 mm/0.000205 rad` 也会触发原 `10 µm/0.0005 rad` 级别阈值。旧综合分支还会
  在 reset 门禁前执行下行响应检查，曾以 `11.873 mm < 20 mm` 失败，掩盖 reset 本身是否通过。
- 根因：reset audit 没有区分“机器人回到参考状态”和“本次 stone 请求是否落地”，也没有把
  reset-only 机制门禁与历史下行性能门禁分开。
- 修复：新增无 Isaac 依赖的 `ResetProfile/ResetSampler`，runtime 在 `env.reset()` 前安装
  sample，settle 后比较 requested→actual stone root 并记录当前 handle pose；机器人参考阈值改
  为 `1 mm/0.002 rad`，D1 另提供 `RM75_RESET_ONLY=1`。fixed compatibility 与 reachable_xy
  9 点均保留，未修改 success 条件或控制器。
- 防复发：每个 reset 必须记录 index、seed、请求/实际 pose、结果；D2 扫描继续使用 reset-only
  分支，并把 legacy 下行响应作为独立回归，不能用它替代 25 点抓取结果。

## MIMIC-20260831-03 `s5c` 有效性门禁被窄分布和弱 validator 绕过

- 状态：未解决；`s5c` 已降级并冻结为 smoke/诊断基线。
- 症状：`verify-all` 报告 source/annotation/generation/replay 全通过，但十条 generated 使用
  同一个 `(-10 mm,-7.5 mm,0°)` reset，action 只有 3 个唯一 payload；`global.png` 与 scene
  字节完全相同，仍被 validator 当成独立视觉证据。
- 根因：pipeline 的十条生成逐进程固定 `--fixed-reset-index 0`，并关闭 Mimic action/interpolation
  noise；validator 只检查“相对标称位姿非零”和图片非空，不记录或比较 selected source→target
  transform，不检查 reset/source/action 多样性，也不检查相机 prim/外参/像素独立性。
- 影响：当前结果能证明官方链路和标称抓取可执行，不能证明对象中心迁移、鲁棒性、数据增强
  或训练价值；旧计划的“完整完成”结论无效。
- 防复发：先实现活动计划 R1 validator，再冻结 holdout 后生成；正式门禁至少要求 5 个 target
  pose、3 个 selected source、实际非恒等 transform、无大组重复 action，以及独立 global/
  scene/wrist 证据。当前 `s5c` 应在有效性 stage 下按预期失败。

## MIMIC-20260830-01 多 demo 共用 Kit 的 PhysX 接触历史污染

- 状态：已修复；最终入口已固化为逐 demo 独立进程。
- 症状：官方 DataGenerator 在同一单环境 Kit 进程内连续生成 10 条并报告 `10/10` 成功，
  但把合并文件的 demo 在同一进程或某些跨历史场景中回放时，后续 demo 会出现接触后的
  状态漂移；这不能用 HDF5 schema 通过代替物理回放。
- 根因：本 RM75/把手接触场景的 PhysX 接触历史是进程局部状态，跨 demo reset 不足以清除
  所有历史影响；同一问题也会影响官方 annotator 的连续处理。
- 修复：source、official annotation、Mimic generation 和 replay 均按 demo 启动独立 Isaac
  Sim 进程；每个产物先由对应官方/物理门禁验证，再由 host 工具只复制已经存在的 `demo_0`
  HDF5 group 并重算 `data.total`。合并器不生成或修改 action/state/datagen 数组。
- 防复发：`run_rm75_mimicgen_pipeline.sh` 的 ten stages 不得改回单 Kit 多 demo；
  `isolated_process_per_demo=true` 必须写入 manifest/replay report，validator 必须逐 demo
  检查 canonical fields、formal success 和状态/速度误差。

## MIMIC-20260830-02 P4 reset 包络边界接触不稳定

- 状态：仅对工程 smoke 做了规避；冻结 holdout 下的泛化问题仍未解决。
- 事实：部分 yaw/正负 Y 边界组合在新 Isaac 进程中出现接触历史敏感的抓取失败；未放宽
  success 条件，也未把失败样本写入最终集。
- 处理：冻结并实测通过的 reset-only 样本为 `x=-10 mm`、`y=-7.5,-6,-5,-4,-2.5,-1,0,
  +2.5,-9,+5 mm`、`yaw=0°`；不改变 Z/roll/pitch。十条 source 均首次尝试成功，最终
  manifest 记录每条偏移和 seed。
- 防复发：新增 reset 样本必须在运行前冻结，并逐点报告真实 PhysX source/replay 成败；不能
  看到失败后替换样本，不能只因位于名义包络就当作通过，也不能复制同一动作伪造覆盖。

## CTRL-20260828-01 旧位置步裁剪遮蔽速度 IK 目标轨迹

- 状态：已修复并通过 headless 门禁。
- 症状：速度 IK 静止稳定，但连续 10 步下行只有约 `15 mm`，预测末端速度稳定在
  `0.09 m/s`，低于连续 VR 目标。
- 根因：runtime 在进入 action term 前仍把相对目标裁成 `12 mm`；跟踪误差超过该值后，IK
  看到的目标会随实测 EEF 移动，目标差分不再是手柄轨迹。
- 修复：输入裁剪与既有 `0.08 m/0.30 rad` 移动领先窗口统一；速度 IK 内部继续执行
  `0.35 m/s / 1.2 rad/s` 任务限速、七轴统一限速、soft limit 和地面净空。10 步下行恢复为
  `20.72 mm`，35 s 低位持位通过。
- 防复发：速度 IK 门禁必须通过 `pose_target_action()` 移动锁存目标，不能直接重复旧的相对
  position action；不通过提高 stiffness 或放宽静止阈值掩盖上游目标丢失。

## VR-20260828-01 Quest 遥操作时机械臂抖动

- 状态：同一 Quest 原始轨迹前 50 s 已通过；按操作者决定放弃后 30 s 极端下压，等待
  Quest live 复验。
- 症状：坐标方向、夹爪和 B 可用，但连续遥操作时机械臂存在抖动。
- 证据：90 s 原始 VRP1 的客户端间隔 p95 为 `12 ms`，没有超过 `30 ms` 的客户端缺口；同一
  前 20 s 回放可重复原问题。旧控制在主要下行段的实际/目标增量方向余弦中位数约 `-0.72`，
  只有约 `30.6%` 同向，且腕部 effort 会饱和；不是 Quest 原始位姿自身抖动。
- 根因：单层 6D DLS 将平移和累计手柄旋转同权求解；接近奇异位形时姿态任务压过平移。
  随后的逐关节独立截断又改变了 IK 联合增量方向；只写位置目标还使 implicit PD 的零速度
  目标通过阻尼项持续反向制动。
- 修复：VR 执行使用 60 Hz physics/每 4 步渲染；mapper 平移/旋转均为 1.5 倍且普通帧不做
  EMA；每次 Grip 从实测 EEF 重锚并积分手柄增量，
  目标领先限制为 `0.08 m / 0.30 rad`，不设置固定工作球。IK 平移优先；位置误差大或接近
  奇异时姿态权重降到零；`work_ready` 正则使用同一加权任务 Jacobian 和阻尼伪逆，位置优先
  时利用额外冗余。联合增量保持方向；前 50 s 遥操作验收按肩/肘/腕
  `0.015/0.012/0.008 rad/step` 限制，并加入七轴上限
  `0.55/0.48/0.40/0.40/0.40/0.40/0.40 rad/s` 的速度前馈。PhysX 物理关节速度另限为
  `2.0/2.0/2.5 rad/s`，任务地面净空仅限制 EEF `z>=-0.055 m`，不是工作球。
- 排除项：articulation self-collision 为 false；临时过滤传感器测得 Scout、地面和冰壶对
  link3 的力均为 0，故未把无可见碰撞时的聚合 contact 数字当作本次根因，也未乱删 collider。
- 回归：当前 1.5 倍版按原始 `speed=1.0`、从 reset 后 `work_ready` 完成前 50.17 s 回放；末端
  p95/峰值为 `0.1977/0.3224 m/s`，方向余弦中位数 `0.8747`、同向率 `90.1%`；没有关节
  越限或物理发散。原轨迹单次 Grip 最大位移 `0.783 m`，1.5 倍后约 `1.175 m`，所以不能把
  整段当成可达绝对位姿；增量领先窗口必须保留，不能积累成远端绝对目标。
  `600000/50000` 高增益对照则 47/47 样本饱和且更慢，禁止采用。关闭条件只剩操作者复测
  Quest live。

## PHYS-20260828-01 夹住冰壶把手后无法推动

- 状态：碰撞和可动刚体链已通过回放，等待 Quest 水平推石复验。
- 症状：操作者认为已夹住把手，但继续推动时冰壶没有明显移动，向下阶段同时抖动。
- 已排除：当前 v003 中冰壶 `rigidBodyEnabled=true`、`kinematicEnabled=false`、质量 `19 kg`；
  壶体冰面 static/dynamic friction 均为 `0.0095`，因此不是被固定或地面摩擦参数过大。把手
  Capsule/Cylinder collider 与 narrow3/wide3 实例化碰撞均存在。Isaac Sim 5.1 的
  `solve_articulation_contact_last` 已开启；同轨迹夹指接触峰值 `181.9 N`，无穿透导致的物理
  爆炸。该轨迹只有下压、没有明确水平推行动作，冰壶位移 `0.236 mm`，因此还不能据此验收
  水平推动；需要操作者沿冰面方向做一次单独测试。
- 边界：第一阶段验收仍是抓住并保持，不要求推动；但石体物理上必须可推动，不能把该现象
  当作任务边界忽略。

## VR-20260827-06 多 VR 会话混流导致反弹乱甩，B 后审计退出

- 状态：代码、双客户端和 ROS live 已修复；Quest 需要操作者复测。
- 症状：末端尚未碰冰壶就向下受阻/反弹，随后机械臂乱甩；第二次 B 后 Isaac 退出。
- 证据：事故时 WebSocket 日志从 `sessions=1` 变为 `sessions=2`；两个页面都把独立坐标锚
  写入同一个 mapper。退出堆栈是 B reset 后手柄 pose 相差 `1.38497 mm`，超过旧的
  `1e-5` 审计阈值；内核无 OOM、NVRM Xid 或 CUDA 崩溃。
- 根因：旧、新 Quest 页面可同时作为控制写入者；D-IK 关节目标没有每步安全限幅；面向自动
  门禁的严格 reset 审计错误地用于人工运行并抛异常。
- 修复：最新 WebSocket 会话成为唯一有效控制源，旧会话后续帧直接丢弃；切换会话时清锚并
  要求 Grip release；七轴目标每个 20 Hz 周期限 `0.08 rad` 且夹在 soft limits 内；人工
  reset 审计只告警，自动测试仍严格失败。
- 防复发：双客户端测试必须证明旧会话后发帧不计数；下压 live 必须完成 `0.15 m`、无臂接触、
  持位和重复 B。验证只做与当前风险直接相关的最小集合，不恢复逐文件 SHA 锁定。

## VR-20260827-05 下行受阻、断流自动复位和重连首个 B 丢失

- 状态：已修复并通过 ROS live；Quest 手柄待操作者复测。
- 症状：末端难以下降；停动一段时间自行回 `work_ready`；浏览器/mapper 重连后的第一次 B
  可能无反应。
- 证据：旧 link4 mesh collider 在无可见接触时产生约 `380 N` 接触力，关节 2 达到
  `60 N·m` effort 上限；日志中的自动 reset 与 `VR input timed out` 同时发生；测试进程先用
  `seq=1` 后，重启的 Quest 第一次 B 也发 `seq=1`，被跨会话数值去重。
- 根因：link4 碰撞网格过大/错误；runtime 把 `0.25 s` 输入 stale 当作 TIMEOUT reset；A/B
  latch 错把 uint8 诊断序号当成全局唯一事件 ID。
- 修复：新增 `scenes/rm75_curling_runtime.usda`，以小型 Capsule 替换 link4 collider；手动
  runtime 关闭 `time_out`/掉落 termination，stale 只 PAUSE 并锁存目标；每条 mapper ROS
  A/B 消息都视为一个新按下沿，序号只作诊断。
- 防复发：ROS live 必须请求下降 `0.15 m`、允许误差 `5 mm`，停发 2 s 不 reset 且漂移
  `<2 mm`；随后用相同 `seq=1` 连续两次 B，两次 reset 都必须完成。等待时长不能作为 reset
  条件。

## VR-20260827-04 无 VR 输入时七轴姿态下坠

- 状态：已修复并通过无头门禁；Quest GUI 待操作者复测。
- 症状：reset-only runtime 已进入 `work_ready`，但 Quest 尚未连接时机械臂自行改变姿态。
- 证据：旧 runtime 静置 10 s 后末端最大漂移约 `0.18 mm`，但 `joint3` 最大漂移
  `0.0605 rad`；USD 七轴 stiffness/damping 仍为 `600000/60000`，排除增益被清空。
- 根因：相对 D-IK 的零动作以每一时刻的实测末端为新目标；七轴对 6D 末端任务存在一个
  零空间自由度，控制器又没有姿态正则项，受重力产生的冗余关节偏移会被逐步接纳。
- 修复：runtime 锁存最后末端目标；自定义 D-IK Action Term 在不改变 6D 末端任务的零空间
  内趋向 `work_ready`。保留 Kit fast shutdown，并在调用 `APP.close()` 前用进程级异常边界输出
  traceback、返回非零，兼顾真实失败码与 Isaac 5.1 稳定退出。
- 防复发：自动门禁必须先完成 200 action step（10 s）无输入保持，再执行 10 次 ROS B
  reset；限制为末端 `0.5 mm`、任一臂关节 `0.002 rad`。

## RUN-20260827-01 前台承载会话结束导致 Isaac 正常退出

- 状态：不是 OOM 或 Isaac 空闲超时；重新启动时使用独立 user service 承载。
- 证据：原进程从 12:03 到 14:08 持续写入 5 分钟 heartbeat，14:09 记录
  `quick framework shutdown`；内核无 OOM、NVRM Xid、CUDA error 或崩溃堆栈。
- 防复发：人工终端启动时保持两个终端打开；自动代启动使用独立 service，不把长期 Isaac
  绑定到工具前台会话。退出后先查 process lifetime 和内核日志，不直接归因显存。

## DATA-20260827-02 手工打开 USD/Play 会形成采集双写与错时风险

- 状态：已通过新入口规避；Quest live 待验收。
- 风险：手工 GUI 中的 ROS Action Graph/trajectory backend 与 Isaac Lab action manager 可能
  同时修改 articulation；手工 Play/reset 也无法和 Recorder 的 step 边界严格对齐。
- 修复：采集统一使用 `run_rm75_vr_reset_runtime.sh` 自动加载/Play；只配套
  `start_rm75_vr_reset_stack.sh`，runtime 检测外部 target/trajectory/`/joint_command` writer
  就失败关闭。10 个 ROS B reset 和 11 次固定状态 audit 已通过。
- 防复发：数据采集文档不得要求打开 USD 或点 Play；默认 `start_isaac_vr_stack.sh` 只用于
  普通控制诊断，不能和采集 runtime 同时使用。

## IMG-20260827-01 镜像内 validator 不能写 `/opt/rm75` pycache

- 状态：已修复。
- 症状：构建时 root 门禁通过，但最终 `ubuntu` 用户运行 `validate_isaac_vr.py` 时因
  `py_compile` 写 `/opt/rm75/scripts/__pycache__` 报 `PermissionError`。
- 根因：门禁默认把 `.pyc` 写回只读安装树，构建阶段的 root 身份掩盖了交付身份权限。
- 修复/防复发：所有镜像内源码编译检查写入 `TemporaryDirectory`；构建后必须再以镜像默认
  `ubuntu` 用户独立运行 validator，不能只依赖 Dockerfile 的 root RUN。

## VR-20260827-02 朝向错误、关节漂移与 Trigger 无效

- 状态：已修复；漂移、Trigger 和新坐标方向均完成操作者/Quest/PhysX live 验收。
- 症状：同一手柄动作与机械臂方向不符；松开/断流后关节继续缓慢漂移；Trigger 不动作。
- 证据：无 ROS 指令的 v003 连续 600 帧关节保持 `work_ready`；USD 末端与 Mink 模型在三组
  姿态的位置误差约 `1e-7 m`、四元数绝对点积约 `1.0`，排除刚度不足和运动学错装。
- 根因：固定旧设备坐标旋转但没有消除 WebXR 每次会话的 heading；控制 watchdog 和
  trajectory backend 超时后追随 measured state，逐步移动 PhysX drive target；mux 缓存
  gripper-only 指令并等待新臂目标，导致 Trigger 被吞掉。
- 修复：XR 首帧以 viewer 水平朝向标定 yaw；控制新鲜度改为逐关节，超时保持最后指令；
  e-stop 只捕获一次 measured pose；gripper-only 目标立即下发。
- 防复发：每次 Quest 验收先做三轴方向门禁、未按 Grip 的 Trigger、10 s 静止保持和断流
  保持；不得用继续加 stiffness 掩盖控制目标错误。

## VR-20260827-03 遥操作方向正确但响应不跟手

- 状态：低延迟 profile 已实现并通过离线门禁，等待 Quest 主观复测。
- 证据：方向和 Trigger 已正确；live 输入年龄约 `5.5 ms`、本机 mapper 处理最大约
  `11.2 ms`。旧 profile 对机械臂 `0.5 rad` 阶跃的 95% 响应约 `0.48 s`，夹爪
  `0.85` 全行程约 `0.63 s`，网络不是主要瓶颈。
- 根因：VR mapper 的 `12/18 ms` 平滑、target adapter 的保守 `6~12 rad/s²` 加速度和
  backend `20 ms` 插值叠加；`translation_scale=0.8` 还会产生幅度较小的主观感受。
- 修复：VR 专用平滑改为 `6/8 ms`，Trigger 间隔 `30 ms`，轨迹时域 `10 ms`，七轴加速度
  提高到 `24~32 rad/s²`、夹爪 `48 rad/s²`；位置/速度限位、watchdog 和急停不变。
- 防复发：先量输入年龄和逐段响应，再调 profile；静止保持通过时不改 stiffness。把
  “时间落后”和位移比例分别验收；该阶段比例曾改为 `1.0`，后续结果见 20260828 条目。

## VR-20260828-02 scale=2 下探与腕部间歇失效

- 状态：离线前 50 s 门禁通过，等待 Quest 主观复测。
- 根因：原姿态权重在位置误差超过 `0.04 m` 或 Jacobian 低于阈值时直接变成 0；旧加权还
  同时缩放二级 Jacobian 和残差，造成阈值附近响应不连续。scale=2 又让目标速度更常超过
  物理跟随速度，因此表现为下探落后和腕部偶发失效，不是 DLS 返回空解。
- 修复：只缩放姿态残差；位置落后时保留部分腕部权重，真正奇异位和关节软限位附近连续
  退让；线/角速度上限改为 `0.50/1.6`，七轴 qdot 上限 `1.5 rad/s`。
- 防复发：用同一 VRP1 原速轨迹比较目标/实际、姿态权重、奇异值、关节限位和连续饱和；
  不用单纯增加 stiffness 或固定强开腕部。

## ROS-20260827-01 派生镜像缺少 Jazzy 系统运行库

- 状态：已修复并重建派生镜像。
- 症状：`start_isaac_vr_stack.sh` 首先报 `libyaml-0.so.2`，补单库后继续报
  `liblttng-ust.so.1`；`ros2 launch` 还缺 `lark`。
- 根因：多阶段 Dockerfile 只复制 `/opt/ros/jazzy` 和 overlay，没有复制 ROS builder 的
  Ubuntu runtime packages；之前只验证文件存在和 Isaac Python，未运行系统 `ros2 launch`。
- 修复：最终层显式安装 ldd 扫出的 ROS 共享库以及 `python3-lark/psutil`，构建门禁增加
  `import rclpy` 和 `ros2 launch --help`。
- 防复发：ROS overlay 变化后同时执行递归 ldd、系统 Python imports 和 launch CLI；不能
  用“编译成功”替代最终镜像运行验证。

## ROS-20260827-02 直接 Python 测试未在进程启动前配置 Bridge 库

- 状态：已修复并复测。
- 症状：旧 `test_rm75_target_pipeline_v002.py` 启动后报 ROS2 Bridge 缺少
  `librosidl_runtime_c.so`；source 系统 Jazzy 又会把 Python 3.12 rclpy 注入 Isaac Python
  3.11，仍不能加载。
- 根因：动态加载器在进程启动时读取 `LD_LIBRARY_PATH`，脚本进入 Python 后再赋值太晚；
  Isaac 内置 rclpy 与系统 ROS 节点的 rclpy 也不能在同一 Python 进程混用。
- 修复：测试脚本在环境不完整时设置 Isaac 内置 Jazzy lib/rclpy 后自重启一次；GUI 继续
  使用内置 Bridge，外部 ROS 节点继续 source `/opt/ros/jazzy`，二者通过同容器 DDS 通信。
- 防复发：Isaac Python 内嵌 ROS 测试不 source 系统 Jazzy；独立 ROS 进程才 source 系统
  Jazzy。门禁必须出现 `rclpy loaded` 并收到真实 `/joint_states`。

## MEM-20260826-01 8 GB 显存边界尚未完整验证

- 状态：开放。
- 事实：单环境 state-only headless manager 峰值约 4,617 MiB；尚未叠加 local GUI 场景、双
  RGB 和 Recorder。
- 风险：一次开启全部功能可能黑屏、OOM 或让控制周期失稳。
- 防复发：按 state-only → local 空 Stage → v003 → 腕部 → 双相机 → Recorder 逐级记录；每级
  失败即回退，不用“场景小”推断显存足够。
- WebRTC 保留为独立可选门禁，不与本机采集默认链混测。

## DATA-20260825-01 Recorder 尚未接入正式 runtime

- 状态：部分关闭；正式示教回放仍开放。
- 已有：离线状态机、A/B latch、HDF5 schema 和临时重开单测。
- 已完成：ROS A/B callback、60 Hz 逐步 RecorderManager adapter、正式 flush/reopen/schema
  校验和移动回放；自动门禁确认 B 不增加 demo。
- 缺口：Quest A live 与正式示教确定性 replay。
- 防复发：A 不能直接 reset；文件写入和重开校验失败时保留场景与 buffer。

## PHYS-20260825-01 抓持阈值和禁止碰撞未 live 标定

- 状态：开放。
- 已有：双指过滤 ContactSensor 与连续 10 步质量逻辑。
- 缺口：真实指力阈值、底盘/地面禁止碰撞传感器、慢速穿模检查。
- 防复发：质量信号只作提示和审计，成功仍由操作者 A；未标定前不扩大采集。

## VR-20260824-01 不应自行引入 HTTPS

- 状态：已修正。
- 根因：把浏览器安全上下文要求误当成项目必须生成证书。
- 修复：保留参考项目的 HTTP `8080` 和直接 WebSocket `8443`，不生成 crt/key；需要时只
  对精确的局域网 HTTP origin 设置 Quest 浏览器可信例外。
- 防复发：协议或安全层变化必须先与上游实现和用户要求对照。

## USD-20260815-01 无效 Prim 与碰撞代理误认

- 状态：已有处理流程。
- 症状：启用碰撞显示后看似出现额外夹爪零件；选择后报 `Accessed invalid null prim`。
- 根因：Collider debug visualization 不是视觉零件；层重组后旧 selection 可能指向失效 Prim。
- 处理：清除选择、从 Stage 树重新选有效 Prim，关闭碰撞显示后核对视觉层；不要在 null
  Prim 上继续作者化属性。

## USD-20260813-01 只读层导致保存失败

- 状态：已规避。
- 症状：`Failed to save layers`。
- 根因：项目在容器内只读，源资产或引用 layer 不可写。
- 处理：只 Save As 到 `/workspace/FaSim-Isaac/outputs/gui_assembly/`；看 Console 的第一个
  layer/permission 错误，不修改 `robots/` 源 USD。

## GUI-20260813-01 黑屏/退出卡住

- 状态：需按现场诊断。
- 常见原因：客户端停留最后一帧、容器已退出、端口/同名实例冲突、GPU 显存压力或 Kit
  shader/cache 初始化。
- 防复发：先查容器、日志、端口和 `nvidia-smi`，再决定重启；不同时启动两个 Isaac；
  重新连接客户端后必须查看真实像素才算恢复。
