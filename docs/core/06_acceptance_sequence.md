# 06 实施与验收顺序

1. **S0 场景**（完成）：v003、规划 URDF、5 cm 安装偏移和静态 validator 一致。
2. **S0.5 相机**（完成样图）：场景 `720×640`、腕部 `225×225` 真实 RGB 与全局视角交叉验收。
3. **S1 VR 离线**（完成）：协议、Grip 锚定、Trigger、A/B、WebSocket 和断流保护测试通过。
4. **S2 VR live**（基本通过）：方向、Trigger 已实测，1.5 倍平移/旋转的旧轨迹回放稳定；
   待 Quest 复测跟手、腕部旋转和水平推石。
5. **S3 manager/reset**（D1 reset-only、D2A-F 完成）：自动加载/Play、单 writer、9 个共享
   profile reset、断流无限持位、重连首个 B 和 Grip 重武装已通过；D2A 两轮 25 点物理扫描完成，
   已冻结 `[-15,+15]×[-15,0] mm` production region（`14/15`、anchors `9/9`）；D2B 可继续，
   Quest B 仍待实测。
6. **S4 Recorder**（自动门禁完成）：A 写盘、B 放弃、失败保留、HDF5 重开和移动回放已通过；
   待 Quest A live 与一条真实示教回放后放行 S5。
7. **S5/S5A 源示教**：脚本 source 10/10 与逐条回放 smoke 已完成；当前只覆盖固定 X/yaw
   和窄 Y，抓取自动标定、控制 profile 对照与冻结 holdout 尚未放行。脚本 provenance 与
   真人 Quest 分离，真人复验仍待操作者。
8. **S6 Mimic 小批**：官方 DataGenerator 与 10/10 回放工程 smoke 已完成；当前十条同 reset、
只有 3 个唯一 action，且独立 global 证据缺失，所以增强有效性仍为 NO-GO。D2A-F 已完成；
后续生成必须使用冻结 region 和独立 target seed，随后再生成新 tag。
9. **S7 扩展**：双 RGB 数据、随机化和并行环境逐级做 8 GB 显存门禁。

阶段放行必须按顺序。可以提前实现不依赖 live 结果的接口和单测，但不能因此宣称后续阶段
已通过。任何相机阶段必须查看真实像素；任何数据阶段必须验证落盘后的文件，而不是只检查
内存 buffer。

## 当前测试阶段的停止条件

- 黑屏、OOM、控制频率持续不达标：停止加功能，保存日志和显存证据后逐级回退。
- EEF frame、USD/URDF 安装偏移或动作维度不一致：禁止开始抓取。
- A 后文件未 flush/重开通过：禁止 reset，保留现场。
- 一条示教不能回放：禁止继续累计数据或启动 Mimic。
