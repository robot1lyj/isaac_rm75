# 03 本机 VR 遥操作实测

详细节点边界见 [`vr_teleop.md`](../architecture/vr_teleop.md)。本阶段目标是在 RTX 4060 Ti
上验收 Quest → ROS 2 mapper → Isaac Lab action → PhysX 的采集控制，不把自动门禁等同于
Quest live 验收。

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

## 1. 启动自动化采集 runtime

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
./scripts/run_rm75_vr_reset_runtime.sh
```

该命令默认使用本机 X11、初始 `1280×720`，不启动 WebRTC。它会自己加载 v003、启动
timeline、reset 到 `work_ready`；看到 `RM75_VR_RESET_RUNTIME_READY` 即可，不打开文件、
不点 Play。无 Quest 输入时 runtime 会锁存 `work_ready` 末端目标，并用零空间姿态正则稳定
七轴冗余自由度。默认容器名是 `rm75-isaac-sim`；不要再启动第二个 Isaac 容器。

可用 `ISAACSIM_GUI_WIDTH/HEIGHT` 选择 `960×540`、`1280×720`、`1600×900` 或
`1920×1080`。这只改变 UI，不改变相机数据。远程时仍可显式使用
`run_isaac_gui.sh` 的 `ISAACSIM_GUI_MODE=webrtc`；它只保留给空 Stage 远程装配，不用于本轮
采集 reset 验收。

## 2. 启动同容器 ROS/VR 栈

另开本机终端：

```bash
cd /storage1t/isaac_sim
./scripts/start_rm75_vr_reset_stack.sh
```

该 launch 只启动 HTTP `8080`、直接 WebSocket `8443` 和 `isaac_vr` mapper，不启动 Mink、
mux、target adapter 或 trajectory backend。项目沿用参考实现的 HTTP，不生成证书。

## 3. Quest 连接

1. Quest Browser 打开 `http://172.31.1.196:8080`。
2. 页面地址填写 `ws-direct://172.31.1.196:8443`。
3. 身体面对希望作为机器人 `+X`（机械臂向冰壶前伸）的方向，再点击连接并进入 VR；看到
   `已标定朝向：进入 VR 时的头部前方 = 机器人 +X`。每次退出并重新进入 VR 都会重标定。
4. 模式选择“单臂（右）”。先完整松开一次右 Grip，再重新按住；这是 reset 后的安全重武装。
5. 不先碰冰壶：按住 Grip，依次做 1 cm 向前、向右、向上和小角度旋转；确认机器人分别
   沿 `+X`、`-Y`、`+Z` 运动。松 Grip 后必须稳定保持，不继续漂移。
6. Trigger 控制夹爪，再做约 5 cm 的连续往返动作；mapper 平移和旋转现在均为 2.0 倍。
7. 按 B：机械臂、夹爪和冰壶必须回到固定初始状态。保持 Grip 不松时机器人不得立即续动；
   松开一次再重新按下后才能建立新锚并开始下一轮。

## 4. 录制与回放回归

B 已通过 Quest 验收。当前分层 IK 修复已经用固定原始轨迹回放；新 Quest live 若再次出现
抖动，先在 Isaac 和 VR 栈都运行时另开终端执行：

```bash
cd /storage1t/isaac_sim
./scripts/run_vr_signal_tool.sh record \
  --output outputs/vr_signals/quest_shake_001.jsonl --duration 20
```

20 秒内严格按下面动作，手柄始终保持在视野和正常追踪范围：

1. 0–3 秒：完全松开 Grip，右手静止；
2. 3–6 秒：按住 Grip，右手静止；
3. 6–11 秒：按住 Grip，缓慢向下约 5 cm，再回到起点；
4. 11–16 秒：按住 Grip，缓慢左右约 5 cm，并做一次小角度腕部旋转；
5. 16–18 秒：按住 Grip，右手再次静止；
6. 18–20 秒：松开 Grip，右手静止。

随后分析：

```bash
./scripts/run_vr_signal_tool.sh analyze \
  --input outputs/vr_signals/quest_shake_001.jsonl
```

录制器同时保存 90 Hz mapped pose 和每控制步 `/rm75/ee_pose`；`follow_latency` 用这些高频
轨迹给出全局最佳滞后，以及 1 秒 Grip 运动窗口的 p50/p95，不用 5 Hz status 猜毫秒时延。
分析还会分别给出 Grip 按住/松开时的相邻帧位置、旋转步长和收包间隔。若静止段原始输入就有
尖峰，处理 Quest 追踪/滤波；若原始信号平稳而原序列回放仍抖，继续查 mapper、IK 和
PhysX drive。`runtime.eef_actual_step` 用于发现实际跳变，`eef_follow_direction` 比较目标与
实际增量方向；回放含反向操作时还要按同一动作段比较，不能把整段零时延相关性当作唯一
结论。需要复现时先让机械臂远离冰壶，再执行：

```bash
./scripts/run_vr_signal_tool.sh replay \
  --input outputs/vr_signals/quest_shake_001.jsonl
```

回放默认屏蔽 A/B，结束后 Quest 页面刷新/重连以重新成为最新会话。原始文件只写
`outputs/vr_signals/`，不进 Git，也不作为 Mimic 数据。

当前固定门禁为长下探 VRP1 轨迹的前 50 秒、`--speed 1.0`，每次回放前必须先按 B/reset 回
`work_ready`，不能从上一段终态重复叠加。scale=2、限位感知腕部版本实测全局最佳滞后
`50 ms`、方向一致率 `95.4%`、末端速度 p95 `0.247 m/s`、峰值 `0.349 m/s`，最大关节速度
`1.08 rad/s`；没有发散，单次最多一个关节触及力矩上限。腕部姿态在位置落后时保留部分
响应，但在 Jacobian 奇异或关节软限位附近退让；这不是 IK 返回空解。`rotation_task_priority`
和 `eef_rotation_target_error_rad` 用于 live 时区分求解退让与物理跟随不足。

## 5. 严格验收清单

1. `/clock`、`/joint_states` 和 `/rm75/ee_pose` 连续；EEF frame 是 `base_footprint`。
2. `/isaac_vr/input_state` 的 `active_control_session` 只有一个；旧页面可暂时仍显示在
   `websocket_sessions`，但其帧不能增加接收计数或覆盖最新会话。
3. 静止时首次 Grip 的 mapper 输出等于当前 EEF，不发生跳变。
4. 未连接 Quest/未按 Grip 时先静置 10 s；末端漂移不得超过 `0.5 mm`，任一臂关节不得超过
   `0.002 rad`，且 ROS 图中不得存在 `/joint_command`。
5. 松 Grip 或中断流超过 `0.25 s` 后清锚并进入 PAUSED；末端保持、不 reset、旧目标不重放。
6. 完成一次 post-reset 松开→按下后，Trigger 可在松 Grip 时继续保持/开合夹爪；重武装前
   强制保持打开。
7. 右 B 每次按下都 reset 一次；浏览器/mapper 重连后即使序号从旧值重新开始，第一次 B 也
   必须有效。长按、回绕和页面重载无幽灵事件。完成一段有效动作后按 A，应打印
   `RM75_COLLECTION_EXPORT_OK`，文件重开校验成功后才自动 reset。
8. 腕部 `225×225` 与场景 `720×640` 真实像素同时检查；全局图确认物体身份和碰撞关系。
9. 每增加场景、相机和 Recorder 一级功能，记录显存峰值与控制周期；WebRTC 另测。
10. `ros2 node list` 只能看到 `/isaac_vr_control_node` 和 `/rm75_vr_reset_runtime`；出现
    Mink、target adapter、trajectory backend 或 `/joint_command` 即停止测试。
11. 向下请求 `0.15 m` 时实际下降不少于 `0.145 m`；停发输入 2 s 漂移不超过 `2 mm`，
    等待任意时长都不能自动回 `work_ready`。只有 B 允许 reset。

未完成上述 live 清单前，只能称“代码和离线门禁通过”。官方依据：

- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
- [Isaac Sim 5.1 Container Installation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_container.html)
- [Isaac Sim 5.1 Livestream Clients](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/manual_livestream_clients.html)
- [Isaac Sim 5.1 Articulation Controller](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_simulation/articulation_controller.html)
- [Isaac Sim 5.1 Joint Drive Gain Tuning](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup_tutorials/joint_tuning.html)
