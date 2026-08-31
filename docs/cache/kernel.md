# 核心记忆

新会话先读 `AGENTS.md`、本文件和 `context_index.md` 指向的一个 mode。

## 当前产品

- 纯虚拟固定 Scout Mini + RM75 + OmniPicker + D405 冰壶手柄场景；Scout 不移动，第一阶段只夹住并稳定保持把手。
- 唯一运行基准：本机 RTX 4060 Ti 8 GB、`/storage1t/isaac_sim`、`fasim-isaac:5.1.0-rm75-lab232`。
- 正式场景：`assets/rm75_curling/RM75_scout_curling_scene_v003.usd`；运行层：`scenes/rm75_curling_runtime.usda`。
- `robots/` 仅含当前场景的 16 个 RM75、OmniPicker、D405/D415 依赖；没有外部 USD 子模块。
- production reset：`assets/rm75_curling/d2a_reset_scan.json`，9 个 anchors，`Δx=[-15,+15] mm`、`Δy=[-15,0] mm`。

## 主线与状态

- 正式主线：真人 Quest → VR Recorder `source_kind=vr_teleop` → annotation → Mimic 1/10/N → replay/video。
- 辅助主线：scripted source → 同一 Mimic 下游；永远标记 `source_kind=scripted`，只用于 smoke、回归和演示。
- scripted 100 条已完成：191 attempts、100 个不同 XY、抽样 physical replay `9/10`、两个视频通过。
- VR reset、5-term Recorder、A/B、provenance 和三个一键入口已完成自动门禁。
- 尚未完成：真人 Quest 至少 10 条/5 reset，以及真实 VR source 的 Mimic 100 条；完成前不得宣称 L2。

## 运行硬边界

- 正式采集只允许 `isaac_vr mapper → Isaac Lab action/PhysX`；环境是唯一 articulation writer，不并行启动 Mink/trajectory。
- reset 后必须 Grip release→press；断流只 PAUSE 并锁存目标；A 成功写盘后 reset，B 放弃后 reset。
- 数据以 60 Hz 同步 `env.step()` 记录；不经 DDS 拼接 action/state/observation。
- 相机验收必须查看真实 RGB，并由全局视角确认夹爪、黄色把手和任务区。
- `outputs/`、`.cache/`、HDF5、视频、截图、日志和权重不提交。

## 完成与写回

1. 只做与当前风险对应的验证，再运行 `git diff --check`。
2. 一个完整改动一个中文提交，作者 `linyongjia <991348580@qq.com>`。
3. 唯一远程 `git@github.com:robot1lyj/isaac_rm75.git`，正常推送 `origin/main`。
4. 稳定事实写 `PROJECT_SETUP.md`；问题写 `problem_log.md`；重要验证写 `run_log.md`。
5. 结束前检查 Git 状态、最近提交、文档链接和记忆预算。
