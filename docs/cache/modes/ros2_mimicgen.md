# 模式：ROS 2-first 与 MimicGen 重启

用于新模型导入、ROS 2 控制、数据录制和 MimicGen 接口工作。

默认在核心开发服务器 `isaac4090-manba` 上执行；ROS 2 节点和 Isaac Sim 使用同一
个 `fasim-isaac:5.1.0` 容器，不额外启动 DDS 容器。

## 唯一当前路线

1. 读取 `docs/core/README.md`、`docs/architecture/ros2_mimicgen.md` 和
   `docs/reference/isaac_sim_5_1_ros2_first.md`。
2. 在 4090 `fasim-isaac:5.1.0-rm75` 内使用 Jazzy `rclpy` 和当前 v003 场景；服务器不可用时只用本机已验收的 `fasim-isaac:5.1.0-rm75-lab232` 做备用门禁。
3. 通过 `isaacsim.ros2.urdf` 导入，再分层配置 USD 物理、传感器和 articulation。
4. 以 ROS 2 topic/service 控制和 reset，验证真实像素、TF、关节状态和成功判定。
5. 从 Isaac Lab 2.3.2 官方 `ManagerBasedRLMimicEnv` 接口实现单段
   `grasp_handle`，只在最小闭环稳定后开始批量生成。

当前进度：本机 Isaac Lab 2.3.2/Mimic/Robomimic runtime、S3 接口和 v003 Gym/manager
bootstrap 已通过 reset/step/观测/双指过滤接触张量；S4.5 采集/HDF5 契约也位于
`source/rm75_curling_mimic/`。禁止碰撞/live 抓持校准和 Recorder adapter 尚未实现。ROS 2 承担 VR 在线目标输入，Mimic 录制/生成/回放在环境进程内同步
`env.step(action)`，禁止把 DDS 当作逐步数据写入链。

## 旧实现边界

旧水果任务入口已经从工作树移除，只能通过 Git 历史追溯；新功能不得恢复它们来
冒充当前冰壶路线。

## 每项完成门禁

- ROS 2 description 可重复提供同一模型；
- USD 通过 Asset Validator，质量/惯量/碰撞/drive/Articulation Root 完整；
- ROS 2 `/joint_states`、`/tf`、相机和 `/joint_command` 闭环可复现；
- reset/step/对象位姿/目标位姿/成功信号有自动测试；
- 示教 HDF5 能回放，MimicGen 生成集通过字段、碰撞和成功率检查。
