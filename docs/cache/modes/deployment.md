# 模式：核心开发服务器部署与启动

用于 Docker、Isaac Sim 镜像、GPU、端口、cache 和持续运行容器。

## 默认环境

- 默认执行主机仍为 `isaac4090-manba`；当前 4060 交付阶段按用户要求临时在本机 `/storage1t/isaac_sim` 验证，4090 派生镜像暂停部署。
- 镜像：`fasim-isaac:5.1.0`。
- 本机交付门禁镜像：`fasim-isaac:5.1.0-rm75-lab232`；不得写成已部署到 4090。
- 容器用户：`ubuntu`，`HOME=/home/ubuntu`。
- 项目只读挂载到 `/workspace/FaSim-Isaac`。
- cache/data/logs 分别挂载到 `/isaac-sim/kit/{cache,data,logs}`。
- 空 Stage GUI 启动命令由 `scripts/run_isaac_gui.sh` 和 `PROJECT_SETUP.md` 负责。

## 4090 核心开发服务器

- SSH 别名：`isaac4090-manba`；主机 `172.31.7.235`，用户 `manba`。
- Isaac Sim、ROS 2、USD、传感器和 MimicGen 默认在该服务器运行；本机只作同步和备用检查。
- 代码根：`/home/manba/lyj/isaac_sim`；不要在 `/home/manba` 其他目录建仓库。
- Docker 与 NVIDIA Container Toolkit 已就绪，远端镜像为 `fasim-isaac:5.1.0`。
- WebRTC 无头流使用服务器 IP `172.31.7.235`，信令 TCP 49100、媒体 UDP 47998；
  NoMachine 监听 TCP 4000，SSH 监听 TCP 22。Docker Registry 超时时从本机下载并
  通过 SSH 传输，镜像加载前必须校验哈希。
- 代码同步远程固定为
  `ssh://git@172.31.10.10:2222/lyj/isaac-sim-rm75.git`；本机和 4090 都使用
  `origin/main`。提交后按“推送 → 另一端 `pull --ff-only` → 校验哈希”的顺序同步，
  不用 SCP/rsync 复制代码。SCP 仅可用于镜像、依赖或明确排除在 Git 外的部署产物。

## 验证

- 启动前确认镜像存在、GPU 可用、EULA 已接受，并让 `outputs/gui_assembly/` 可写。
- 修改场景后先做 headless 加载和短步进，再恢复长期运行容器。
- 端口冲突或已有同名容器时先只读检查状态，不直接删除。

## 边界

- 不因场景改动重建镜像。
- 不把宿主工作区整体设为容器可写。
- 生成文件只写入显式输出/cache 挂载。
- 未经用户明确要求不删除容器或 cache。
