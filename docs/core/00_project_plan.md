# 00 项目总计划：4060 Ti VR 采集优先

## 目标与决策

唯一产品是固定 Scout Mini + RM75 + OmniPicker + D405 的冰壶把手仿真。第一阶段只用
VR 完成“靠近、闭合夹爪、稳定抓住把手”的成功示教，不推动或抬起冰壶。当前唯一运行
基准是本机 RTX 4060 Ti 8 GB；Mimic 生成若以后超出显存，再基于实测选择降载或迁移，
不让尚未发生的容量问题阻塞采集链。

操作者暂时无法进行 Quest 真人复验，当前批准 S5A 脚本化兜底路线：从仿真把手位姿构造
任务空间抓取轨迹，经速度 IK、PhysX、Recorder、官方标注、Mimic 生成和逐条回放完成闭环。
脚本数据必须标明 provenance，不替代以后对真人 VR 的补验。执行细节见
`docs/plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md`。

## 架构分层

```text
Quest 浏览器
  → isaac_vr（协议、锚定、A/B 人工边界）
  → ROS 2 mapped EEF / gripper / operator event
  → Isaac Lab Manager（唯一 reset/step/action 写入者）
  → 7D relative action + velocity IK / integrated q_ref action term → PhysX
  → RecorderManager（同步 observation/action/HDF5）
  → 回放门禁
  → Mimic 标注、生成和回放
```

ROS 2 适合承载实时遥操作与仿真控制接口；Recorder 和 Mimic 必须留在环境同步 step 链中，
否则 DDS 到达时间会破坏动作、状态和两路图像的同一步对应关系。

## 实施阶段

| 阶段 | 内容 | 当前状态 | 放行条件 |
| --- | --- | --- | --- |
| S0 | v003 场景、5 cm 基座偏移、规划模型 | 已完成 | 静态校验、关节/Prim 契约一致 |
| S0.5 | 场景相机 720×640、腕部 225×225 | 已完成人工样图 | 两张真实像素与全局视角交叉确认 |
| S1 | VRP1、Grip/Trigger、A/B、超时保护 | 离线完成 | 协议和节点测试全过 |
| S2 | 本机 Quest 遥操作 | 速度 IK headless/前 50 s 回放完成 | Quest 跟手/腕部复测 |
| S3 | 单环境 manager + B reset | ROS live 完成，Quest B 待复测 | 自动 Play、单 writer、无时限持位、B reset、Grip 重武装 |
| S4 | Recorder 采集闭环 | A/B+移动回放完成，待 Quest/真实示教 | A 成功落盘、B 丢弃、失败不清场、HDF5 可回放 |
| S5/S5A | 真人/脚本源示教 | S5A 脚本闭环已完成；真人 Quest 仍待复验 | 至少 10 条成功、逐条确定性回放、来源可追溯 |
| S6 | Mimic 小批生成 | 1 条可视 + 10 条官方生成/逐条回放已完成 | 1 条可视 + 10 条小集均可回放 |
| S7 | 扩展视觉/随机化/并行 | 后置 | 显存和成功率实测后逐项开启 |

## 4060 Ti 显存放行梯度

每一级单独记录空闲/峰值显存、是否 OOM、帧率和控制周期，不跨级猜测：

1. 单环境 state-only headless（已测峰值约 4,617 MiB）；
2. 本机 X11 GUI 空 Stage，初始 `1280×720`，不启用 WebRTC；
3. local GUI 加载 v003 场景；
4. 腕部 RGB；
5. 场景 + 腕部双 RGB；
6. RecorderManager 写盘；
7. Mimic 单环境生成，最后才评估并行环境。

WebRTC 保留为可选远程显示能力，单独测量，不纳入本机采集的默认显存链。

若某级失败，优先关闭非必要 viewport、降低渲染频率、分开采集与离线生成；不得悄悄改变
任务动作、episode 边界或数据字段来换显存。

## 进入测试阶段的执行顺序

1. 按 `03_vr_teleop_readiness.md` 启动自动加载/自动 Play 的采集 runtime。
2. 空载验证 `/clock`、关节、末端、A/B、断流无限持位和显存。
3. 低速完成小幅平移/旋转和夹爪开合，不靠近冰壶。
4. 检查两路真实图像，再进行把手抓取。
5. Quest 实测 B reset、A export 和 reset 后 Grip release→re-press。
6. 先录 1 条真实示教，重开并回放；再录满 10 条成功示教。
7. 依 `05_mimic_official_pipeline.md` 开展生成；当前 S5A 结果已落在
   `outputs/datasets/rm75_mimic/pipeline_*_s5c.*`，真人数据仍须按原语义另行采集。

完整阶段门禁见 `06_acceptance_sequence.md`；稳定命令和路径只在 `PROJECT_SETUP.md` 维护。
