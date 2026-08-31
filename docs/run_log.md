# 运行与验收日志

当前文件只保留本机 4060 Ti 主线的有效验证。旧阶段的精确记录由 Git 历史追溯。

## 2026-08-31：P5 C0～C5 收敛完成

- C0 以 `d258eac` 为基线完成三条入口调用树、受 Git 管理脚本分类和 outputs 去留表；三入口
  `--help`/语法通过，全仓库 unittest 为 `113/113`。仅三个脚本进入 C2 候选，均有替代者和
  basename exact search 零引用证据；被 v002/v003 import 的 scene builder 保留。
- C1 在无 Isaac/Mimic/FFmpeg/colcon 进程时，将旧 build/log/overlay、失败/过期 dataset、旧
  截图/视频/signal 按明确 allowlist 移到 `outputs/.trash/20260831T194951/`；原始移动集合为
  `4,683` 个普通文件、`518,803,816` bytes。D2B validator 首次复验发现 generated-one 仍需
  三张 global/scene/wrist pixel files，已从 trash 精确恢复，未重跑数据；故最终待销毁集合为
  `4,680` 个普通文件、`518,362,922` bytes，另有一个 0-byte 权限探针随 trash 清理。
- 保留的 D2A/D2B/D2C、v003/overlay、VR fixture、D2B pixel gate、D2C real-pixel evidence 以及
  `demo_77`、`demo_69`、`demo_83` 视频均存在。只读复验：D2B
  `RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-all`；D2C `RM75_MIMIC_BATCH_VALIDATE_OK` 为
  100 条、抽样 9/10、视频 `[77,69]`，随后 `stage=verify-batch`。
- C2 删除三个实际零调用脚本：`export_episode_mp4.py`、`test_rm75_curling_s4_preflight.py` 和
  `validate_scout_chassis_isaac.py`；v002 无后缀 import 暴露基础 scene validator 依赖后已恢复，
  v003 scene gate、contract gate 和全仓库 unittest `113/113` 通过。
- C3 为三个公开入口、下层 pipeline、Recorder/collection/reset/Mimic recorder/replay/validator
  补充输入输出、A/B 原子边界、同一步写入、provenance、formal physical success、进程隔离和
  resume 契约注释；未改变运行逻辑，shell 语法和入口 help 均通过。
- C4 将根 README 收敛为 VR 正式主线（采集→Mimic）与 scripted 辅助两段 Quick Start，core
  用户编号固定为 `00～06`，维护者计划移出编号；`docs/README.md` 改为两级路由。
  `PROJECT_SETUP.md` 从 452 行压缩为 172 行稳定参考，移除 S5 smoke、旧结果和重复底层教程。
  Markdown 相对链接、入口路径、过期名称和文档预算检查均通过。
- C5 在销毁 trash 前完成最终回归：三入口 shell/help、contract/v003 gate、unittest `113/113`、
  D2B `verify-all --resume` 和 D2C `verify-batch --resume` 均通过。最终删除本次 trash 中
  `4,681` 个普通文件、`12` 个旧日志符号链接和临时 C0 表；`outputs/` 由约 `597M` 降到约
  `86M`，保留 416 个普通文件。Git 工作树干净且不含输出产物。

## 2026-08-31：P4 README 与编号文档收敛完成

- 根 `README.md` 现在只保留固定产品/环境基线、正式 VR Quick Start、scripted 辅助 Quick
  Start、当前完成度、`outputs/` 不上传说明和 `docs/core/00～06` 索引；README 明确真人
  Quest 的 D3B/D4/P5 停止边界，未把 scripted 或 synthetic 结果写成 `vr_teleop`。
- `docs/core/00～06` 已分别收敛为计划状态、环境基线、VR 采集、scripted source、共同 Mimic
  pipeline、验收交付、故障恢复；旧的六个重叠核心文件已删除，当前入口只指向新编号路线。
- `PROJECT_SETUP.md` 和缓存/参考文档中的当前入口已切换到三个一键脚本；旧编号文件名无残留。
  Markdown 相对链接检查返回 `MARKDOWN_RELATIVE_LINKS_OK`，文档预算为 `kernel.md 80/80`、
  `context_index.md 55/100`、`docs/core` 每篇不超过 80 行。
- 直接验证：全仓库 unittest `113/113`，三个入口与底层 pipeline `bash -n` 通过，入口可执行，
  旧核心文件不存在，`git diff --check` 通过。该工作包只改代码文档，不重跑 Isaac、100 条
  数据或视频；`outputs/`、HDF5、MP4 未进入 Git。P4 关闭，下一步仅是需要真人 Quest 的 P5/D3B。

## 2026-08-31：P3 三个一键入口完成

- S1 `scripts/run_rm75_vr_collection.sh` 通过 `--help`、未知参数和非法 tag 测试；入口检查
  GPU、镜像、runtime scene、D2A production manifest、8080/8443 端口、容器名和输出冲突，
  再启动唯一 Isaac collection runtime 与 `start_rm75_vr_reset_stack.sh` mapper。运行日志保留
  在 `outputs/logs/`，退出只发送信号给本脚本记录的两个子进程。
- S2 `scripts/run_rm75_vr_to_mimic.sh` 通过 help、count 下限和未知参数测试；用已有的
  `p2_synthetic_recorder` 做拒绝门禁，返回 `status=5` 和
  `source_kind=runtime_reset_gate`，没有启动 Docker。真实 `vr_teleop` source 不存在，未伪造
  端到端结果。
- S3 `scripts/run_rm75_scripted_to_mimic.sh` 通过 help、tag 必填和 count 下限测试；固定
  `source_kind=scripted`，按 source→annotation→Mimic 1→10→N 调用现有下层脚本，不重扫 D2A。
- 三个入口各自 `3/3`，全仓库 `python3 -m unittest discover -s tests -p 'test_*.py'` 为
  `113/113`；四个 shell wrapper `bash -n`、`git diff --check` 通过。既有 D2B
  `ACCEPT_EULA=Y RM75_MIMIC_OUTPUT_TAG=d2b ./scripts/run_rm75_mimicgen_pipeline.sh verify-all --resume`
  返回 `RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-all`，没有重跑 D2C 100 条。
- S1/S2/S3 分别由 `21abb90`、`4693586`、`ed7e16a` 独立提交并推送；outputs、HDF5 和 MP4
  均未进入 Git。

## 2026-08-31：P2 source provenance 与 VR→Mimic 交接门禁

- live VR runtime 现在在成功 Recorder export 后写入 `vr_teleop_source` manifest：每个 demo
  同时保存 HDF5 名称、reset sample/index/offset、seed 和 sample 数；Recorder episode 还保留
  `reset_controller_state`，满足后续 reset replay 的 source 契约。
- `annotate_rm75_mimic.py` 和 `generate_rm75_mimic_dataset.py` 要求显式 manifest；annotation、
  source/annotation/generated merge、replay、pipeline validator 和 batch validator 均传播并
  校验 `source_kind=scripted|vr_teleop`。`runtime_reset_gate` synthetic manifest 会被拒绝，
  不会伪造 VR 成功。
- 针对性验证：`tests/test_rm75_mimic_provenance.py` 3/3、collection/contract 19/19、Python/Shell
  语法通过；新建的 9-step synthetic Recorder 门禁返回 `RM75_COLLECTION_RUNTIME_OK`，HDF5
  重开包含 `reset_controller_state`，随后 source validator 按预期拒绝其 `runtime_reset_gate`。
- 既有 D2B `verify-all --resume` 返回 `RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-all`；没有
  重跑 D2C 100 条、没有改动 success/controller/outputs 版本中的既有验收数据。

## 2026-08-31：P1 VR Recorder 与 D2A production reset 门禁通过

- 代码修复：VR runtime 的 Recorder term 数由旧的 4 修正为 5，并在每个录制
  `env.step` 前设置绝对 `target_eef_pose`；新增 production profile helper，只从 D2A manifest
  的冻结 `source_anchor_offsets` 建立 3×3、9 点 reset sampler。
- 固定 reset 自动 A/B 门禁：
  `ACCEPT_EULA=Y PRIVACY_CONSENT=Y ISAACSIM_GUI_MODE=headless RM75_AUTO_RECORD_STEPS=9 ...`
  返回 `RM75_COLLECTION_RUNTIME_OK`；A 导出 `demo_0`，9 个 action 与 `(9,4,4)` target stream
  均写盘并重开校验，B 放弃第二 episode 后文件仍只有一个 demo。
- production reset-only 门禁读取
  `outputs/datasets/rm75_mimic/d2a_reset_scan.json`，使用冻结的 9 个 anchors，初始 reset 加
  8 个 synthetic B 共 9/9；返回 `RM75_VR_RESET_RUNTIME_OK`，最大 stone position error
  `0.7191 mm`，robot reference/idle hold 与单 writer 门禁通过。未重跑 D2A 物理扫描。
- 回归验证：`tests/test_rm75_vr_reset.py`、collection test 和全仓库 unittest 共 `101/101`；
  既有 D2B `verify-all` 返回 `RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-all`，未重跑 D2B/D2C
  数据。P1 关闭，进入 P2。

## 2026-08-31：P0 D2C fallback demo_69 视频与 verify-batch 通过

- 遵照授权保留 `demo_83.mp4` 和三次 `formal physical success=false` 记录，不再调查
  `demo_83`；没有重跑 100 条数据，没有修改 `success`、控制器或任何 100 条数据。
- 使用已有 formal physical replay 成功且与 `demo_77` 距离最大的 `demo_69`，沿用
  `replay-from-reset + preserve-reset-object-state + reencode-targets + physical-success-only`
  原参数完成回放；报告为 `formal_success=true`，视频 `720×640、10 FPS、119` 帧、`11.9 s`。
- 更新 `pipeline_generated_100_d2c.video_selection.json`：indices 从 `[77,83]` 改为 `[77,69]`，
  记录 fallback provenance，target XY 距离为 `0.02568139818454755 m`。
- 运行既有 `verify-batch` 返回 `RM75_MIMIC_BATCH_VALIDATE_OK`：D2C `100/100`，固定抽样
  `9/10`，视频 `demo_77`/`demo_69` 分别为 `124/119` 帧；随后返回
  `RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-batch`。
- 按相机门禁从两段 MP4 的 5 s 处抽帧并查看真实像素；global scene 中均可见 Scout Mini、
  RM75 夹爪、黄色冰壶把手和任务区域。P0 已关闭，下一工作包进入 P1。

## 2026-08-31：P0 D2C demo_83 replay 收尾阻塞

- 未重跑 100 条数据；已复用合并后的 `pipeline_generated_100_d2c.hdf5`、100 条 manifest、
  固定抽样 `9/10` replay 和已有 `demo_77/demo_83` MP4。
- 对缺失的 `pipeline_generated_100_d2c_video_reports/demo_83.json`，按原定参数
  `replay-from-reset + preserve-reset-object-state + reencode-targets + physical-success-only`
  连续运行 3 次。三次都返回真实 `formal physical success=false`，没有改写 `success`，也没有
  覆盖已有 `demo_83.mp4`；该 JSON 因脚本 abort 未落盘。
- `verify-batch` 已执行，结果为 `RM75_MIMIC_BATCH_VALIDATE_FAILURE`，唯一直接缺口是上述
  replay JSON。P0 因此保持阻塞，P1 尚未开始；是否改选一个已有物理成功 target 作为第二段
  视频需要明确决策。

## 2026-08-31：D2C 产物与 VR→Mimic 接口复审

- D2C 合并 manifest/HDF5 已有 100 条成功 demo，共 191 次尝试、91 次失败；100 个 target XY
  均不同并位于 production region。固定随机抽样 10 条 physical replay 为 `9/10`，达到门槛。
- 最远 target 对为 demo_77/demo_83，距离 `31.54 mm`；两段视频均为 `720×640、10 FPS`，
  实际抽帧能同时看到机械臂、夹爪、把手和任务区域并完成抓持。demo_83 的 replay JSON 未落盘，
  host batch validator 因该文件缺失失败；当前没有后台任务，D2C 只需恢复这一条。
- 代码审计确认 VR 与 scripted source 共用同一 reset event，但 VR 仍使用 D1 profile，未加载
  production manifest；公共 recorder 新增 target term 后 VR runtime 的 term 数和 live target
  写入未同步。VR HDF5 基础 schema 可复用，manifest/provenance 和 scripted-only validator
  尚未打通。活动计划已收敛为 D2C 收尾→VR 接口修复→三个一键脚本→编号文档。

## 2026-08-31：D2B scripted source→annotation→Mimic 1→10 完整链路

- 命令：`ACCEPT_EULA=Y PRIVACY_CONSENT=Y RM75_MIMIC_OUTPUT_TAG=d2b
  RM75_MIMIC_TARGET_SEED=30260830 ./scripts/run_rm75_mimicgen_pipeline.sh all --resume`；使用
  `fasim-isaac:5.1.0-rm75-lab232`、ubuntu、单环境和本机 RTX 4060 Ti，D2A manifest 没有重扫。
- source-one/source-ten 使用冻结的 `[-15,+15]×[-15,0] mm` region 内 9 个 anchors，成功分别为
  `1/1`、`10/10`；annotation `10/10`，canonical datagen fields 均为对应 episode 长度的
  finite `[T,4,4]`。
- Mimic-one `1` 条成功、`2` 次尝试、`1` 次失败；Mimic-ten `10` 条成功、`24` 次尝试、
  `14` 次失败。十个 target XY 均为连续采样且互不相同，manifest 保留每条 seed、selected source、
  target/reset offset 和计数。
- 生成 replay 从各自 reset 重新执行，正式 physical success 为 `10/10`。由于官方生成 target
  action 经 stateful IK/contact dynamics 后不保证逐状态重现，generated replay 使用显式
  `physical_success_only`，仍强制 formal success；source replay 继续使用严格 state/velocity gate。
- `pipeline_generated_one_d2b` 的 scene/global/wrist 真实像素已通过；`all --resume` 的 host
  validator 最终返回 `RM75_MIMIC_PIPELINE_STAGE_OK stage=verify-all`。D2B 仍是 scripted provenance，
  不能写成 VR-source 或 L2。

## 2026-08-31：D2A-F 冻结器修正与现有 manifest 重算

- 命令：`python3 scripts/scan_rm75_reset_region.py --select-only --manifest-file
  outputs/datasets/rm75_mimic/d2a_reset_scan.json`。该路径只读取现有 50 点 JSON，没有启动
  Docker 或 Isaac Sim，也没有重新执行物理抓取。
- 重算前后两轮各 25 点的 `points` 记录逐点完全一致；full 仍为 `14/25`，shrunk_half 仍为
  `15/25`。旧固定中心 3×3 只作为审计对照，不再是生产前置门禁。
- 正式 manifest 状态为 `completed`，唯一 `selected_scan=shrunk_half`；production region 为
  `Δx=[-15,+15] mm、Δy=[-15,0] mm`，连续已测点 `14/15`（成功率 `14/15`），边界覆盖的
  3×3 source anchors 为 `9/9`。清单仍保留 full/half 全部 50 个点及失败原因。
- `python3 tests/test_rm75_vr_reset.py` 37/37、Python 编译和 `git diff --check` 通过；D2B
  现在可按冻结 region 继续，尚不能把 scripted 结果写成 `vr_teleop`。

## 2026-08-31：D2A 冻结规则复审

- 只读检查 `d2a_reset_scan.json` 和 `freeze_production_region()`；没有启动新 Isaac 进程，也没有
  修改任何物理成功结果。
- 当前实现先要求固定中心 3×3 达到 8/9，偏离既定“枚举最大合格矩形”规则。对半包络 25 点按
  连续网格、包含 `(0,0)`、区域内成功率 `>=8/9` 独立枚举，最大候选为
  `Δx=[-15,+15] mm、Δy=[-15,0] mm`，已测点 `14/15`；其内存在覆盖边界的 3×3 `9/9` anchors。
- 结论：原始 50 点证据有效，但“必须先修物理并重扫”的结论无效。下一步 D2A-F 修冻结器并从
  现有 manifest 重算；正式选区仍以修正代码、单测和新 manifest 为准。

## 2026-08-31：D2A 25 点 reset 区域扫描未通过冻结门禁

- 命令：`ACCEPT_EULA=Y PRIVACY_CONSENT=Y python3 scripts/scan_rm75_reset_region.py --seed 20260831`；
  中断恢复使用同一命令加 `--resume`。每个点均在独立的
  `fasim-isaac:5.1.0-rm75-lab232` Isaac Sim 进程中执行一次 reset、60 步 settle 和正式脚本抓取。
- 全包络 `Δx/Δy={-30,-15,0,+15,+30} mm` 共 `25/25` 有结果，formal success `14/25`，中心
  3×3 锚点 `5/9`；按计划唯一执行的半包络 `±15 mm` 共 `25/25` 有结果，formal success
  `15/25`，中心锚点 `6/9`。50 个点的失败原因、运行时长和结果均保留。
- manifest 为 `outputs/datasets/rm75_mimic/d2a_reset_scan.json`，每个点均有 requested stone
  root、reset 后/settle 后 stone root、settle 后 handle pose、`reset_applied`、到达状态和双指
  接触字段；全包络/半包络 settle 后 stone 平移误差最大约 `0.719422/0.719414 mm`。
- 当时的冻结器以中心 3×3 未达 8/9 判定没有 production region；该结论已由上一条 D2A-F
  重算修正。收尾时发现的半包络无限追加问题已修复，首次半包络产物保留在
  `shrunk_half.first_attempt/`，不作为最终清单。

## 2026-08-31：D1 统一 reset profile 与 9 点 runtime 门禁

- 新增 `rm75_curling_mimic.reset_profile`，以 stone 默认 root 的 world/env XY 相对偏移统一
  `fixed` 和 `reachable_xy`；D1 网格为 `Δx={-10,-5,0} mm`、`Δy={-8,-1.5,+5} mm`、
  `yaw=0`，seed 固定声明为 `20260826`。runtime 在 `env.reset()` 前安装 sample，settle 后
  审计 requested→actual stone root，并把 handle pose、index、seed、结果写入 manifest。
- 最终命令：`ACCEPT_EULA=Y PRIVACY_CONSENT=Y ISAACSIM_GUI_MODE=headless
  RM75_RESET_MODE=reachable_xy RM75_RESET_SEED=20260826 RM75_RESET_ONLY=1
  RM75_AUTO_RESET_COUNT=8 RM75_RESET_MANIFEST_HOST=outputs/datasets/rm75_vr_reset_d1_final.json
  ./scripts/run_rm75_vr_reset_runtime.sh`。初始 reset 加 8 个 synthetic B，共 9/9 个锚点，
  每点 `status=ready`，9 个候选各出现一次；manifest 状态为 `completed`。
- 该运行通过 `RM75_VR_RESET_RUNTIME_OK`：请求/实际 stone 位置最大误差
  `0.000719712 m`，旋转最大误差 `0.000690534 rad`；机器人参考 EEF/关节最大误差
  `0.000017523 m/0.000204511 rad`；10 s idle hold 的 EEF/关节最大漂移
  `0.000052563 m/0.001808703 rad`。单 writer、A/B 和 Grip release→re-press 均通过。
- fixed reset-only 兼容回归同样通过；`python3 tests/test_rm75_vr_reset.py` 34/34、全仓库
  unittest 96/96、`validate_isaac_vr.py`、Python/Shell 语法和 `git diff --check` 通过。
  D1 不包含真人 Quest 验收；后续 D2A/D2A-F 结果见本文顶部。

## 2026-08-31：S5A 可行性复核与视频证据

- 重新执行 `ACCEPT_EULA=Y RM75_MIMIC_OUTPUT_TAG=s5c ... verify-all --resume`，现有 host
  validator 仍返回成功；该结果只证明 HDF5 结构、官方 API 声明、物理回放和误差 smoke。
- 直接读取最终 manifest/HDF5：十条 source 的 X 均为 `-10 mm`、yaw 均为 `0°`，只改变
  Y；十条 generated 全部使用 `(-10 mm,-7.5 mm,0°)`，action 只有 3 个唯一 SHA256，存在
  完全重复组。因此当前 generated-ten 不能作为有意义的数据增强集。
- validator 的“非零变换”只检查相对场景标称位姿非零，没有比较 selected source 与 target；
  generation 还显式关闭 action/interpolation noise。脚本控制 profile 把七轴跟踪误差放宽为
  `2 rad`，抓取姿态使用硬编码 `0.5 rad` 偏移，均尚无计划要求的对照/自动标定证据。
- `global.png` 是 scene RGB 的重复保存；source/generated 的 scene/global 分别逐字节相同，
  所以 2026-08-30 日志中的“三视角交叉检查通过”撤回，独立 global 门禁仍未完成。
- 回放器新增显式视频证据模式；它让原有 60 Hz simulation step 同拍 `render=True`，不插入
  额外物理步。source demo_0 视频为 119 帧、720×640、10 FPS、11.9 s，generated demo_0
  为 118 帧、11.8 s；两者 formal success，状态/速度误差均 `0.0/0.0`。
- 已实际查看两段视频及 0/3/6/9/11 s 抽帧：机械臂均下降并夹住黄色把手，未见明显推石、
  抬石或穿模，证明标称抓取可行；两段运动几乎相同，同时印证当前 Mimic 缺少有效增强。
- 最终口径：S5A 工程链路与标称抓取 smoke 可用；Mimic transform、多样性、鲁棒性和独立
  视觉验收未通过。活动计划已转为 R0～R5 收敛计划。

## 2026-08-30：S5A 首次工程 smoke（2026-08-31 已降级复核）

- 在本机 RTX 4060 Ti、`fasim-isaac:5.1.0-rm75-lab232`、ubuntu、单环境和 60 Hz PhysX
  上首次跑通 S5A 工程链路；该结果后来按 2026-08-31 审计降级为 smoke，不再视为完整
  Mimic 增强验收。源数据明确为 `source_kind=scripted`，不冒充 Quest 真人示教。
- `pipeline_source_one_s5c.hdf5`：1/1 真实 PhysX 脚本抓持成功，714 samples，success
  连续计数 50；左右夹指末段接触力 `4.325/4.461 N`，冰壶水平位移
  `0.000438 mm`、高度变化 `0.0139 mm`、倾角 `0 rad`。从 reset 动作回放后仍为物理成功，
  最大状态/速度误差均为 `0.0`。
- `pipeline_source_ten_s5c.hdf5`：10/10 成功，累计 attempts `10/30`，每 demo 独立
  Isaac Sim 进程生成并回放；samples 为 `708,708,708,708,705,705,705,702,711,702`，
  左指力范围 `4.142~7.939 N`、右指力范围 `1.847~9.580 N`，冰壶水平位移最大
  `0.759 mm`、高度变化最大 `0.0139 mm`、倾角 `0 rad`。合并 HDF5 的 `data.total=7062`
  与 episode samples 之和一致，10/10 replay 最大状态/速度误差均为 `0.0`。
- `pipeline_annotated_ten_s5c.hdf5`：使用官方 Isaac Lab 2.3.2 annotator 包装入口；10 个
  demo 分别由官方 `ActionStateRecorderManager`/`DataGenInfoPool` 处理后合并，canonical
  字段 `eef_pose/rm75`、`object_pose/curling_handle`、`target_eef_pose/rm75` 均为每 demo
  `[T,4,4]` 且 finite。每个独立标注进程报告 `datagen_infos=1`，最终官方生成器加载全部
  10 条 datagen info。
- `pipeline_generated_one_s5c.hdf5`：官方 Isaac Lab `DataGenerator` 1/1 成功，714
  samples，使用 P4 合法非零 reset-only 偏移 `(-10 mm,-7.5 mm,0°)`；独立动作回放成功，
  最大状态/速度误差 `0.0/0.0`。
- `pipeline_generated_ten_s5c.hdf5`：官方 DataGenerator 逐 demo 独立进程生成并合并，
  attempts/successes/failures=`10/10/0`，samples 为 `714,717,714,714,717,717,714,717,714,717`，
  `data.total=7155`；10/10 独立动作回放均 `formal_success=true`，最大状态/速度误差均为
  `0.0/0.0`，最终 replay report 标记 `isolated_process_per_demo=true`。
- 首条 source 与首条 Mimic 生成回放曾查看 global、scene、wrist RGB；2026-08-31 复核确认
  global 实际为 scene 副本，因此本条仅保留“scene/wrist 非空”的历史事实，不能作三视角交叉验收；
  source wrist/global 像素标准差约 `53.31/38.88`，generated wrist/global 约 `52.48/38.63`。
  截图均保存在 `outputs/screenshots/rm75_mimic/`，未进入 Git。
- 官方 DataGenerator 同配置用 200 ms `nvidia-smi` 轮询采样峰值 `3393 MiB / 8188 MiB`，
  结束后 `542 MiB`；本轮未见 OOM、NVRM Xid 或 CUDA error。由于该场景存在进程内 PhysX
  接触历史，旧的同一 Kit 多 demo 回放输出已保留为 `.incomplete` 诊断产物，最终入口固定
  使用逐 demo 独立进程和 host 侧只复制合并已验证 HDF5 group 的策略。
- 本轮针对性单测：`test_rm75_scripted_grasp.py` 3 项、`test_rm75_curling_mimic_*.py`
  23 项全部通过；Python/Shell 语法、`git diff --check` 和 `verify-all --resume` 全部通过。

## 2026-08-28：速度 IK 接管唯一 runtime

- 不增加运行时模式开关；速度 IK 直接替换原 position D-IK，回退只通过 Git，改造前基线为
  `f732842`。控制使用目标 twist + 位姿反馈、平移优先 DLS、SVD 真实零空间、统一七轴限速和
  连续 `q_ref`，同时写 PhysX position/velocity target。
- 旧 `12 mm/0.08 rad` action 裁剪会让速度 IK 在跟踪误差稍大后看不到真实 VR 目标差分；现
  与既有移动领先窗口统一为 `0.08 m/0.30 rad`，速度和关节边界继续在 IK 内生效。
- 本机 4060 Ti headless 门禁通过：无输入 10 s 的 EEF/关节最大漂移为
  `0.0353 mm / 0.00155 rad`；连续 10 步目标下行 `20.72 mm`；低位保持 35 s 最大漂移
  `0.0858 mm`，无自动 reset；随后 B reset 的 EEF/关节最大复位误差为
  `9.83e-6 m / 0.000187 rad`。
- 30 个速度 IK/VR 单测、Mimic/VR validator、Python 编译与 diff 检查通过。下一门禁是同一
  `quest_long_down_001.jsonl` 前 50 s 原速回放，再由操作者进行 Quest 跟手和腕部复验。
- 腕部 `q_ref` 跟踪误差由 `0.008` 收紧为 `0.005 rad` 后，headless 10 步下行
  `20.45 mm`、低位 35 s 持位漂移 `0.069 mm`。同一前 50 s 原速回放的末端 p95/峰值为
  `0.2150/0.2413 m/s`，方向余弦中位数 `0.9237`、同向率 `93.2%`；238 个状态样本中 9 个
  瞬时力矩裁剪、最长连续 2 个，优于旧 position 基线的 26 个/最长连续 3 个。无关节越限、
  冰壶位移仅 `0.000069 mm`；精确 target→actual 时延和 Quest 主观跟手仍待验收。
- 信号录制器新增 90 Hz mapped pose 与每控制步 EEF 同步轨迹，不再从 5 Hz status 推断时延。
  同一前 50 s 回放测得当前速度 IK 全局最佳平移滞后 `90 ms`；42 个有效 1 秒 Grip 运动窗口
  的 p50/p95 为 `70/280 ms`，窗口方向相关中位数 `0.865`。
- 临时 Git worktree 在固定 `f732842` 上只补同一测量脚本后复测，position 基线的全局最佳
  滞后为 `170 ms`，46 个窗口 p50/p95 为 `150/400 ms`；速度 IK 分别改善约
  `47%/53%/30%`，超过 V4 的 `20%` 门槛。该基线复测另有 49 个力矩触顶样本、最大关节速度
  `6.79 rad/s` 和后段冰壶异常移动；当前速度 IK 的对应结果为 7~9 个瞬时样本、最大约
  `0.80 rad/s`、冰壶无可见移动。临时 worktree 已删除，输出记录保留在 `outputs/vr_signals/`
  且不进 Git。

## 2026-08-28：1.5 倍 VR 映射、腕部响应与接触稳定

- 对照 NVIDIA 当前 Isaac Teleop 的“VR 目标位姿 → 每仿真步 IK → 关节位置目标”结构，保留
  ROS mapper 与 Isaac Lab D-IK 分层；平移/旋转 scale 均改为 `1.5`，普通帧 EMA 关闭。
- 原 50 秒轨迹包含一次 `0.783 m` 的连续 Grip 位移，1.5 倍后约 `1.175 m`，不能作为全程
  可达绝对目标。尝试保留全部远端目标会把 Jacobian 推到 `1e-6` 量级并导致接触发散，因此
  最终继续使用随 EEF 移动的 `0.08 m/0.30 rad` 增量领先窗口，不设置固定工作球。
- 加入任务地面净空 `EEF z>=-0.055 m` 和 PhysX 关节速度上限 `2.0/2.0/2.5 rad/s`；姿态
  IK/腕部 joint step 分别提高到 `0.015/0.008 rad`。同一原轨迹前 50 秒原速回放稳定完成，
  末端 p95/峰值 `0.1977/0.3224 m/s`，方向同向率 `90.1%`，无关节越限或物理发散。
- OmniPicker narrow3/wide3 的实例化碰撞和冰壶 HandleBar/HandleHub collider 均存在；启用
  Isaac Sim 5.1 的 `solve_articulation_contact_last` 后，夹指接触峰值 `181.9 N`。该下压轨迹
  没有明确横向推行动作，冰壶只移动 `0.236 mm`，水平推石仍需 Quest 真人验收。
- ROS builder 编译通过，4 组 C++ 测试共 21 项和 22 个 VR runtime 单测通过；生成记录位于
  `outputs/vr_signals/quest_front50_scale15_floor_guard.jsonl`，不进 Git。

## 2026-08-28：VR 速度前馈与前 50 秒高速门禁

- 原控制只写关节位置目标，implicit PD 的速度目标保持为 0，阻尼项会持续反向制动。现从
  已经 joint-limit 的 IK 步长生成受限速度前馈，并将 position-priority damping 从 `0.05`
  降到 `0.03`；USD 力矩上限和三组正常 stiffness/damping 不变。
- 按用户要求试验统一 `stiffness=600000`、`damping=50000`：47/47 个状态样本发生力矩
  饱和，最多七轴同时触顶，末端 p95 仅 `0.0503 m/s`，因此没有保留。
- 最终速度目标上限为七轴 `0.55/0.48/0.40/0.40/0.30/0.30/0.30 rad/s`。同一原始轨迹
  前 50 秒、原速、从 `work_ready` 回放，末端 p95/峰值为 `0.1279/0.3167 m/s`，最大关节
  速度 `0.727 rad/s`，方向同向率 `88.5%`；旧档分别为 `0.0978/0.2213 m/s`、
  `0.417 rad/s`、`84.7%`。
- 240 个状态采样中有 3 个瞬时单步 effort clip，没有持续饱和或发散；冰壶最大位移约
  `0.000065 mm`。生成文件位于 `outputs/vr_signals/quest_front50_velocity_ff_final.jsonl`，
  不进 Git。Quest 真人跟手感仍需操作者复验。

## 2026-08-28：VR 增量跟随与抖动回放修复

- 90 s Quest 原始录制为 `8102` 帧、约 `90.01 Hz`，客户端间隔 p95 `12 ms` 且没有
  `>30 ms` 缺口；同一前 20 s 原时间轴回放稳定复现机械臂反向和抖动，排除原始手柄尖峰。
- 旧主要下行段实际/目标增量方向余弦中位数约 `-0.72`，同向率约 `30.6%`。分层平移优先
  IK、位置误差门控姿态、保持方向的联合限步和分组 drive 增益后，同段分别为 `0.849` 和
  `93.4%`。
- 90 s 保守速度版证明加权冗余控制能消除饱和/乱甩；操作者随后放弃末段极端下压，正式
  门禁改为前 50 s，并恢复肩/肘/腕 `0.015/0.012/0.006 rad/step`。当前速度版按原始
  `speed=1.0` 完成 50.17 s、4501 源帧回放，effort 饱和为 0，关节最大速度
  `0.417 rad/s`，方向余弦中位数 `0.775`、同向率 `84.7%`，Jacobian 最小值 `0.0232`。
- 完整诊断从 20 Hz 降至 5 Hz 以减少 GPU 同步；本机 GUI physics loop 实测约 43 Hz，未用
  回放加速掩盖该限制。生成的 JSONL 均位于 `outputs/vr_signals/`，不进 Git。
- 临时按 Scout、地面和冰壶过滤的 link3 接触力均为 0；聚合 contact 数值没有被用来伪造
  碰撞根因，诊断传感器已从最终运行配置移除。
- host 的 19 个 VR reset/IK 单测、2 个信号工具单测、Mimic S4 validator、VR validator 和
  Python 编译均通过；Quest 真人 live 仍需操作者复验后才关闭问题并进入 RecorderManager。

## 2026-08-28：VR 原始信号录制与回放工具

- B 已由操作者确认通过；本轮只为机械臂抖动增加输入层证据，不修改 B 语义或 drive gains。
- `isaac_vr` 新增最新有效会话的 84-byte VRP1 原始调试话题；配套工具记录单调到达时间、
  分析手柄时间/收包间隔及位置旋转步长，并可从 WebSocket 入口按原时间轴回放。
- 录制文件限定在 `outputs/vr_signals/` 且不进 Git；回放默认清除 A/B。
- C++ ROS builder 编译通过；合成 60 帧以 `90.18 Hz` 完成端到端录制与原速回放，A/B 事件
  均未触发，运行状态同步得到夹指接触、石体位姿/速度和末端误差。
- 对 v003 的 USD 物理审计确认冰壶为非 kinematic 的 `19 kg` 刚体，壶体冰面摩擦
  `0.0095/0.0095`，把手摩擦 `0.60/0.45`；“推不动”需用真实接触录制继续定位。

## 2026-08-27：VR 单控制源与 IK 防乱甩修复

- 双 WebSocket 会话依次发送时间戳 `100`、`200`，随后旧会话再发 `300`；节点只接收 2 帧，
  最后时间戳保持 `200`，证明最新会话独占控制，旧页面不能再覆盖新页面。
- 新增七轴 target 有限值、soft-limit 和每步 `0.08 rad` 限幅；相关 6 个小单测及 ROS C++
  builder 编译通过。逐文件 SHA 门禁已按项目规则删除。
- 短版 Isaac 门禁：无输入 200 步最大关节漂移 `0.000834 rad`，下位保持 35 s 最大末端漂移
  `0.0043 mm`，3 次 B reset 全部通过且固定 reset 误差为 0。
- 进程间 ROS live 请求下降 `0.15 m`，实测 `0.150481 m`、目标误差 `0.000522 m`，七个
  link 接触力均为 0，停发后漂移 `0.0000006 m`，同序号两次 B 均完成。

## 2026-08-28：scale=2 下探与限位感知腕部门禁

- mapper 平移/旋转比例均改为 `2.0`；速度 IK 只缩放姿态残差，不再同时缩放二级 Jacobian，
  从而消除姿态权重阈值附近的非连续响应。
- 姿态任务在位置误差达到 `0.08 m` 时仍保留部分控制权，但会随完整 Jacobian 奇异值和
  关节软限位连续退让；状态新增 `rotation_task_priority` 与
  `eef_rotation_target_error_rad`，不再把腕部退让笼统称为“无 IK 解”。
- 同一长下探 VRP1 轨迹前 50 s、原速回放：全局最佳滞后 `50 ms`、方向一致率 `95.4%`、
  末端速度 p95/峰值 `0.247/0.349 m/s`、最大关节速度 `1.08 rad/s`；未发散，单个状态样本
  最多一个关节触及力矩上限。实际 EEF z 最低 `0.207 m`，目标最低 `0.136 m`，证明剩余
  下探差值是速度跟随而非目标被工作区或 IK 空解截断。
- 固定保留 DLS、正常分组 drive gains 和 USD 力矩上限；没有用 `600000/50000` 高增益掩盖
  控制问题。Quest 主观下探/腕部手感仍需人工复验。

## 2026-08-28：state-only Recorder A/B 与 HDF5 重开门禁

- 采集 runtime 接入 Isaac Lab 2.3.2 RecorderManager：Grip 对应的 RECORDING 步按真实控制
  频率 60 Hz 逐步记录；松 Grip 只停人工增量，hold step 仍连续记录且不切 episode。实测证明有状态速度 IK 不能事后按
  3:1 丢 action，因此不生成伪 20 Hz 数据。
- 真实无头门禁录制 9 个移动控制步，ROS A 导出 `demo_0` 的 9 个 sample；flush 后从磁盘
  重开，`actions=(9,7)`、EEF observation、initial/state tree、`seed=20260826`、
  `success=true` 和 `num_samples=9` 全部通过校验。
- reset 后开始第二个 episode，经真实 ROS B 放弃；再次重开时仍只有 `demo_0`，证明 B 不会
  写入失败或未确认示教。门禁标志为 `RM75_COLLECTION_RUNTIME_OK`。
- HDF5 采用官方 recorder 布局 `obs/eef_pos`、`obs/eef_quat`，不是环境运行时字典的
  `policy` group 路径。生成文件位于 `outputs/datasets/`，不进入 Git。
- 自定义速度 IK 的 `q_ref/previous_target` 随 initial state 保存并在 replay `reset_to` 后恢复。
  9 mm 移动回放 9 步通过：pose/position 最大误差 `0.001316 rad`，速度最大误差
  `0.015853 rad/s`，门禁分别为 `0.01/0.02`；标志为 `RM75_COLLECTION_REPLAY_OK`。

## 2026-08-27：VR 下行、无时限持位与 B 重连修复

- 从用户日志定位到 stale 输入每约 30 s 触发 TIMEOUT reset；同时复现浏览器重连后的
  `seq=1` 与旧会话重复，导致第一次 B 被 latch 吞掉。runtime 现关闭所有自动 termination，
  stale 只进入 PAUSED；ROS A/B 每条消息独立消费。
- 原 link4 mesh collider 下行时接触力约 `380 N`；半径 `0.022 m` Capsule 仍有约 `237 N`，
  只能下降 `0.137671 m`。最终 runtime layer 使用半径 `0.012 m`、柱段高 `0.01 m` Capsule。
- 最终进程间 ROS live 请求下降 `0.15 m`，实测 `0.150481 m`，末端目标误差
  `0.000522 m`，link1..7 接触力均为 0，Jacobian 最小奇异值 `0.1240`；停发输入 2 s 后
  漂移 `0.0000043 m`、状态 PAUSED、reset_count 不变。
- 同一 live 测试随后两次发送完全相同的 B `seq=1`，reset_count 从 1 到 3，两次均生效。
- 自动门禁另保持下移姿态 35 s 仿真时间，确认没有 episode 时限或隐式 reset。
- 派生镜像重建为 `sha256:7ce1095a89cb...`；镜像内场景层、VR/Mimic validator、ROS Jazzy
  import/launch 和 Mink 1.1.0 runtime 全部通过。

## 2026-08-27：reset-only 七轴静止保持修复

- 原 runtime 无 VR 输入静置 10 s 时末端漂移 `0.180 mm`，但冗余关节最大漂移
  `0.060495 rad`；直接读取 v003，七轴 drive stiffness/damping 仍为 `600000/60000`。
- 锁存最后末端目标，并给七轴 D-IK 加入投影到 Jacobian 零空间的 `work_ready` 姿态正则；
  修复后 200 action step 的末端最大漂移 `0.181473 mm`、任一臂关节最大漂移
  `0.000764 rad`。
- 随后连续 10 个 ROS B reset 全部通过，11 次 audit 的 EEF、手柄和关节 reset 最大误差均
  为 `0.0`；单 writer、Grip 重武装和 Recorder=off 边界保持不变。
- 保留 `SimulationApp` fast shutdown 以规避 Isaac 5.1 慢退出阶段的 GUI 回调段错误；同时在
  `APP.close()` 前增加进程级异常边界，自动门禁异常会打印 traceback 并返回真实失败，
  不再出现缺少成功标记却以 0 退出的假阳性。
- 派生镜像重建为 `sha256:905b5eed7eb1...`，镜像内 VR、Mimic 契约和 Mink runtime 门禁
  全部通过。

## 2026-08-27：自动化采集 reset-only 门禁

- 新入口自动加载 v003、自动启动 timeline 并固定 reset 到 `work_ready`，不需要手工打开 USD
  或点 Play；采集 launch 只启动 Quest mapper，不启动 Mink/trajectory 控制链。
- 无头测试经 ROS `/isaac_vr/collection/abort` 连续执行 10 个 B reset，累计 11 次 reset
  audit；EEF、冰壶 pose 和 15-DOF joint position 最大误差均为 `0.0`。
- reset 后 Grip release→re-press 门禁通过；旧 Grip 或一直按住的 Grip 不能继续动作。
- runtime 的 Recorder active terms 为 0；ROS 图无 `/rm75/joint_target`、trajectory 和
  `/joint_command` publisher，单 articulation writer 门禁通过。
- 派生镜像 `sha256:ed91c4ccd8c7...` 重建成功；运行节点实读 `translation_scale=1.0` 和标准
  `/isaac_vr/right_gripper_position`，reset-only 节点图只有 `isaac_vr_control_node` 与
  `rm75_vr_reset_runtime`。Quest B 的真人按键与 GUI 画面仍待操作者验收。

## 2026-08-27：VR 控制修复与 v003 执行端门禁

- 重建 `fasim-isaac:5.1.0-rm75-lab232` 成功；构建内实际通过系统 `rclpy` import、
  `ros2 launch --help`、VR 协议门禁、Mimic 契约和 Mink 1.1.0 零误差 runtime。
- v003 无头 ROS 2 Bridge → JointTrajectory backend → `/joint_command` → PhysX 闭环通过；
  15 DOF 名称正确，`joint1` 实际变化 `0.080183 rad`，`gripper_joint` 实际变化
  `0.299978`，证明臂和夹爪执行端有效。
- 无 ROS 命令时 v003 连续 600 帧保持 `work_ready`；USD 末端和 Mink planning tool 在三组
  关节姿态下位置误差约 `1e-7 m`、四元数绝对点积约 `1.0`。
- 55 个 host 单元测试通过，覆盖逐关节 watchdog、超时保持、e-stop 单次捕获、
  gripper-only 立即合并和 WebXR viewer yaw 标定。
- 上述自动门禁不能代替 GUI/Quest live 验收；本轮继续执行了以下现场门禁。
- GUI Play 后追加 live 门禁：10 秒内 `/joint_states` 568 帧、`/joint_command` 353 帧，
  七轴与夹爪的 span/首尾误差均为 `0`；排除 `0.20 s` watchdog 宽限后，gripper-only
  停止段 span 为 `0.0012`，七轴最大扰动 `0.0001 rad`。
- Quest 新页面收到 700 帧手柄位姿和 29 条 Trigger 夹爪目标，目标覆盖 `0.0~0.85`，
  PhysX 夹爪反馈覆盖 `0.0~0.8575`；输入年龄约 `5.5 ms`，本机处理延迟最大约
  `11.2 ms`。Trigger live 通过；操作者随后确认三轴方向基本正确。
- 针对“不跟手”新增 VR-only 低延迟 profile：离线控制核心中机械臂 `0.5 rad` 的 95%
  响应由约 `0.48 s` 降至 `0.24 s`，夹爪 `0.85` 全行程由约 `0.63 s` 降至约
  `0.30 s`。派生镜像 `sha256:5778705a...` 重建成功，运行节点实读参数为轨迹时域
  `10 ms`、加速度 `24~32/48 rad/s²`、mapper 平滑 `6/8 ms`、Trigger 间隔 `30 ms`；
  Quest 主观跟手感仍需复测。

## 2026-08-27：本机 GUI 双模式入口

- `run_isaac_gui.sh` 的 local X11 模式完成真实启动，日志到 `Isaac Sim Full Version
  5.1.0-rc.19` 和 `app ready`；用户随后主动退出，不是崩溃或 OOM。
- local 空 Stage 运行时 GPU 总占用约 2,302 MiB，启动前约 577 MiB；尚未加载 v003、相机
  或 ROS/VR 栈，不能外推完整采集显存。
- 默认 UI 降为 `1280×720`，保留显式 webrtc 模式；UI/流尺寸不修改双相机 RenderProduct。
- Kit 日志挂载改到真实写入目录 `/home/ubuntu/.nvidia-omniverse/logs`，便于 `--rm` 容器退出
  后继续审计。

## 2026-08-26：4060 Ti 运行基准

- 本机 GPU：RTX 4060 Ti 8 GB；工作区 `/storage1t/isaac_sim`。
- 派生镜像 `fasim-isaac:5.1.0-rm75-lab232` 已包含 Isaac Lab 2.3.2、Mimic 1.0.16、
  Robomimic 0.4.0 和当前 ROS 2/Mink 包。
- v003 manager 完成 100 次同 seed reset 和 2 次 action step；EEF、手柄和 joint reset
  最大误差为 0，两路过滤 ContactSensor 张量为 `(1,1,1,3)`。
- state-only headless 采样峰值显存约 4,617 MiB、剩余约 3,178 MiB。
- 该验证不覆盖 local GUI 场景、Quest、双相机写盘或 Mimic 生成。

## 2026-08-25：场景、VR 协议和采集契约

- v003 冻结 `work_ready`、RM75 基座 `+X 0.05 m`、场景 `720×640` 和腕部 `225×225`；
  两张样图已做人工像素检查。
- VRP1 84-byte 协议加入右 A/B 按下沿序号，完成首帧基线、长按去重、回绕和页面重载测试。
- `CollectionStateMachine` 冻结 A 成功提交、B 放弃、保存失败保留和写盘成功后 reset。
- HDF5 schema 单测完成临时文件创建、flush、重开、attributes 和 shape 校验；正式
  RecorderManager adapter 和回放仍待实现。

## 下一条日志的写入条件

只在完成一个有意义的 live 或数据门禁后追加：Quest 全链、真实抓持校准、Recorder HDF5
回放、双相机显存，或 Mimic 小批生成。普通重复启动不写日志。
