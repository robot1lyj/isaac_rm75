# 冰壶 Mimic 接入方案讨论稿

状态：待用户与开发共同确认；本文件不是最终 ADR，不授权安装依赖、重建镜像或实现代码。

## 1. 我们到底要构建什么

输入是少量 VR 成功示教；输出是改变冰壶初始位置/朝向后仍成功的合成示教 HDF5。
训练 robomimic/BC 是后续阶段，不属于“Mimic 数据生成闭环”本身。

第一版只做：固定 Scout、单 RM75、单 OmniPicker、单冰壶、单目标区、单环境。底盘不动，
不做真机、不做导航、不做多机器人、不先做大规模并行，也不先上 RGB 训练。

## 2. 官方 Mimic 对环境的硬要求

Isaac Lab Mimic 会把成功示教切成少量“以对象为参考”的连续子任务，选择源片段，按照
新场景中的对象位姿变换末端轨迹，再插值拼接和执行；只有满足 success 的候选轨迹才写
入生成集。自定义任务需要继承 `ManagerBasedRLMimicEnv`，实现：

- 当前 EEF pose；
- target EEF pose ↔ action 双向换算；
- 从 actions 取出 gripper actions；
- 参与生成的 object poses；
- subtask termination signals；
- 环境自身的 reset、step、observations 和 success termination。

官方流程是：任务环境 → 录成功示教 → 回放 → 标注子任务 → 小批生成 → 检查 → 大批
生成 → 可选 robomimic 训练。官方还特别提醒：示教要短、直接、连续，子任务越少越好，
并在成功后多保留几帧，避免回放时 success 没有重新触发。

## 3. 三种接法

| 方案 | 做法 | 优点 | 主要问题 |
| --- | --- | --- | --- |
| A. 每步严格走 ROS 2 | Mimic 发布 ROS topic/service，等 Isaac 回传后再下一步 | 表面上只有一个外部接口 | DDS 不是原子 step；动作、图像、状态容易错一帧；并行环境要复制 namespace；官方生成器仍需要本地 env 对象 |
| B. 全部改成 Isaac Lab 内部控制 | VR、IK、控制和生成都直接调用 env | 最接近官方示例，速度快 | 丢掉现有 ROS 2/VR 资产，重复实现安全和动作语义；遥操作链难单独调试 |
| C. 双入口、同一动作契约 | VR 走 ROS 2；Mimic 在 env 进程内同步 step；两者互斥并复用相同动作/限位语义 | 兼顾 VR 调试与官方 Mimic 同步要求 | 需要明确 mode 仲裁，并证明两入口动作换算一致 |

## 4. 为什么建议 C，而不建议 A 或 B

### 不建议 A：ROS 2 不能替代 `env.step()`

一次数据步必须是“接收动作 → 推进固定物理步数 → 同时读取状态/图像/成功信号”。普通
ROS topic 只保证消息传输，不把这些操作变成一个原子事务。即便加序号，也要处理旧包、
超时、图像延迟和 `/clock` 边界；到多环境时还要维护 N 套 topic namespace。这会把
大量工作花在同步协议上，却仍然要在 Isaac 进程里实现真正的 reset/step。

### 不建议 B：会把已经做好的 VR/控制链推倒重来

VRP1、握把锚定、断流保护、Mink、mux 和目标整形都已有测试。把它们全部改写成 Isaac
Lab action term，不但重复工作，也让 VR 网络问题和仿真任务问题纠缠在同一进程。

### 建议 C：区分“输入来源”和“执行语义”

ROS 2 是人在环输入来源，不必成为生成器内部每个物理步的传输总线。Mimic 直接调用
`env.step()`，但接受与 VR 路径相同的 7 维任务空间动作、相同 frame、scale、限位和
夹爪语义。模式协调器保证任何时刻只有一个来源：

```text
mode=teleop:   Quest → ROS 2 → Mink/adapter → Isaac environment
mode=generate: Isaac Lab Mimic → environment.step(action) → shared Mink/control core
mode=replay:   HDF5 action → environment.step(action)      → shared Mink/control core
                                      │
                                      └→ 同一 action contract / PhysX / recorder
```

记录器必须在环境内部按 step 边界写数据，不从多个 ROS topic 事后拼时间戳。ROS 话题可
作为调试镜像发布，但不是数据集真相。

这里的“同一动作契约”不能只靠文档约定。环境 action term 应直接复用当前 Mink/限位
核心，或者用逐帧等价测试证明其输出与 ROS 2 路径一致；不能另写一套姿态/四元数换算。
`teleop` 模式由轨迹后端独占 `/joint_command`，`generate/replay` 模式则停用 ROS 命令
图并由环境独占 articulation。这样既满足同步 step，也不会出现两个控制器抢写。

## 5. 冰壶任务为什么比普通抓放更难

Mimic 最擅长“相对某个刚体复用一段末端运动”。冰壶推行时，参考对象本身会持续移动，
而最终轨迹同时受初始冰壶和目标区约束。若一开始让冰壶与目标独立大范围随机，简单的
对象刚体变换未必能把源推行动作送到新目标，生成成功率会很低。

所以建议分两层验证：

1. **闭环验证集**：冰壶与目标区作为一对共同平移/旋转，保持相对距离和方向不变。
   这真正检查“VR 录制 → 标注 → 变换 → 生成 → success”，不把路径规划难题混进来。
2. **泛化集**：闭环稳定后，才独立扰动冰壶相对目标的横向偏差和距离；若线性拼接
   成功率不足，再讨论 SkillGen/cuRobo 或任务专用引导，不在第一版提前引入。

## 6. 第一版任务定义建议

任务 ID（暂定）：`Isaac-RM75-Curling-Handle-IK-Rel-Mimic-v0`。

### 动作

7 维相对任务空间动作：`[dx, dy, dz, dRx, dRy, dRz, gripper]`，frame 固定为
`base_footprint`。建议位置满量程 0.05 m、旋转满量程 0.25 rad；是否沿用该尺度要用
冰壶 VR 轨迹统计确认，不能照搬旧水果数据。

物理建议 60 Hz，action 建议 20 Hz，每个 action 保持 3 个物理步。原因是 action 与
物理步整数对齐、数据量适中，也能把 90 Hz VR 抖动滤掉。若手柄接触需要更细控制，备选
是 30 Hz/2 个物理步。

### 最少子任务

建议先只定义两个，避免过多拼接点：

1. `engage_handle`：从起始位姿到稳定接触/夹持手柄，参考对象是冰壶手柄；
2. `push_to_goal`：保持接触并把冰壶推入目标区，参考对象是目标 frame。

如果第一版不闭合夹爪，gripper action 保持固定，不能伪造“grasp 成功”；`engage` 应由
真实接触距离/接触传感或几何关系判定。是否夹持还是只推，需要在录示教前确认。

### success

建议定义为全部满足：

- 冰壶中心进入目标 corridor/区域并连续保持 N 个 action steps；
- 冰壶没有翻倒、飞起或超出冰面边界；
- 机械臂未碰撞底盘/地面，关节未越限；
- 在最大 episode 步数内完成。

“夹爪最终仍接触手柄”不应默认成为最终 success 条件，否则正常推完后离开手柄会被判
失败。它更适合作为中间子任务信号。

## 7. 观测与数据分两条线

第一条先做 state-only：关节位置/速度、EEF pose、冰壶 pose/速度、目标 pose、相对位姿、
动作、success/subtask signals。它能最快暴露 frame、reset、步进和动作换算错误。

第二条再做 visuomotor：在相同任务契约下增加 D405 RGB/depth 和全局 RGB。两者必须是
不同任务配置和不同 HDF5，不能在同一数据集中有的 episode 有图、有的没有。开启图像
前还必须按项目规则查看真实像素并交叉确认夹爪、手柄、冰壶和目标区。

## 8. 完整实施流程与门禁

### P0：共同冻结契约

确认方案 C、推还是夹、20/30 Hz、初始随机化范围、目标区和 success 数值。产物是最终
ADR 和 task contract；没有这一步不写环境代码。

### P1：运行时与环境壳

在不覆盖当前稳定 GUI 镜像的前提下，设计新的 Mimic 派生层，固定 Isaac Lab 2.3.2。
实现单环境 state-only 的 task 注册、reset、step、observation、timeout 和 success。

门禁：100 次 reset 无 NaN/穿透；固定 action 可重复推进；同 seed 初始状态可核对。

### P2：VR 全链与模式仲裁

补 `/rm75/ee_pose`、teleop/generate/replay 模式、单写入者检查，实际 Quest 推动冰壶。

门禁：连接/松手/断网/急停安全；真实像素验收；成功轨迹可重采样。

### P3：源示教

先录 10 条以上成功示教，短、直接、无停顿；失败 episode 丢弃但保留失败计数。每条先
回放，再人工标注两个子任务；稳定后才实现自动 heuristic。

门禁：动作与 target pose 双向误差、字段长度、有限数、success 尾部缓冲和回放通过。

### P4：Mimic 小闭环

先 1 env/1 episode 可视生成，再 1 env/10 trials；只做共同刚体随机化。

门禁：输出只含 success episode；逐集回放；记录源 demo/segment 选择；检查接触穿透。

### P5：状态批量与独立随机化

逐步增加环境数和随机化范围，记录 attempted/success ratio，而不是只报生成文件数。
若独立位置变化导致失败，先调子任务边界和插值，再决定是否需要 SkillGen。

### P6：视觉数据

固定相机内外参和分辨率，先做 1 env 小集，再根据显存调并行数；验证图像时间戳对应
action 后状态、无黑帧、无遮挡和方向错误。

### P7：可选训练

用生成集训练 state BC，再训练 visuomotor BC；训练、checkpoint 和评估另立计划，不
反向污染 Mimic 数据生成验收。

## 9. 计划中的目录边界（尚未创建）

```text
source/rm75_curling_mimic/       Isaac Lab 外部任务包
  rm75_curling_mimic/
    envs/                        普通环境与 Mimic 环境
    mdp/                         actions/observations/events/terminations/subtasks
    config/                      task、机器人、随机化配置
scripts/mimic/                   record / replay / annotate / generate / validate 入口
tests/mimic/                     纯函数、schema、reset/step 契约测试
outputs/datasets/                HDF5、视频和统计，不进入 Git
```

## 10. 需要我们确认的五项

1. 接受方案 C，还是坚持所有 Mimic action 也必须逐步经过 DDS？
2. OmniPicker 对手柄是“闭合夹持后推”，还是“保持张开只接触推”？
3. 第一版 action tick 选 20 Hz，还是 30 Hz？
4. 第一版接受冰壶与目标共同变换，还是一开始就要求二者独立随机？
5. 第一版只验 state-only，RGB/depth 放到第二条数据线，是否接受？

## 官方参考

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 ManagerBasedRLMimicEnv](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab/isaaclab.envs.html#isaaclab.envs.ManagerBasedRLMimicEnv)
- [Isaac Lab 2.3.2 DatagenInfo/DataGenerator](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Lab 2.3.2 installation with Isaac Sim binaries](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/setup/installation/binaries_installation.html)
