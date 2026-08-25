# 05 实施与验收顺序

1. **S0 场景对齐**：USD 和规划 URDF 同步前移 5 cm；静态 validator、Mink 模型门禁通过。
2. **S1 VR 准备**：离线协议、握把锚定、断流保护、WebSocket 和配置门禁通过。
3. **S2 VR 实测（待 4090）**：Quest → ROS 2 → Mink → PhysX 全链通过，真实像素验收。
4. **S3 Mimic 环境壳（本地完成）**：官方接口、task contract、action codec、连续成功
   判定和静态门禁已经落地；仍不注册为可运行 task。
5. **S4 单环境闭环**：100 次 reset、固定 seed、同步 step、state observation 通过。
6. **S5 源示教**：至少 10 条短而连续的成功抓持示教，全部可回放。
7. **S6 小批生成**：1 条可视生成，再 10 条生成；只输出成功 episode 并逐条回放。
8. **S7 扩展**：再增加随机化、并行环境和 D405/全局相机数据。

每一阶段只在前一阶段有可复现证据后开始。远端 4090 不可用时，只推进本地代码、纯
Python 测试和文档；所有 Isaac/PhysX/Quest live 门禁明确保留为待远端恢复后执行。
