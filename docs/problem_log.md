# 当前问题与防复发

只记录仍会影响交付或容易复发的问题；已删除的实现细节从 Git 历史追溯。

## OPEN-01 真人 Quest/L2 尚未验收

- 自动 reset、Recorder 和 provenance 已通过，但当前没有真人 Quest source。
- scripted 与 synthetic 数据不得改成 `source_kind=vr_teleop`。
- 放行条件：至少 10 条成功 source、5 个 reset、3 条 source replay，再完成 VR→Mimic 100 条。

## KNOWN-01 接触任务回放具有物理敏感性

- D2C 固定抽样为 `9/10`；`demo_83` 曾按相同参数连续三次 formal physical failure。
- 已保留失败事实并改用已有正式回放成功、与 `demo_77` 距离足够的 `demo_69` 作为第二视频；
  最终 batch gate 通过，未改 success、控制器或 100 条数据。
- source、annotation、generation 和 replay 继续保持逐 demo 独立 Isaac 进程；不能为追求
  `10/10` 放宽成功条件或手工补报告。

## RESOLVED-01 USD 外部依赖导致新机不可复现

- 原正式场景和 D2A 清单位于被忽略的 `outputs/`，机器人依赖来自包含大量无关资产的子模块。
- 已把正式资产与最小引用闭包纳入 Git，并用 Isaac Sim 5.1 完整加载验证；新机不再需要 USD
  子模块或额外资产包。
- 防复发：正式 USD 只使用相对引用；新增引用必须进入 `assets/`/`robots/` 最小闭包并执行
  `ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh`。

## RESOLVED-02 D2A 冻结与 provenance

- production region 固定为 `Δx=[-15,+15] mm、Δy=[-15,0] mm`，实测 `14/15`，source anchors
  `9/9`；正式精简清单位于 `assets/rm75_curling/d2a_reset_scan.json`。
- VR 与 scripted 共用同一 9-anchor reset 契约，但 target 使用独立 seed 连续采样。
- 不重扫已冻结区域，不用本机绝对路径或失败数据文件作为 runtime 依赖。
