# 项目维护规则

- 默认产品：固定 Scout Mini + RM75 + OmniPicker + D405 的冰壶手柄操作 Isaac Sim 场景。
- 产品边界：只做虚拟仿真，不开发、接线或验收任何真机驱动/硬件后端；ROS 2 只服务于
  仿真遥操作、控制、观测和数据生成。
- 核心开发服务器：`isaac4090-manba`（`manba@172.31.7.235`）；默认代码仓库为
  `/home/manba/lyj/isaac_sim`，本机 `/storage1t/isaac_sim` 仅作同步和备用检查；
  默认运行镜像：`fasim-isaac:5.1.0`。
- 默认协作流程：读取核心记忆，完成一个独立功能，验证，再立即自动提交。
- Git 强制规则：
  - 每个完整功能、修复或记忆变更必须形成独立提交，不把不相关改动混入同一提交。
  - 提交前运行与风险相称的验证以及 `git diff --check`；提交后检查 `git log -1` 和干净状态。
  - 使用中文提交摘要；作者固定为 `linyongjia / 991348580@qq.com`。
  - 自动提交入口：`bash /home/lyj/.codex/skills/git-lyj/scripts/auto_commit.sh <repo> "<中文摘要>"`。
  - 默认唯一同步远程为 `origin=ssh://git@172.31.10.10:2222/lyj/isaac-sim-rm75.git`；
    用户已授权每次提交后将代码推送到 `origin/main`，再让另一端通过 Git 快进同步。
  - 本机 `/storage1t/isaac_sim` 与 4090 `/home/manba/lyj/isaac_sim` 之间只用 Git
    同步代码；禁止用 SCP、rsync、手工复制或压缩包覆盖仓库文件。
  - 不向 `gitee`、`github` 等备用远程自动推送；不强推、不改写历史。发现两端分叉时
    先停止同步并审计提交图。
  - 不提交 `outputs/`、`.cache/`、数据集或大文件。
- 子模块规则：`robots/` 与 `environment/fiveages_env/` 由主仓库固定提交管理；不把子模块里的临时修改混入主项目功能。
- 运行边界：优先复用核心服务器已有镜像，不擅自重建镜像；容器内以 `ubuntu` 用户运行，
  项目只读挂载，输出目录单独可写。
- 相机验收必须查看真实渲染像素，并用全局视角交叉确认画面里的夹爪、冰壶手柄和目标区，不能只依据位姿或层级推断。
- 产物规则：截图写到 `outputs/screenshots/`，属于可再生产物，不进入 Git。
- 上下文预算：`kernel.md` 不超过 80 行，`context_index.md` 不超过 100 行，每个 mode 不超过 80 行。
- 中断/压缩恢复：先核对最新用户目标、`pwd`、Git 根目录，再读取本文件、`docs/cache/kernel.md`、索引和一个相关 mode；执行 `git status --short` 与 `git log --oneline -5`。
- 记忆归属：
  - 本文件负责仓库级硬规则。
  - `docs/cache/kernel.md` 负责默认运行链、写回和审计规则。
  - `docs/cache/context_index.md` 只负责路由。
  - `docs/cache/modes/*.md` 负责任务模式。
  - `PROJECT_SETUP.md` 负责当前场景的稳定技术事实和命令。
  - `docs/problem_log.md` 负责问题、根因、修复和防复发检查。
  - `docs/run_log.md` 负责有意义的日期化验证结果；精确提交历史以 Git 为准。
- 记忆写回：默认链路、入口、边界变化时在同一功能中更新其唯一归属文档；发生有意义的错误时更新问题日志；结束前执行记忆审计。
