# 核心记忆

新会话先读 `AGENTS.md`、本文件和 `context_index.md` 指向的一个 mode。

## 产品与环境

- 固定 Scout Mini + RM75 + OmniPicker + D405 冰壶手柄仿真；Scout 不移动，任务为夹持并稳定保持手柄。
- 已验证基准：RTX 4060 Ti 8 GB、`/storage1t/isaac_sim`、`fasim-isaac:5.1.0-rm75-lab232`。
- 正式场景：`assets/rm75_curling/RM75_scout_curling_scene_v003.usd`；运行层：`scenes/rm75_curling_runtime.usda`。
- `robots/` 只保留正式场景依赖；无外部 USD 子模块。
- reset 配置：`assets/rm75_curling/d2a_reset_scan.json`，9 个锚点，`Δx=[-15,+15] mm`、`Δy=[-15,0] mm`。

## 路径与状态

- 正式路径：Quest → `vr_teleop` source → 标注 → Mimic 1/10/N → 回放和视频。
- 验证路径：自动轨迹 → `scripted` source → 共用 Mimic 下游，不替代 Quest 数据。
- 自动轨迹 100 条已完成：191 次尝试、100 个不同 XY、物理抽样 `9/10`、两段视频通过。
- VR reset、五项 Recorder、A/B、来源校验和三个统一入口已通过自动化工程验证。
- 待现场：至少 10 条 Quest source、至少 5 个 reset，以及该数据的 Mimic 100 条扩增。

## 运行约束

- 正式采集仅允许 `isaac_vr mapper → Isaac Lab action/PhysX`；环境是唯一 articulation writer。
- reset 后必须 Grip 松开再按下；输入中断时暂停并锁存目标；A 保存后 reset，B 放弃后 reset。
- 数据以 60 Hz 同步 `env.step()` 记录，不通过 DDS 拼接 action、state 和 observation。
- 相机验证必须查看真实 RGB，并由全局视角确认夹爪、黄色手柄和任务区。
- `outputs/`、`.cache/`、数据集、视频、截图、日志、权重和镜像归档不提交。

## 完成与写回

1. 执行与风险直接相关的验证和 `git diff --check`。
2. 一个完整改动对应一个中文提交，作者 `linyongjia <991348580@qq.com>`。
3. 唯一远程 `git@github.com:robot1lyj/isaac_rm75.git`，正常推送 `origin/main`。
4. 稳定事实写 `PROJECT_SETUP.md`；问题写 `problem_log.md`；有效验证写 `run_log.md`。
5. 结束前检查 Git 状态、最近提交、文档链接和记忆行数。
