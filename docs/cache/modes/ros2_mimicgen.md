# 模式：ROS 2-first 与 MimicGen 重启

用于新模型导入、ROS 2 控制、数据录制和 MimicGen 接口工作。

默认在核心开发服务器 `isaac4090-manba` 上执行；ROS 2 节点和 Isaac Sim 使用同一
个 `fasim-isaac:5.1.0` 容器，不额外启动 DDS 容器。

## 唯一当前路线

1. 读取 `docs/architecture/ros2_mimicgen.md` 和
   `docs/reference/isaac_sim_5_1_ros2_first.md`。
2. 在 `fasim-isaac:5.1.0` 内用嵌入 Humble `rclpy` 提供 `robot_description`。
3. 通过 `isaacsim.ros2.urdf` 导入，再分层配置 USD 物理、传感器和 articulation。
4. 以 ROS 2 topic/service 控制和 reset，验证真实像素、TF、关节状态和成功判定。
5. 只在最小闭环稳定后实现 robomimic/MimicGen wrapper 和批量生成。

## 旧实现边界

`run_original_pick_place*`、旧 `rm75_omnipicker_fruit.usda`、临时固定约束和
`isaac_sim_raw` 导出器只作 legacy 对照；新功能不得直接修改它们来冒充重启路线。

## 每项完成门禁

- ROS 2 description 可重复提供同一模型；
- USD 通过 Asset Validator，质量/惯量/碰撞/drive/Articulation Root 完整；
- ROS 2 `/joint_states`、`/tf`、相机和 `/joint_command` 闭环可复现；
- reset/step/对象位姿/目标位姿/成功信号有自动测试；
- 示教 HDF5 能回放，MimicGen 生成集通过字段、碰撞和成功率检查。
