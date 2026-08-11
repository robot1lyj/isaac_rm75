# 模式：本地部署与启动

用于 Docker、Isaac Sim 镜像、GPU、端口、cache 和持续运行容器。

## 默认环境

- 工作区：`/storage1t/isaac_sim`。
- 镜像：`fasim-isaac:5.1.0`。
- 容器用户：`ubuntu`，`HOME=/home/ubuntu`。
- 项目只读挂载到 `/workspace/FaSim-Isaac`。
- cache/data/logs 分别挂载到 `/isaac-sim/kit/{cache,data,logs}`。
- 空 Stage GUI 启动命令由 `scripts/run_isaac_gui.sh` 和 `PROJECT_SETUP.md` 负责。

## 验证

- 启动前确认镜像存在、GPU 可用、EULA 已接受，并让 `outputs/gui_assembly/` 可写。
- 修改场景后先做 headless 加载和短步进，再恢复长期运行容器。
- 端口冲突或已有同名容器时先只读检查状态，不直接删除。

## 边界

- 不因场景改动重建镜像。
- 不把宿主工作区整体设为容器可写。
- 生成文件只写入显式输出/cache 挂载。
- 未经用户明确要求不删除容器或 cache。
