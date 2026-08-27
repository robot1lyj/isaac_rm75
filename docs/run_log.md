# 运行与验收日志

当前文件只保留本机 4060 Ti 主线的有效验证。旧阶段的精确记录由 Git 历史追溯。

## 2026-08-27：本机 GUI 双模式入口

- `run_isaac_gui.sh` 的 local X11 模式完成真实启动，日志到 `Isaac Sim Full Version
  5.1.0-rc.19` 和 `app ready`；用户随后主动退出，不是崩溃或 OOM。
- local 空 Stage 运行时 GPU 总占用约 2,302 MiB，启动前约 577 MiB；尚未加载 v003、相机
  或 ROS/VR 栈，不能外推完整采集显存。
- 默认 UI 降为 `1280×720`，保留显式 webrtc 模式；UI/流尺寸不修改双相机 RenderProduct。
- Kit 日志挂载改到真实写入目录 `/home/ubuntu/.nvidia-omniverse/logs`，便于 `--rm` 容器退出
  后继续审计。

## 2026-08-26：4060 Ti 运行基准

- 本机 GPU：RTX 4060 Ti 8 GB；工作区 `/storage1t/isaac_sim`。
- 派生镜像 `fasim-isaac:5.1.0-rm75-lab232` 已包含 Isaac Lab 2.3.2、Mimic 1.0.16、
  Robomimic 0.4.0 和当前 ROS 2/Mink 包。
- v003 manager 完成 100 次同 seed reset 和 2 次 action step；EEF、手柄和 joint reset
  最大误差为 0，两路过滤 ContactSensor 张量为 `(1,1,1,3)`。
- state-only headless 采样峰值显存约 4,617 MiB、剩余约 3,178 MiB。
- 该验证不覆盖 local GUI 场景、Quest、双相机写盘或 Mimic 生成。

## 2026-08-25：场景、VR 协议和采集契约

- v003 冻结 `work_ready`、RM75 基座 `+X 0.05 m`、场景 `720×640` 和腕部 `225×225`；
  两张样图已做人工像素检查。
- VRP1 84-byte 协议加入右 A/B 按下沿序号，完成首帧基线、长按去重、回绕和页面重载测试。
- `CollectionStateMachine` 冻结 A 成功提交、B 放弃、保存失败保留和写盘成功后 reset。
- HDF5 schema 单测完成临时文件创建、flush、重开、attributes 和 shape 校验；正式
  RecorderManager adapter 和回放仍待实现。

## 下一条日志的写入条件

只在完成一个有意义的 live 或数据门禁后追加：Quest 全链、真实抓持校准、Recorder HDF5
回放、双相机显存，或 Mimic 小批生成。普通重复启动不写日志。
