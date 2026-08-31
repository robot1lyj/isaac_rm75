# 04 Mimic pipeline

本页定义两种 source 的共同下游。底层实现是
`scripts/run_rm75_mimicgen_pipeline.sh` 及其 Python annotation、DataGenerator、merge、
replay 和 batch validator；三个一键入口只负责来源约束和阶段编排。

## 路径和来源

| source | 入口 | manifest 必须标记 | 用途 |
| --- | --- | --- | --- |
| 真人 Quest Recorder | `run_rm75_vr_to_mimic.sh` | `stage=vr_teleop_source`, `source_kind=vr_teleop` | 最终 VR→Mimic 主线 |
| 仿真 scripted source | `run_rm75_scripted_to_mimic.sh` | `stage=scripted_source`, `source_kind=scripted` | smoke、回归、演示 |

source validator 还会检查 demo 名称、成功标记、HDF5 数量、reset sample、offset、seed 和
`dataset_file` 一一对应。`runtime_reset_gate`、缺映射或 seed/offset 不一致会 fail closed；
不能通过改 JSON 把 synthetic 数据升级为 VR。

## 固定阶段

```text
source
  → official annotation（同步 env.step，生成 datagen_info）
  → Mimic 1
  → Mimic 10（独立进程分片后合并）
  → Mimic N（独立 target reset/seed）
  → sample physical replay + 两个 global scene 视频
  → batch validator
```

VR source 使用：

```bash
./scripts/run_rm75_vr_to_mimic.sh \
  --source outputs/datasets/rm75_vr_<tag>.hdf5 \
  --manifest outputs/datasets/rm75_vr_<tag>.json \
  --count 100 --resume
```

该入口在启动 Isaac/Docker 前验证 `source_kind=vr_teleop`；当前没有真人 source 时，
只能做 CLI、拒绝边界和 host fixture，不能伪造端到端成功。

scripted source 使用：

```bash
./scripts/run_rm75_scripted_to_mimic.sh --tag <tag> --count 100 --resume
```

两条入口都把 target seed 与 source seed 分开，target 从 D2A 冻结 production region 连续采样。
官方 DataGenerator 负责对象相对变换、轨迹生成和成功导出；项目 merge 工具只复制已验证的
HDF5 group，不离线合成 action/state/datagen_info。

## 数据与回放

首批 source/annotation/generated 以 state-only 为基线：7D relative action、physics、EEF
target 和 controller state 按 60 Hz 同步记录。generated replay 使用显式
`physical-success-only`，仍要求从 reset、保留 reset object state、重编码 target 和正式
success；source replay 继续使用严格 state/velocity gate。双 RGB 只能在 state-only 通过后
逐级启用，不能改变 episode 语义或绕过相机像素验收。

每个 N 产物包含：

```text
pipeline_generated_<N>_<tag>.hdf5/.json
pipeline_generated_<N>_<tag>.sample_selection.json
pipeline_generated_<N>_<tag>.sample.replay.json
pipeline_generated_<N>_<tag>.video_selection.json
pipeline_generated_<N>_<tag>_video_reports/demo_*.json
outputs/videos/rm75_mimic/<tag>/demo_*.mp4
pipeline_generated_<N>_<tag>.summary.json
```

完整 artifact pair 可用 `--resume` 校验并跳过；不完整 pair、已有完整输出或不匹配 provenance
不会被静默覆盖。`outputs/` 和 `.cache/` 始终属于本机再生产物。

## 官方依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 ManagerBasedRLMimicEnv API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html)
