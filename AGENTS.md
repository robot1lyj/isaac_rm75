# 项目维护规则

- 默认产品：固定 Scout Mini + RM75 + OmniPicker + D405 的冰壶手柄操作 Isaac Sim 场景。
- 产品边界：只做虚拟仿真；ROS 2 只服务于仿真遥操作、控制、观测和数据生成。
- 唯一运行基准：本机 RTX 4060 Ti，仓库 `/storage1t/isaac_sim`，默认派生镜像
  `fasim-isaac:5.1.0-rm75-lab232`。先在该机器跑通 VR 数据采集，再评估 Mimic 数据生成
  的显存需求；不得预设另一台计算机为运行前提。
- 默认协作流程：读取核心记忆，完成一个独立功能，验证，再立即自动提交。
- 验证必须最小且直接对应当前风险；不做逐文件哈希锁定，不为普通修复重复下载依赖或执行
  无关的全量构建。运行链变化只做编译、针对性单测和对应 live 门禁。
- Git 强制规则：
  - 每个完整功能、修复或记忆变更必须形成独立提交，不混入无关改动。
  - 提交前运行与风险相称的验证以及 `git diff --check`；提交后检查最新提交和干净状态。
  - 使用中文提交摘要；作者固定为 `linyongjia / 991348580@qq.com`。
  - 自动提交入口：`bash /home/lyj/.codex/skills/git-lyj/scripts/auto_commit.sh <repo> "<中文摘要>"`。
  - 唯一远程为 `origin=git@github.com:robot1lyj/isaac_rm75.git`；用户已授权每次提交后推送
    `origin/main`。除本次经用户明确授权的首次覆盖迁移外，不强推、不改写历史。
  - 不提交 `outputs/`、`.cache/`、数据集、权重或其他大文件。
- 资产规则：正式场景在 `assets/rm75_curling/`；`robots/` 只保留该场景的最小依赖闭包。
  不恢复完整多机器人子模块，不在 `assets/` 中保存运行输出。
- 运行边界：优先复用现有镜像，不擅自重建 Isaac Sim 基础镜像；容器内以 `ubuntu` 用户
  运行，项目只读挂载，输出目录单独可写。
- 官方资料规则：每次涉及 Isaac Sim、USD、物理、传感器、ROS 2、控制或 Mimic，先核对
  对应版本的 NVIDIA Isaac Sim 5.1.0 / Isaac Lab 2.3.2 官方文档，并在结论中给出链接。
- 相机验证必须查看真实渲染像素，并用全局视角交叉确认夹爪、冰壶手柄和任务区域；不能
  只依据位姿或 Prim 层级推断。
- 截图写到 `outputs/screenshots/`，属于可再生产物，不进入 Git。
- 上下文预算：`kernel.md` 不超过 80 行，`context_index.md` 不超过 100 行，每个 mode
  不超过 80 行。
- 中断/压缩恢复：核对最新目标、`pwd`、Git 根目录，再读取本文件、
  `docs/cache/kernel.md`、索引和一个相关 mode；执行 `git status --short` 与
  `git log --oneline -5`。
- 记忆归属：本文件存硬规则；`kernel.md` 存热事实；`context_index.md` 只路由；mode
  存任务流程；`PROJECT_SETUP.md` 存稳定技术事实与命令；问题和运行结果分别写入
  `docs/problem_log.md`、`docs/run_log.md`。
- 记忆写回：默认链路、入口或边界变化时更新唯一归属文档；有意义的错误更新问题日志；
  结束前执行记忆审计。
