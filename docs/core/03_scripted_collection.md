# 03 自动轨迹采集验证路径

自动轨迹路径用于验证 reset、采集、Mimic 扩增、回放和检查接口。该路径不代表 Quest 遥操作
数据，所有输出固定标记为 `source_kind=scripted`。

## 1. 运行

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_scripted_to_mimic.sh \
  --tag scripted_001 --count 100 --resume
```

入口读取生产 reset 配置 `assets/rm75_curling/d2a_reset_scan.json` 的 9 个 reset 锚点。`D2A`
是本项目内部“reset 区域扫描与冻结”的历史阶段编号，文件名中的 `d2a` 为兼容既有脚本保留，
不是使用者需要执行的阶段。入口依次执行 source
采集、官方标注、Mimic 1 条、10 条和指定数量扩增。`--resume` 只复用已完整并通过校验的
产物；新运行不得覆盖同名文件。参数见：

```bash
./scripts/run_rm75_scripted_to_mimic.sh --help
```

## 2. 运行约束

- source reset 区域为 `Δx=[-15,+15] mm`、`Δy=[-15,0] mm`，使用 9 个固定锚点；
- Mimic 目标位置使用独立随机种子在相同区域内连续采样；
- 轨迹根据 reset 后实时读取的手柄与末端位姿生成；
- 每个 Isaac 生成或回放单元使用独立进程，隔离 PhysX 接触历史；
- 成功条件、控制参数、失败原因和来源字段不得为通过批量指标而修改。

## 3. 输出

```text
outputs/datasets/rm75_mimic/pipeline_source_*_scripted_<tag>.hdf5/json
outputs/datasets/rm75_mimic/pipeline_annotated_ten_scripted_<tag>.hdf5/json
outputs/datasets/rm75_mimic/pipeline_generated_<N>_scripted_<tag>.hdf5/json
outputs/datasets/rm75_mimic/pipeline_generated_<N>_scripted_<tag>.summary.json
outputs/videos/rm75_mimic/scripted_<tag>/
```

以上文件均为本地可再生产物，不进入 Git。字段和验证规则见
[`04_mimic_pipeline.md`](04_mimic_pipeline.md) 与
[`05_validation_delivery.md`](05_validation_delivery.md)。
