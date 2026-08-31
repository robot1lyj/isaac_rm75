# 02 Isaac Lab Mimic 数据架构

## 1. 系统边界

系统仅运行于 Isaac Sim。ROS 2 负责在线 Quest 输入和诊断接口；Mimic 的 action、state、观测、
对象位姿、reset 和成功判定由同一个 Isaac Lab 进程同步管理，不通过 DDS 拼接数据时间轴。

`source` 表示输入的原始示教数据，`target` 表示 Mimic 生成的新轨迹；`datagen_info` 是 Isaac
Lab 为轨迹生成保存的对象相对位姿等标注信息；`source_kind` 是记录实际采集方式的字段。
本文中的 canonical pose 指统一坐标约定下的标准位姿，state-only 指不启用 RGB 的状态和动作
数据链。

正式场景为 `assets/rm75_curling/RM75_scout_curling_scene_v003.usd`，运行覆盖层为
`scenes/rm75_curling_runtime.usda`。任务仅包含接近、闭合夹爪和稳定保持冰壶手柄。

## 2. 采集执行链

```text
Quest/WebXR
  → isaac_vr mapper
  → reset 与采集状态机
  → Isaac Lab 7D relative action
  → PhysX articulation
  → RecorderManager
  → vr_teleop source HDF5/manifest
```

采集运行时是唯一 articulation writer，并在 60 Hz `env.step()` 内同步动作、状态、观测、末端
目标和控制器状态。reset 位置由同一配置文件提供，Quest 采集与自动轨迹采集使用一致的场景
初始化契约。

## 3. Mimic 处理链

```text
source HDF5/manifest
  → 官方 Recorder 标注 datagen_info
  → 官方 DataGenerator 扩增
  → 独立进程分片合并
  → 物理回放
  → 视频与批量校验
```

Quest 遥操作与自动轨迹数据共享下游实现，但通过 `source_kind` 强制隔离。项目合并工具只复制
已验证的 HDF5 group，不离线构造 canonical pose、action、state 或 `datagen_info`。

## 4. Reset 与数据约束

- 冰壶位置范围为 `Δx=[-15,+15] mm`、`Δy=[-15,0] mm`、`yaw=0`；
- source 使用 9 个已验证锚点，Mimic target 使用独立随机种子连续采样；
- reset 请求值、实际值、索引、偏移和随机种子写入 manifest；
- 自动接口测试、自动轨迹采集和 Quest 遥操作使用不同来源字段；
- 各 demo 的生成和回放使用独立 Isaac 进程，隔离 PhysX 接触历史；
- RGB 数据仅在 state-only 链路通过后启用，并继续执行真实像素验证。

## 5. 来源边界

自动轨迹数据只能用于工程验证。Quest source 必须由实际 Quest 会话导出，并通过来源清单
校验；两者不得通过修改 JSON 字段相互转换。

## 官方依据

- [Isaac Sim 5.1 Release Notes](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/overview/release_notes.html)
- [Isaac Lab 2.3.2 Release](https://github.com/isaac-sim/IsaacLab/releases/tag/v2.3.2)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic Data Generation API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
