# 运行与验收日志

本文件只保留当前可交付结论；过程细节由 Git 历史和本机 `outputs/` 追溯。

## 2026-08-31：GitHub 交付收尾

- 正式场景、夹爪、冰壶、Scout、相机与 production reset 清单迁入
  `assets/rm75_curling/`；六个 USD 与原正式产物逐字节一致。
- 完整 `robots` 子模块约 531 MB 收敛为 16 个实际依赖约 36 MB；环境子模块和其他机器人
  USD 已移除，正式场景在干净主仓库中可独立解析。
- 删除旧场景构建、旧 collection replay、旧 ROS smoke 和通用仓库脚本；保留 VR、scripted、
  Mimic、replay、validator 三条当前调用链。
- 文档经过信息架构、路径/命令和链接三轮审校；README 只路由 00～06 核心文档，交接教程
  覆盖镜像 `save/load`、GitHub clone 和新机验收。

验证结果：

- 全仓库 unittest：`113/113`；所有 shell 语法和三个入口 `--help` 通过。
- `validate_rm75_image.py`、`validate_isaac_vr.py`、`validate_rm75_curling_mimic.py` 通过。
- `validate_rm75_assets.sh` 在 Isaac Sim 5.1 中通过核心、物理/ROS 2、work-ready 与双相机门禁。
- 新路径 headless reset-only：2/2 reset 成功，最大 stone 位置/旋转误差约
  `0.715 mm / 0.000691 rad`，10 秒持位、Grip 重武装和 sole writer 通过。
- 已查看真实全局和腕部 RGB：Scout、RM75、OmniPicker、黄色把手与任务区可见，无黑屏或
  异常裁剪。
- D2C `verify-batch --resume`：100 条、100 个不同 target XY、抽样 physical replay `9/10`、
  `demo_77/demo_69` 两段视频通过；没有重跑或修改数据。

## 已完成工程链

- scripted：source 1→10 → official annotation → Mimic 1→10→100 → replay/video/validator。
- VR 接口：production reset、60 Hz 5-term Recorder、A 保存、B 放弃、Grip 重武装、
  `vr_teleop` provenance 与一键采集/下游入口。
- 数据防伪：`runtime_reset_gate` 和 `scripted` 不能改标进入 VR 主线；manifest 必须与 HDF5
  demo/reset/seed 一一对应。

## 尚待真人现场

真人 Quest 至少 10 条成功 source、至少 5 个 reset、3 条 source replay，再用该
`source_kind=vr_teleop` 数据完成 Mimic 1→10→100。完成前交付等级是 L1，不宣称 L2。
