# 核心记忆

新会话默认读取 `AGENTS.md` 和本文件，再根据 `context_index.md` 只加载一个最相关 mode。

## 默认事实（重启路线）

- 最终目标：纯虚拟的固定 Scout Mini + RM75 + OmniPicker + D405 冰壶操作环境，接入
  Isaac Lab Mimic 自动生成数据集；不开发真机后端。架构真相见
  `docs/architecture/ros2_mimicgen.md`。
- 第一阶段任务固定为闭合夹爪抓住冰壶把手并稳定保持，不推动、不抬起冰壶；编号核心
  文档入口是 `docs/core/README.md`。
- 核心服务器仓库：`/home/manba/lyj/isaac_sim`；本机同步副本：`/storage1t/isaac_sim`。
- 双端 Git 唯一远程为 `ssh://git@172.31.10.10:2222/lyj/isaac-sim-rm75.git`，分支 `main`；提交端先 push，另一端 `git pull --ff-only`，代码禁止 SCP/rsync/手工覆盖，`outputs/`、`.cache/`、数据集和权重不入 Git。
- 运行：核心开发服务器上的 Docker 镜像 `fasim-isaac:5.1.0`，版本文件为
  5.1.0-rc.19 构建。
- 核心开发服务器：`isaac4090-manba`（`manba@172.31.7.235`）；Isaac Sim、ROS 2、USD、传感器和 MimicGen 默认在此运行，镜像为 `fasim-isaac:5.1.0`，本机只作同步/备用检查。
- ROS 2：镜像内嵌 Humble/Jazzy `rclpy` 与 bridge；第一阶段单容器（v002 live 测试使用 Jazzy），没有完整 `ros2` CLI、`robot_state_publisher`、`xacro`、RViz2 或 MoveIt 2。
- 控制路线：VR 遥操作、Mink 微分 IK 和连续目标整形放在 ROS 2；Isaac 的 PhysX drive
  是唯一仿真执行端。真机适配不再属于项目范围；历史控制决策见
  `docs/decisions/2026-08-20-rm75-decoupled-control.md`。
- 总体规划模型：使用 `models/rm75_scout_planning/` 的固定 `base_footprint → Scout →
  RM75 → 夹爪/相机` URDF 与 `planning_scene.json` primitive 碰撞；底盘高度和支架进入
  Mink，轮驱动不进入当前控制链。当前 USD joint7=0.115 m，规划模型必须以仿真 USD
  为校准真相，不再以真机一致性为门禁。
- 旧入口、旧脚本和旧 USD 只作 legacy 对照，不是当前默认产品入口。
- 第一阶段边界：Scout Mini 只作为固定底座，不启用轮驱动、`cmd_vel` 或底盘 articulation 控制；RM75 安装基座沿世界 `+X` 前移 `0.05 m`，USD 与规划 URDF 必须同步。
- 当前产物：v003 继承 v002 碰撞/材料/ROS 2 契约，新增 `work_ready`、`720×640` 场景相机和 `225×225` 固定外参腕部相机；两张真实 RGB 已人工验收。最终 root `/World/RM75Mount/RM75/root_joint` 为单一 15-DOF articulation；阶段 E 轨迹后端已接通 `/rm75_joint_trajectory_controller/joint_trajectory` → `/joint_command`。
- 本机 `fasim-isaac:5.1.0-rm75-lab232` 已过 C++ overlay、Mink、Isaac Lab 2.3.2/Mimic/Robomimic 空场景物理门禁；4090 尚未部署。v003 已过 100 次 reset、20/60 Hz 同步、EEF/把手 observation、Quest A=人工成功/B=放弃与 HDF5 契约；正式 manager/Recorder adapter/Quest live 仍未完成。
- 旧内容的边界清单见 `docs/legacy/README.md`；迁移完成前不直接删除历史资产。
- 稳定技术细节与完整命令由 `PROJECT_SETUP.md` 唯一负责。

## Isaac Sim 文档核验（硬规则）

- 每次涉及 Isaac Sim 的模型、USD、物理、传感器、ROS 2、控制、GUI 或 MimicGen 工作，先查固定版本 `5.1.0` 的 NVIDIA 官方页面。
- 回答结论和操作建议必须附对应的官方文档直链；本地容器、USD 和运行结果另行实测，不能用教程替代本地事实。
- 官方资料按需阅读，不再下载整站；入口、页面清单和版本边界见 `docs/reference/isaac_sim_5_1_ros2_first.md`。

## 硬边界

- 不重新构建已有镜像，除非用户明确要求。
- 项目在容器内只读挂载；只让 cache、logs 和输出目录可写。
- `outputs/`、`.cache/`、数据集、权重不提交。
- 不访问或初始化当前任务不需要的私有资产。
- 相机不得按冰壶位置动态瞄准；腕部相机与夹爪必须保持固定外参并随末端同步运动。
- MimicGen 环境的 reset、step、目标/对象位姿和成功信号必须可自动测试。

## 功能完成与自动提交

1. 将改动限定为一个独立功能或修复。
2. 运行语法、USD/Isaac 加载、渲染或其他适配验证。
3. 对视觉功能必须人工查看截图并交叉确认物体身份与构图。
4. 运行 `git diff --check`，检查暂存范围。
5. 立即用 `git-lyj` 自动提交中文摘要。
6. 用 `git log -1` 确认提交；有意义的验证写入 `docs/run_log.md`。

## 中断与恢复

- 中断、压缩或恢复后，先确认最新请求、`pwd`、Git 根目录、项目身份、本文件和 `AGENTS.md`。
- 恢复审计：`git status --short`、`git log --oneline -5`、`context_index.md` 和一个相关 mode。
- 以仓库、提交、产物和日志为准；对话摘要只作线索。
- 长任务检查点包含：目标、已完成、剩余、文件/提交、阻塞、下一命令。

## 写回分类

- `critical`：默认镜像、场景、入口、相机/机器人关系、运行边界变化；同轮更新唯一归属文档。
- `incident`：错误判断、运行故障、遮挡、加载失败；更新 `docs/problem_log.md`，必要时补决策记录。
- `batch`：一组完成的验证；合并写入 `docs/run_log.md`。
- `ephemeral`：探索性检查和无新事实的成功操作；默认不写记忆。
- `artifact`：截图、日志包、标定结果；放产物目录，必要时由冷文档引用。

## 记忆审计

- 稳定默认事实是否变化？唯一归属文件是谁？
- 属于哪种写回分类？问题是否记录了根因和防复发项？
- 功能是否已独立提交并验证最新提交？
- cache 文件是否超预算或出现重复事实？

## 回答协议
- 先给结论，再给实现状态、验证证据、文件/提交入口和下一步。
- 若视觉结果未实际查看，不得宣称构图正确。
