# RM75 冰壶 VR 遥操作架构

状态：当前实现说明与验收计划；不是“已完成全链”声明。

## 目的

VR 的职责是把 Quest 手柄运动转换成稳定、可中断的末端目标，用于人在环控制和采集
冰壶成功示教。VR 不直接写关节、不直接写 USD，也不决定 Mimic 子任务或成功信号。

## 当前数据流

```text
Quest WebXR 页面
  │ 84-byte VRP1，右手 pose/grip/trigger，WebSocket :8443
  ▼
rm75_vr_teleop（90 Hz 消费最新帧）
  ├─ /rm75/ee_target          PoseStamped(base_footprint)
  ├─ /rm75/gripper_target     JointTarget(gripper_joint)
  └─ /rm75/vr_status
        │
        ├─ ee target → rm75_mink_ik → /rm75/joint_target
        └─ gripper target ───────────┐
                                    ▼
                              rm75_target_mux
                                    │ /rm75/joint_target_merged
                                    ▼
                           rm75_target_adapter
                                    │ JointTrajectory
                                    ▼
                          compatibility trajectory backend
                                    │ /joint_command
                                    ▼
                               Isaac PhysX
```

## 关键语义与理由

### 握把锚定

第一次按住 Quest grip 时，把手柄当前位姿与 `/rm75/ee_pose` 对齐；之后发送相对增量。
这样进入 VR 时机械臂不会跳到 Quest 的绝对坐标。松手或输入超过 0.25 秒会清除锚点，
再次按住必须重新建立锚点。

### 最新帧消费

WebXR 可能以高频率产生数据，但控制周期只消费最新一帧，不排队回放旧手势。否则网络
短暂停顿后会积压一串过期动作，让机械臂继续移动。

### 臂部和夹爪分支

trigger 控制夹爪，手柄 pose 控制机械臂；二者在 mux 合并。夹爪消息不能单独刷新机械臂
watchdog，否则手不动但持续扣 trigger 时，过期的臂目标会被错误续命。

### 单写入者

`teleop` 模式下只有轨迹后端能发布 `/joint_command`。`generate/replay` 模式会停用 ROS
命令图，由环境 action term 成为 articulation 的唯一写入者。两个写入端永远不能同时
启用；VR、Mink 或测试节点都不能绕过当前模式的唯一执行端抢写。

## 当前已经验证的部分

- VRP1 解码、帧序过滤、握把锚定、释放 debounce 和 WebSocket 握手有宿主机单测。
- Mink 模型、目标合并、目标限位/平滑和轨迹后端有单元门禁。
- 轨迹后端到 v002 `/joint_command` 的 joint1/夹爪 live smoke 已通过。

这些结果是分段验证，不等于 Quest → 冰壶的完整遥操作已经跑通。

## 尚未完成的完整门禁

1. Mink 规划 URDF 从仿真 `/joint_states` 做 FK 并持续发布 `/rm75/ee_pose`，frame 必须
   是 `base_footprint`；必须与 USD 安装位姿校准一致。
2. Quest 页面实际连接 `:8443`，握把建立后机械臂第一帧不跳变。
3. 静止、移动、松手、断网和急停五种状态都符合预期。
4. 真实渲染同时确认夹爪、手柄、冰壶和全局机械臂姿态。
5. 连续接触手柄时无明显穿透、振荡或错误自碰撞。
6. 一段成功抓住并稳定保持把手的动作可按固定 action tick 重采样并完整回放。

## 与 Mimic 源示教的边界

不能把原始 90 Hz Quest pose 或最终关节命令直接当 Mimic action。计划记录的是环境在
固定 action tick 实际接受的末端相对动作和夹爪动作，同时记录该步之后的 EEF、关节、
冰壶、把手和相机观测。理由是 Mimic 要变换末端轨迹；原始 VR 坐标带有设备锚点，
关节命令又丢失了任务空间语义。

建议第一版仿真物理 60 Hz、数据 action 20 Hz，每个 action 保持 3 个物理步；VR/Mink
仍可在 90 Hz 更新，录制器只在 action tick 取最终被接受的目标。20 Hz 是讨论建议，
尚未冻结。

## 文件入口

- 协议与映射：`control/rm75_vr_teleop_core.py`
- ROS/WebSocket 节点：`control/rm75_vr_teleop_node.py`
- 参数：`ros2_ws/src/rm75_vr_teleop/config/rm75_vr.yaml`
- WebXR 页面：`ros2_ws/src/rm75_vr_teleop/web/`
- Mink：`control/rm75_mink_ik.py`、`control/rm75_mink_ik_node.py`
- 目标合并：`control/rm75_target_mux_core.py`、`control/rm75_target_mux_node.py`
- 轨迹后端：`control/rm75_trajectory_backend_core.py`、`control/rm75_trajectory_backend_node.py`
