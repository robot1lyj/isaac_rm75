# 03 Scripted source 辅助路径

scripted 路径是无人测试、回归和演示用的工程代理，不是真人 VR 示教，也不能宣称 L2。
它和正式 VR 路径共用 reset event、Recorder/annotation、Mimic DataGenerator、replay 和
validator，但 manifest 永远保持 `source_kind=scripted`。

## 一键运行

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_scripted_to_mimic.sh --tag d2e --count 100 --resume
```

`--resume` 可省略；新 tag 会拒绝覆盖已有文件。入口固定读取
`outputs/datasets/rm75_mimic/d2a_reset_scan.json` 的完成状态和 9 个 source anchors，按
`source → annotation → Mimic 1 → Mimic 10 → Mimic N` 调度。不会重扫 D2A、修改 success、
调抓取参数或建立第二套 pipeline。参数说明：

```bash
./scripts/run_rm75_scripted_to_mimic.sh --help
```

## 适用边界

- 任务仍只有 `grasp_handle`：闭合夹爪并稳定保持，不推动、不抬起冰壶。
- source reset 使用冻结区域 `Δx=[-15,+15] mm、Δy=[-15,0] mm` 的 9 个 anchors。
- Mimic target 使用独立 seed 在同一 production region 内连续采样；目标不应退化成固定点。
- 每个 Isaac 生成/回放单元保持进程隔离，避免本场景 PhysX 接触历史跨 demo 污染。
- 输出、失败原因、attempt counters 和 selected source provenance 都留在 manifest。

该路径已有 D2B `1→10`、D2C `100` 条成功数据和批量视频门禁；它证明工程流程可执行，
不证明真人示教分布或策略训练有效性。

## 输出

```text
outputs/datasets/rm75_mimic/pipeline_source_*_scripted_<tag>.hdf5/json
outputs/datasets/rm75_mimic/pipeline_annotated_ten_scripted_<tag>.hdf5/json
outputs/datasets/rm75_mimic/pipeline_generated_<N>_scripted_<tag>.hdf5/json
outputs/datasets/rm75_mimic/pipeline_generated_<N>_scripted_<tag>.summary.json
outputs/videos/rm75_mimic/scripted_<tag>/
```

这些都是本机可再生产物，不提交 Git。完整数据字段和回放规则见
[`04 Mimic pipeline`](04_mimic_pipeline.md)，验收等级见
[`05 验收与交付`](05_validation_delivery.md)。
