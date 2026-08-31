# 核心记忆

新会话读取 `AGENTS.md` 和本文件，再按 `context_index.md` 只加载一个相关 mode。

## 当前唯一主线

- 产品：纯虚拟的固定 Scout Mini + RM75 + OmniPicker + D405 冰壶手柄操作环境，最终接入
  Isaac Lab Mimic；不开发真机或硬件后端。
- 第一阶段：夹住冰壶把手并稳定保持；不推动、不抬起、不驱动 Scout。
- 速度 IK 回退基线为 `f732842`，数学核提交为 `fd844f3`。唯一 runtime 已由速度 IK 接管并
  通过静止、下行、35 s 持位、B reset 和同一 VRP1 前 50 s 原速回放；scale=2 最终门禁
  全局滞后约 `50 ms`、方向一致率 `95.4%`。D2B scripted 1→10、D2C 100 条和视频 batch gate
  已通过；100 条共 191 attempts、100 个不同 XY，抽样 physical replay `9/10`。P1 已修复
  VR production reset 的 D2A 9 anchors 和 5-term Recorder target 回归；P2 已让 live manifest
  写入 `vr_teleop` demo/reset/seed 映射并让下游按 source kind 传播；P3 三个一键入口、P4 编号文档和 P5 C0～C5 交付收敛已完成。新机器交接必须包含镜像、精确 GitHub 提交和被忽略的 v003/D2A 最小资产包，详见 `docs/plans/2026-08-31-rm75-new-machine-handoff.md`。真人 Quest D3B/L2 仍是现场硬边界。
- 唯一运行基准：RTX 4060 Ti 8 GB，本机仓库 `/storage1t/isaac_sim`，镜像
  `fasim-isaac:5.1.0-rm75-lab232`。
- 当前显存证据：单环境、state-only、headless manager 的采样峰值约 4,617 MiB；这不等于
  Mimic 单环境 state-only 生成同配置 200 ms 采样峰值为 3,393 MiB / 8,188 MiB，无 OOM/Xid；
  本机 GUI + 双相机录制或并行环境仍未通过 8 GB 门禁。
- GUI 默认本机 X11 `local` 模式和 `1280×720` 初始窗口，不启动 WebRTC；启动脚本保留
  显式 `webrtc` 模式。Quest HTTP/WS 与 Isaac Streaming 是两条独立链。
- 运行时：Isaac Sim 5.1.0 + Isaac Lab 2.3.2；ROS 2 Jazzy 与 Isaac 位于同一容器，
  `ROS_LOCALHOST_ONLY=1`，不增加 DDS 容器。
- 源场景：`outputs/gui_assembly/RM75_scout_curling_scene_v003.usd`；正式入口为受 Git 管理的
  `scenes/rm75_curling_runtime.usda`，它替换错误阻挡下行的 link4 collider。
- v003：固定 Scout，RM75 基座沿世界 `+X` 前移 `0.05 m`，单一 15-DOF articulation，
  `work_ready`，场景相机 `720×640`，腕部相机 `225×225`。
- 规划：`models/rm75_scout_planning/` 表达固定底盘、机械臂、夹爪/相机和 primitive
  障碍；USD 与 URDF 的 5 cm 偏移必须一致。
- 控制模式互斥：普通诊断可用 ROS 2 Mink/trajectory；采集只启 mapper，Isaac Lab 环境独占
  action/reset/step，发现外部 target/trajectory/`/joint_command` writer 即失败关闭。
- VR 坐标：每次进入 XR 以头部水平前方标定机器人 `+X`；向前/向右/向上对应
  `+X/-Y/+Z`。Trigger 可独立控制夹爪；控制超时保持最后指令，不追随测量值漂移。
- VR 响应参数由 `isaac_vr/config/rm75_teleop_control.yaml` 单独覆盖；不修改通用控制默认值，
  不用加 stiffness 掩盖 mapper/轨迹整形延迟。
- VR 平移/旋转比例均为 `2.0`，正常帧不做 EMA；只有 B 触发共享 reset profile，松手/断流/等待
  无时限只 PAUSE 持位；
  reset 后必须新 Grip release→press 才能动作，重连复用旧 uint8 序号也不能吞首个 B。
- VR 只允许最新 WebSocket 会话写控制帧；切换会话清锚并要求 Grip release。VR action 为
  60 Hz physics/每 4 步渲染；Grip 以实测 EEF 重锚并积分增量，目标领先 `0.08 m/0.30 rad`，
  无固定工作球。速度 IK 用目标 twist + 位姿反馈、平移优先 DLS、SVD 真实零空间和积分
  `q_ref`，肩肘/腕部限速 `1.5 rad/s`、腕部参考领先 `0.0055 rad`；姿态在位置落后时保留
  部分响应，只在 Jacobian 奇异或关节软限位附近连续退让；同时写 position/velocity target。
  任务地面净空只限制 EEF `z>=-0.055 m`；门禁只取原轨迹前 50 s。
- 采集速度 IK 锁存最后末端目标，并在 Jacobian 零空间趋向 `work_ready`；无 Quest 输入 10 s
  门禁为末端 `<0.5 mm`、任一臂关节 `<0.002 rad`，禁止相对零动作跟随重力漂移。
- 采集：第一次右 Grip 开始；松 Grip 只停止运动但继续记录同步 hold step；Trigger 控夹爪；右 B 放弃并 reset；
  右 A 只有在 Recorder 写盘、flush、重开校验完成后才自动 reset。
- 数据：第一批 state-only，7D relative action/physics 均为 60 Hz，逐控制步原样记录；正式文件由
  Isaac Lab RecorderManager 写入。双 RGB 在 state-only 回放通过后启用。
- 已完成：v003 manager、观测/接触、采集 runtime 自动加载/Play、速度 IK 静止/下行/35 s
  持位、ROS B reset、Grip 重武装、单 writer，以及 Recorder 60 Hz/A 导出/B 丢弃/HDF5
  重开和移动回放门禁。
- D1 的 9 点 reset-only 已通过，D2A-F 冻结 production region
  `[-15,+15]×[-15,0] mm`（区域 `14/15`、anchors `9/9`）。P1 已让 VR `reachable_xy` 读取
  production manifest 的同一 9 anchors，并同步 5-term Recorder/EEF target；固定 A/B+HDF5
  重开和 production reset-only 均通过。D3B 真人 Quest 仍是硬边界。

## 硬边界

- 官方资料按需查看，不下载整站；Isaac 工作先核对 5.1.0 / Lab 2.3.2 官方页面。
- 验证坚持最小必要：不做逐文件 SHA 锁定，不因普通源码修复重跑无关的全量依赖构建。
- 不重建 Isaac Sim 基础镜像，除非用户明确要求；项目只读挂载，output/cache 单独可写。
- `outputs/`、`.cache/`、数据集和权重不提交。
- 腕部相机保持固定外参，不按冰壶动态 look-at；视觉验收必须看真实像素。
- 旧水果任务和旧入口不恢复；历史只通过 Git 追溯。
- 稳定参数和命令只在 `PROJECT_SETUP.md` 维护；编号用户文档入口是 `docs/core/README.md`，唯一活动计划为 `docs/plans/2026-08-30-rm75-scripted-mimicgen-full-pipeline.md`。

## 完成、提交与写回

1. 一个功能一个提交，先保护现有改动。
2. 运行与风险相称的静态、单测、Isaac/像素验证和 `git diff --check`。
3. 用固定作者和中文摘要提交，并推送唯一远程 `origin/main`。
4. 默认事实写唯一归属；故障写 `problem_log.md`；重要验证写 `run_log.md`。
5. 结束前检查最新提交、工作树、文档预算和重复事实。

## 恢复与回答

- 恢复时核对最新请求、`pwd`、Git 根、`git status --short`、最近五个提交，再读取一个 mode；先给结论，再给证据、文件/提交入口和下一步；未看像素不得宣称画面正确。
