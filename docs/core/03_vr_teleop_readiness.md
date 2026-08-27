# 03 本机 VR 遥操作实测

详细节点边界见 [`vr_teleop.md`](../architecture/vr_teleop.md)。本阶段目标是在 RTX 4060 Ti
上跑通 Quest → ROS 2 → Mink → PhysX，不把离线单测等同于 live 验收。

## 0. 启动前门禁

```bash
cd /storage1t/isaac_sim
git status --short
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
docker image inspect fasim-isaac:5.1.0-rm75-lab232 >/dev/null
nvidia-smi
```

确认本机与 Quest 在同一局域网；当前本机地址为 `172.31.1.196`。ROS 2 与 Isaac 在同一
容器中运行，`ROS_LOCALHOST_ONLY=1`；Quest 只连接 Web 页面/WebSocket，不参与 DDS。

## 1. 启动 Isaac Sim

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_isaac_gui.sh
```

该命令默认使用本机 X11、初始 `1280×720`，不启动 WebRTC。等待窗口出现且日志到
`app ready`。默认容器名是 `rm75-isaac-sim`；不要再启动第二个 Isaac 容器。GUI 中打开
容器路径
`/workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd` 并按 Play。

可用 `ISAACSIM_GUI_WIDTH/HEIGHT` 选择 `960×540`、`1280×720`、`1600×900` 或
`1920×1080`。这只改变 UI，不改变相机数据。远程时仍可显式使用
`ISAACSIM_GUI_MODE=webrtc ISAACSIM_HOST=<客户端可访问IP>`；当前本机测试不使用。

## 2. 启动同容器 ROS/VR 栈

另开本机终端：

```bash
cd /storage1t/isaac_sim
./scripts/start_isaac_vr_stack.sh
```

该 launch 启动 HTTP `8080`、直接 WebSocket `8443`、`isaac_vr`、Mink、mux、target
adapter 和 trajectory backend。项目沿用参考实现的 HTTP，不生成证书；若 Quest 浏览器
拒绝 WebXR，只对精确的本机 HTTP origin 设置浏览器可信例外。

## 3. Quest 连接

1. Quest Browser 打开 `http://172.31.1.196:8080`。
2. 页面地址填写 `ws-direct://172.31.1.196:8443`。
3. 点击连接并开启右手柄，模式选择“单臂（右）”。
4. 不先碰冰壶：完成 Grip 锚定、1 cm 平移、小角度旋转、松 Grip 停止和 Trigger 开合。

## 4. 严格验收清单

1. `/clock`、`/joint_states` 和 `/rm75/ee_pose` 连续；EEF frame 是 `base_footprint`。
2. `/isaac_vr/input_state` 只有一个会话，接收/消费帧递增，无持续超时。
3. 静止时首次 Grip 的 mapper 输出等于当前 EEF，不发生跳变。
4. 松 Grip 后清锚且不 reset；断流超过 `0.25 s` 后旧目标不重放。
5. Trigger 只控制夹爪，不让过期机械臂目标续命。
6. 右 A/B 各按一次时，相应 `UInt8` 事件只增加一次；长按、回绕和页面重载无幽灵事件。
7. 腕部 `225×225` 与场景 `720×640` 真实像素同时检查；全局图确认物体身份和碰撞关系。
8. 每增加场景、相机和 Recorder 一级功能，记录显存峰值与控制周期；WebRTC 另测。

未完成上述 live 清单前，只能称“代码和离线门禁通过”。官方依据：

- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Sim 5.1 Container Installation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)
- [Isaac Sim 5.1 Livestream Clients](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/manual_livestream_clients.html)
