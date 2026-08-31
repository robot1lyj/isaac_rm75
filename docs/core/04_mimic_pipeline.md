# 04 Mimic 数据处理

本流程接收已完成的 Quest 遥操作或自动轨迹 source，并执行官方标注、Mimic 扩增、物理回放、
视频生成和批量检查。公共调度器为 `scripts/run_rm75_mimicgen_pipeline.sh`。

这里的 source 是输入的原始示教数据，target 是 Mimic 生成的新轨迹；`stage` 表示数据处理
阶段，`source_kind` 表示实际采集方式。`datagen_info` 是 Isaac Lab 为 Mimic 轨迹生成保存的
对象相对位姿等标注信息；state-only 表示只记录状态和动作、不启用 RGB 图像。

## 1. 来源入口

| 数据来源 | 入口 | 必需来源字段 |
| --- | --- | --- |
| Quest 遥操作 | `run_rm75_vr_to_mimic.sh` | `stage=vr_teleop_source`、`source_kind=vr_teleop` |
| 自动轨迹采集 | `run_rm75_scripted_to_mimic.sh` | `stage=scripted_source`、`source_kind=scripted` |

入口在启动容器前检查 HDF5 数量、demo 名称、成功标记、reset 样本、偏移、随机种子和 manifest
映射。缺少映射、来源不符或文件不完整时拒绝继续处理。

## 2. 处理顺序

```text
source
  → Isaac Lab 官方标注（datagen_info）
  → Mimic 1 条
  → Mimic 10 条
  → Mimic 指定数量
  → 物理抽样回放与两段全局视角视频
  → 批量校验报告
```

Quest 遥操作数据入口：

```bash
./scripts/run_rm75_vr_to_mimic.sh \
  --source outputs/datasets/rm75_vr_<tag>.hdf5 \
  --manifest outputs/datasets/rm75_vr_<tag>.json \
  --count 100 --resume
```

自动轨迹数据入口：

```bash
./scripts/run_rm75_scripted_to_mimic.sh \
  --tag scripted_001 --count 100 --resume
```

官方 DataGenerator（Isaac Lab 的轨迹生成组件）负责对象相对变换、轨迹生成和成功导出。项目合并脚本只复制已通过校验的
HDF5 group，不离线合成 action、state 或 `datagen_info`。

## 3. 数据与回放契约

- action、state、观测、末端目标和控制器状态在同一次 60 Hz `env.step()` 边界记录；
- source 回放使用严格的状态与速度比较；
- Mimic 生成数据从 reset 状态开始，并使用正式物理成功条件验证；
- source 与 target 使用独立随机种子，target 在已验证 reset 区域内采样；
- RGB 记录应在 state-only 数据链通过后逐级启用，不改变 episode 语义。

## 4. 产物与恢复

```text
pipeline_generated_<N>_<tag>.hdf5/.json
pipeline_generated_<N>_<tag>.sample_selection.json
pipeline_generated_<N>_<tag>.sample.replay.json
pipeline_generated_<N>_<tag>.video_selection.json
pipeline_generated_<N>_<tag>_video_reports/demo_*.json
outputs/videos/rm75_mimic/<tag>/demo_*.mp4
pipeline_generated_<N>_<tag>.summary.json
```

`--resume` 仅跳过成对存在且验证通过的产物。不完整文件、来源不匹配或已存在的完整输出不会
被自动覆盖。所有生成文件位于 `outputs/` 或 `.cache/`，不进入 Git。

## 官方依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic Data Generation API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 Mimic Environment API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.envs.html)
