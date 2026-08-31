# 06 故障排查与恢复

先保留现场和日志，再做与故障直接对应的检查。不要删除 outputs、修改 success、放宽
formal gate 或用第二套控制链绕过问题。

## 常见故障

| 症状 | 处理 |
| --- | --- |
| `ACCEPT_EULA`、镜像或 GPU 检查失败 | 在本机确认 EULA、`docker image inspect` 和 `nvidia-smi`；不重建基础镜像 |
| 场景或 D2A manifest 缺失 | 先按 [`01 环境基线`](01_environment_setup.md) 检查路径和 `d2a_reset_scan.json`，不要重扫已冻结区域 |
| 容器名或 8080/8443 被占用 | 查看占用者并停止/改名；一键入口只拒绝冲突，不杀外部进程 |
| Quest 页面能开但没有动作 | 确认 mapper 日志、最新 WebSocket 会话、右手模式和 reset 后 Grip release→press；不要启动 Mink/trajectory |
| 松 Grip/断流后末端漂移 | 立即停止 live；runtime 应锁存最后 EEF target。保留 runtime/mapper log，检查单 writer 和 watchdog |
| B 后仍能动作 | 需要新的 Grip release→press；检查 B 序号、mapper 会话和 `RM75_VR_RESET_COMPLETE` |
| A 没有导出 | 不 reset、不清 buffer；查看 `RM75_COLLECTION_EXPORT_*`、Recorder flush/reopen 错误和 manifest |
| S2 拒绝 source | 这是预期 fail-closed。确认 manifest 是真人 `vr_teleop_source`，不是 `runtime_reset_gate` 或 scripted |
| artifact pair 不完整 | 不手工补 JSON、不覆盖 HDF5；修复外部运行后用新 tag，或仅对已完整分片使用 `--resume` |
| replay formal failure | 保留报告并停止批量扩展；不修改 success、不调 controller 伪造通过，按 `problem_log.md` 记录 |
| 视频/相机验收失败 | 先看 global/scene/wrist 真实像素和视频报告；不能用 Prim 位姿、数组非空或旧 MP4 代替 |

## 日志和恢复

S1 日志位于 `outputs/logs/rm75_vr_<tag>.*.log`；S2/S3 的 Python/Docker 标准输出应由调用终端
保留。运行状态、选择 provenance 和历史故障分别写入：

- [`docs/run_log.md`](../run_log.md)
- [`docs/problem_log.md`](../problem_log.md)
- [`docs/plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md`](../plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md)

对于 S2/S3，只有完整且通过 validator 的 artifact 才可 `--resume`；缺失分片可以续跑，完整
输出不可静默覆盖。S1 没有续采集开关，失败后保留现场并使用新 tag 重新启动。

## 停止条件

出现黑屏、OOM、持续低控制频率、EEF frame/安装偏移不一致、外部 articulation writer、
A 后 flush/reopen 失败或一条 source 无法回放时，停止后续数据生成并保存证据。没有真人 Quest
时停在 P5/D3B，不把 synthetic/scripted 结果升级为 `vr_teleop`。

官方版本和 API 入口见 [`01 环境基线`](01_environment_setup.md) 与
[`04 Mimic pipeline`](04_mimic_pipeline.md)。
