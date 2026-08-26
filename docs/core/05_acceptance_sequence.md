# 05 实施与验收顺序

1. **S0 场景对齐**：USD 和规划 URDF 同步前移 5 cm；静态 validator、Mink 模型门禁通过。
2. **S0.5 双相机门禁（本地完成）**：`work_ready` 保持；场景 `720×640` 与腕部
   `225×225` 两张真实 RGB 图完成像素和全局交叉验收。
3. **S1 VR 准备**：离线协议、握把锚定、断流保护、WebSocket 和配置门禁通过。
4. **S2 VR 实测（待 4090）**：Quest → ROS 2 → Mink → PhysX 全链通过，真实像素验收。
5. **S3 Mimic 环境壳（本地完成）**：官方接口、task contract、action codec、连续成功
   判定和静态门禁已经落地，并由 S4 注册为可运行 task。
6. **S4 单环境闭环（manager bootstrap 完成，live 校准待做）**：本地 v003 已通过
   Gym/Isaac Lab manager 实例化、100 次同 seed reset、2 次 `20 Hz action / 60 Hz physics` step、
   EEF/把手 observation、timeout 以及两路过滤接触张量门禁。仍需验证真实双指抓持连续
   10 步并补底盘/地面禁止碰撞传感器。
7. **S4.5 采集契约（本地完成）**：Quest A=成功提交、B=放弃重置的
   WebXR/VRP1/C++ publisher，人工边界状态机、保存失败保留和 raw/annotated HDF5
   重开契约已自动测试；RecorderManager adapter、Quest live 按键和真实 HDF5 回放仍待验收。
8. **S5 源示教**：至少 10 条短而连续的成功抓持示教，全部可回放。
9. **S6 小批生成**：1 条可视生成，再 10 条生成；只输出成功 episode 并逐条回放。
10. **S7 扩展**：再增加随机化、并行环境和相机数据写入数据集。

阶段的**验收放行**必须按上述顺序；不依赖前序 live 结果的接口壳和单元测试可以提前
准备，但不得因此把后续阶段标成可运行或已验收。远端 4090 不可用时允许用本机已有
FASIM 做不占用 Quest 的 PhysX/manager 前置门禁；Quest → ROS 2 → Mink → Isaac、
真实抓持接触校准和 RecorderManager live 门禁仍保留到远端恢复后执行。
