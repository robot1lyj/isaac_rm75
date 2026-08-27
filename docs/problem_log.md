# 当前问题与防复发

本文只保留会影响 4060 Ti VR 采集和后续 Mimic 的问题。旧环境事故由 Git 历史追溯。

## MEM-20260826-01 8 GB 显存边界尚未完整验证

- 状态：开放。
- 事实：单环境 state-only headless manager 峰值约 4,617 MiB；尚未叠加 local GUI 场景、双
  RGB 和 Recorder。
- 风险：一次开启全部功能可能黑屏、OOM 或让控制周期失稳。
- 防复发：按 state-only → local 空 Stage → v003 → 腕部 → 双相机 → Recorder 逐级记录；每级
  失败即回退，不用“场景小”推断显存足够。
- WebRTC 保留为独立可选门禁，不与本机采集默认链混测。

## DATA-20260825-01 Recorder 尚未接入正式 runtime

- 状态：开放。
- 已有：离线状态机、A/B latch、HDF5 schema 和临时重开单测。
- 缺口：ROS event callback、RecorderManager adapter、正式 flush/reopen/replay。
- 防复发：A 不能直接 reset；文件写入和重开校验失败时保留场景与 buffer。

## PHYS-20260825-01 抓持阈值和禁止碰撞未 live 标定

- 状态：开放。
- 已有：双指过滤 ContactSensor 与连续 10 步质量逻辑。
- 缺口：真实指力阈值、底盘/地面禁止碰撞传感器、慢速穿模检查。
- 防复发：质量信号只作提示和审计，成功仍由操作者 A；未标定前不扩大采集。

## VR-20260824-01 不应自行引入 HTTPS

- 状态：已修正。
- 根因：把浏览器安全上下文要求误当成项目必须生成证书。
- 修复：保留参考项目的 HTTP `8080` 和直接 WebSocket `8443`，不生成 crt/key；需要时只
  对精确的局域网 HTTP origin 设置 Quest 浏览器可信例外。
- 防复发：协议或安全层变化必须先与上游实现和用户要求对照。

## USD-20260815-01 无效 Prim 与碰撞代理误认

- 状态：已有处理流程。
- 症状：启用碰撞显示后看似出现额外夹爪零件；选择后报 `Accessed invalid null prim`。
- 根因：Collider debug visualization 不是视觉零件；层重组后旧 selection 可能指向失效 Prim。
- 处理：清除选择、从 Stage 树重新选有效 Prim，关闭碰撞显示后核对视觉层；不要在 null
  Prim 上继续作者化属性。

## USD-20260813-01 只读层导致保存失败

- 状态：已规避。
- 症状：`Failed to save layers`。
- 根因：项目在容器内只读，源资产或引用 layer 不可写。
- 处理：只 Save As 到 `/workspace/FaSim-Isaac/outputs/gui_assembly/`；看 Console 的第一个
  layer/permission 错误，不修改 `robots/` 源 USD。

## GUI-20260813-01 黑屏/退出卡住

- 状态：需按现场诊断。
- 常见原因：客户端停留最后一帧、容器已退出、端口/同名实例冲突、GPU 显存压力或 Kit
  shader/cache 初始化。
- 防复发：先查容器、日志、端口和 `nvidia-smi`，再决定重启；不同时启动两个 Isaac；
  重新连接客户端后必须查看真实像素才算恢复。
