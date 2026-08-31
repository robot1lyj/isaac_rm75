# 当前风险与防复发约束

本文件只记录影响当前交付的风险和已解决问题的防复发要求。

## OPEN-01 Quest 全流程尚未验证

- reset、Recorder 和来源映射已通过自动化工程验证，但尚无本轮正式 Quest source。
- 自动轨迹和自动接口测试数据不得标记为 `source_kind=vr_teleop`。
- 关闭条件：至少 10 条成功 source、5 个 reset、3 条 source 回放，并完成该数据的 Mimic
  100 条扩增与视频检查。

## KNOWN-01 接触任务回放存在物理敏感性

- 已生成批次的固定抽样结果为 `9/10`；`demo_83` 使用相同参数连续三次未达到物理成功条件。
- 第二段交付视频选用已通过正式物理回放且与 `demo_77` 目标位置分离的 `demo_69`。
- 未修改任务成功条件、控制器或 100 条数据。后续保持逐 demo 独立 Isaac 进程，并保留失败
  报告，不以调整验证条件换取满分结果。

## RESOLVED-01 USD 外部依赖影响新机器复现

- 正式场景、reset 配置和最小 USD 引用闭包已纳入 Git；新机器不依赖外部 USD 子模块。
- 防复发：正式场景只使用相对引用；新增依赖必须进入 `assets/` 或 `robots/`，并执行
  `ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh`。

## RESOLVED-02 Reset 区域与来源映射

- reset 区域固定为 `Δx=[-15,+15] mm`、`Δy=[-15,0] mm`，9 个 source 锚点全部通过。
- Quest 遥操作和自动轨迹共用 reset 契约，Mimic target 使用独立随机种子连续采样。
- 生产运行不依赖本机绝对输出路径或失败数据文件。
