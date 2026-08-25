# 03 VR 遥操作实测准备

详细架构见 [`docs/architecture/vr_teleop.md`](../architecture/vr_teleop.md)。当前代码已准备，
4090 恢复后仍须构建新派生镜像并做真实 Quest/PhysX/像素验收。

## 0. 一次性前置门禁

```bash
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
```

Dockerfile 现在用完整 Jazzy 构建阶段编译 `isaac_vr`，最终运行仍是一个 FASIM 容器。
不得只 COPY C++ 源码后声称包已安装。离线构建时 wheelhouse 需要同时准备 Python 3.11
（Isaac）与 3.12（外部 Jazzy 节点）的 Mink 依赖。

## 1. 启动同一个 Isaac 容器

```bash
cd /home/manba/lyj/isaac_sim
export ACCEPT_EULA=Y
export ISAACSIM_HOST=172.31.7.235
./scripts/run_isaac_gui.sh
```

默认容器名是 `rm75-isaac-sim`，项目只读挂载，WebRTC 保持开启。另开服务器终端，在
同一个容器内启动整个 ROS 链：

```bash
cd /home/manba/lyj/isaac_sim
./scripts/start_isaac_vr_stack.sh
```

这个 launch 同时启动 HTTP `:8080`、直接 WebSocket `:8443`、`isaac_vr`、Mink、mux、
target adapter 和 compatibility trajectory backend；没有第二个 ROS/DDS 容器。

## 2. Quest 页面

1. Quest Browser 打开 `http://172.31.7.235:8080`。
2. 页面地址填 `ws-direct://172.31.7.235:8443`；上游默认旧 IP 不代表服务器地址。
3. 保持参考项目的 HTTP 用法；若 WebXR 被安全上下文限制，在 Quest Chromium flags 中
   将这个精确 HTTP origin 标为可信，不在项目里生成证书。
4. 点击连接、开启手柄追踪，选择“单臂（右）”。

## 3. 严格验收顺序

1. Isaac Play 后确认 `/clock`、`/joint_states` 连续更新。
2. 确认 `/rm75/ee_pose` 的 frame 是 `base_footprint` 且年龄小于 `0.25 s`。
3. 观察 `/isaac_vr/input_state`：WebSocket 会话数为 1、接收/消费帧持续增加。
4. 机械臂静止时按 grip；首个 mapper pose 必须等于当前 `/rm75/ee_pose`，不得跳变。
5. 只做约 `1 cm` 平移，再做小角度旋转；确认松 grip 后机械臂停止。
6. 断开页面超过 `0.25 s`，确认锚点清除且旧动作不会重放。
7. 单独测试 trigger 全开/闭合，确认夹爪消息不能续命过期臂目标。
8. 不开启正式 Recorder 时按右 A 一次，确认
   `/isaac_vr/collection/commit_success` 只增加一个 `UInt8` 事件；长按不重复。
9. 按右 B 一次，确认 `/isaac_vr/collection/abort` 只增加一次；重载页面后
   序号回零不能触发幽灵事件。
10. 最后才靠近冰壶把手；用真实腕部像素和全局视角交叉检查夹爪、把手、冰壶和底盘。

上述 live 门禁未完成前，只能称“代码/静态门禁通过”，不能称 VR 链路已经验证成功。

HTTP origin 的 Quest Chromium 设置参考 NVIDIA 的
[CloudXR Web Client Setup](https://docs.nvidia.com/cloudxr-sdk/latest/usr_guide/cloudxr_js/client_setup.html)；
Isaac/ROS 进程边界参考
[Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)。
