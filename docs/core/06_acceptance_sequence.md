# 06 实施与验收顺序

1. **S0 场景**（完成）：v003、规划 URDF、5 cm 安装偏移和静态 validator 一致。
2. **S0.5 相机**（完成样图）：场景 `720×640`、腕部 `225×225` 真实 RGB 与全局视角交叉验收。
3. **S1 VR 离线**（完成）：协议、Grip 锚定、Trigger、A/B、WebSocket 和断流保护测试通过。
4. **S2 VR live**（基本通过）：方向、Trigger 已实测，1.5 倍平移/旋转的旧轨迹回放稳定；
   待 Quest 复测跟手、腕部旋转和水平推石。
5. **S3 manager/reset**（D1 reset-only、D2A-F、D2B 完成）：自动加载/Play、单 writer、9 个共享
   profile reset、断流无限持位、重连首个 B 和 Grip 重武装已通过；D2A 两轮 25 点物理扫描完成，
   已冻结 `[-15,+15]×[-15,0] mm` production region（`14/15`、anchors `9/9`），D2B 已复用该
   region 完成多位置链路；Quest B 仍待实测。
6. **S4 Recorder**（自动门禁完成）：A 写盘、B 放弃、失败保留、HDF5 重开和移动回放已通过；
   待 Quest A live 与一条真实示教回放后放行 S5。
7. **S5/S5A 源示教**：D2B scripted source 使用 9 个冻结 anchors 完成 `1/1` 和 `10/10`
   成功 source、严格 replay 和 annotation；脚本 provenance 与真人 Quest 分离，真人复验仍待
   操作者。
8. **S6 Mimic 小批**：D2B 官方 DataGenerator 生成 `1/1` 与 `10/10`，10 个 target XY 全部
   不同，生成样本 physical replay `10/10`，host `verify-all` 已通过。generated-one 的
   scene/global/wrist 真实像素已通过；D2C 的 100 条、8/10 抽样回放和两个 target 视频仍待完成，
   因而 L1 尚未整体关闭。
9. **S7 扩展**：双 RGB 数据、随机化和并行环境逐级做 8 GB 显存门禁。

阶段放行必须按顺序。可以提前实现不依赖 live 结果的接口和单测，但不能因此宣称后续阶段
已通过。任何相机阶段必须查看真实像素；任何数据阶段必须验证落盘后的文件，而不是只检查
内存 buffer。

## 当前测试阶段的停止条件

- 黑屏、OOM、控制频率持续不达标：停止加功能，保存日志和显存证据后逐级回退。
- EEF frame、USD/URDF 安装偏移或动作维度不一致：禁止开始抓取。
- A 后文件未 flush/重开通过：禁止 reset，保留现场。
- 一条示教不能回放：禁止继续累计数据或启动 Mimic。
