# 03 VR 遥操作实测准备

VR 的实现边界和话题图以 [`docs/architecture/vr_teleop.md`](../architecture/vr_teleop.md)
为准。本轮代码复查确认：Quest 只发布最新 VRP1 手柄帧；第一次按 grip 使用当前
`/rm75/ee_pose` 建锚；松手或断流清锚；VR 不直接写 `/joint_command`。

明日实测前按以下顺序验收，不跳步：

1. 启动 v002 场景并确认 `/clock`、`/joint_states`、`/gripper/joint_states` 有更新。
2. 确认 `/rm75/ee_pose` 为 `base_footprint` frame，且不会超过 `0.25 s` 不更新。
3. 启动 Mink、target mux、target adapter、trajectory backend，保持 teleop 单写入者。
4. 启动 `rm75_vr_teleop_node.py`，确认 TCP `8443` 监听和 `/rm75/vr_status=ready`。
5. Quest 连页面，机械臂静止时按 grip；第一帧只建锚，不允许跳变。
6. 依次测试小幅平移、旋转、trigger 开合、松 grip、断开 WebSocket。
7. 最后才接近冰壶把手；真实渲染同时检查夹爪、把手、冰壶和底盘。

当前“单元测试通过”和“分段 ROS 2 smoke 通过”不等于上述 Quest 全链已经验收。首次
实测结果必须写入 `docs/run_log.md`，异常写入 `docs/problem_log.md`。
