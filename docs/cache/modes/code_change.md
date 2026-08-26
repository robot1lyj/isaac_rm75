# 模式：代码与配置修改

用于代码、USD、脚本、配置和文档改动。

## 默认流程

1. 读取 `AGENTS.md`、核心记忆和改动所对应的唯一技术文档。
2. 检查 `git status --short`，保护用户已有改动。
3. 只完成一个边界清晰的功能。
4. 运行与风险相称的验证和 `git diff --check`。
5. 检查 diff 范围，立即自动提交中文摘要。
6. 检查 `git log -1` 与状态；必要时写回问题或运行日志。

## 默认验证

- Python：`python3 -m py_compile <scripts>`。
- Shell：`bash -n <scripts>`。
- USD/场景：在本机 4060 Ti 的当前 Isaac 镜像中运行对应的
  `scripts/validate_rm75_scout_curling_scene_v*.py`。
- 相机：运行当前任务相机采集入口，并实际查看腕部与全局视角的真实像素。

## 提交边界

- 一项功能一个提交，文档随所属功能一并提交。
- 精确提交历史以 Git 为准，不在热记忆里复制完整日志。
- 用户已授权提交后 push `origin/main`；禁止提交生成输出、cache、权重和数据集。

## 写回

- 入口或稳定技术事实：`PROJECT_SETUP.md`。
- 仓库级流程：`AGENTS.md` 或核心记忆。
- 问题与防复发：`docs/problem_log.md`。
- 重要验证结果：`docs/run_log.md`。
