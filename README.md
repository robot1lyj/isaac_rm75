# FaSim-Isaac

FaSim-Isaac 是第五纪仿真平台的 Isaac Sim 资产快速部署仓库。当前项目以
`172.31.7.235` 的 RTX 4090 服务器为核心开发环境，默认通过 Docker 运行
Isaac Sim 5.1.0，并以 ROS 2-first 路线接入固定 Scout Mini、RM75、OmniPicker、D405
和冰壶任务。项目只做虚拟仿真，最终接入 Isaac Lab Mimic 数据生成链。

> RM75 + OmniPicker 当前装配教程、远端启动方式及 Docker 路径见 [PROJECT_SETUP.md](PROJECT_SETUP.md) 和
> [GUI 装配教程](docs/tutorials/rm75_omnipicker_gui_assembly.md)。
> 项目维护先读 [AGENTS.md](AGENTS.md) 与 [核心记忆](docs/cache/kernel.md)，按 [上下文索引](docs/cache/context_index.md) 选择任务模式；问题复盘见 [docs/problem_log.md](docs/problem_log.md)。

## 当前主线与核心文档

第一阶段只做“闭合夹爪抓住冰壶把手并稳定保持”，不推动、不抬起冰壶。核心文档必须
按编号阅读，入口为 [docs/core/README.md](docs/core/README.md)：

1. [任务范围](docs/core/01_task_scope.md)
2. [场景与规划模型契约](docs/core/02_scene_contract.md)
3. [VR 实测准备](docs/core/03_vr_teleop_readiness.md)
4. [官方 Mimic 实现路线](docs/core/04_mimic_official_pipeline.md)
5. [实施与验收顺序](docs/core/05_acceptance_sequence.md)

当前默认场景为 `outputs/gui_assembly/RM75_scout_curling_scene_v003.usd`（可再生产物，
不进入 Git）。它冻结 `work_ready`，并提供 `720×640` 场景相机与 `225×225` D405 腕部
相机；路径、构建和采集命令见 [v003 双相机契约](docs/reference/rm75_scout_curling_v003_cameras.md)。

## 快速开始

### 0. 进入核心开发服务器

本机已配置 SSH 别名；也可以通过 NoMachine 连接服务器 TCP 4000 后打开终端：

```bash
ssh isaac4090-manba
cd /home/manba/lyj/isaac_sim
```

不要在本机 4060 Ti 上启动 Isaac Sim GUI。两端代码只通过 `origin/main` 同步；禁止
用 SCP、rsync 或手工覆盖仓库。服务器代码仓库唯一位置是
`/home/manba/lyj/isaac_sim`。

### 1. 获取主仓库（首次部署时）

```bash
git clone git@github.com:fiveages-sim/FaSim-Isaac.git
cd FaSim-Isaac
```

### 2. 初始化资产（仓库尚未完整同步时）

`init_repo.sh` 会依赖仓库权限和网络拉取子模块；Docker/Isaac Sim 启动前先确认
`robots/` 与 `environment/fiveages_env/` 已存在。网络不稳定时在本机下载后传到
服务器，不要在代码仓库内保存 Docker 镜像归档。

```bash
./init_repo.sh
```

脚本运行后首先选择操作类型：

#### 操作 1：初始化仓库（拉取子模块并切换到目标分支）

提供三种初始化模式：

- **模式 1（默认）**：仅拉取 public 资产，适用于外部用户，无需内部仓库访问权限
- **模式 2**：拉取全部资产（含 private），需要内部仓库访问权限
- **模式 3（W2）**：顶层子模块全部拉取，`robots` 目录使用稀疏检出只保留 W2 相关目录（FiveAges_W2、Marvin、Dual_Stand1、sensors、grippers、dexhands），并仅初始化对应的 private 嵌套子模块

脚本会自动完成子模块初始化、分支切换并更新到最新提交。

#### 操作 2：配置环境

- **Isaac ROS2 Jazzy Workspace（历史可选项）**：会下载 ROS workspace 并写入
  `isaac_jazzy_ws/` 与 `~/.bashrc`。当前 RM75 项目不把它作为默认运行环境；ROS 2
  description、Isaac Sim 和控制节点优先使用 `fasim-isaac:5.1.0` 内嵌 runtime，
  不要为了当前路线额外建立 DDS 容器或宿主机 ROS 2 工作区。

### 3. 启动当前 Isaac Sim GUI 入口

```bash
export ACCEPT_EULA=Y
./scripts/run_isaac_gui.sh
```

该入口在 `fasim-isaac:5.1.0` 容器中启动空 Stage WebRTC GUI，不自动加载任务场景。
进入 GUI 后执行 `File > New Stage`，再按 [GUI 装配教程](docs/tutorials/rm75_omnipicker_gui_assembly.md)
添加 RM75、D405 末端外观和 OmniPicker。旧的 `run.sh` 仅作历史启动脚本，不是当前
项目入口。

---

## 文件结构

```
FaSim-Isaac/
├── init_repo.sh                  # 一键初始化脚本
├── run.sh                        # 历史 Isaac Sim 启动脚本（不作为当前入口）
├── submodules_visibility.conf    # 嵌套子模块 public / private 配置
├── robots/                       # 机器人 USD 资产（Git 子模块）
├── environment/
│   ├── fiveages_env/             # 场景 USD 资产（Git 子模块）
│   └── fa-project-usd/           # Fa Project USD 资产（Git 子模块，private）
└── isaac_jazzy_ws/               # 历史可选工作空间（当前路线默认不生成）
```

`robots` 内按类型分子目录：人形（humanoid）、机械臂（manipulators）、夹爪（grippers）、灵巧手（dexhands）、传感器（sensors）、支架（stands）等；`environment` 下为场景与项目相关 USD。具体机型与文件名可直接在对应目录中查看。

---
