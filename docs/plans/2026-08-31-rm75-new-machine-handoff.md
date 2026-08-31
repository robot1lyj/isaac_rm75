# RM75 新机器交接任务：镜像迁移与本地安装

状态：**交给新 Agent 执行。** 本文不是运行结果；只有完成第 8 节验收后，才能把状态改为完成。

## 1. 目标

在当前 RTX 4060 Ti 主机上制作可校验的交接包，并在一台干净的新机器上恢复：

1. `fasim-isaac:5.1.0-rm75-lab232` 派生镜像；
2. 从 GitHub 拉取的项目代码和固定提交；
3. Git 不包含但正式运行必需的 v003 场景与 D2A production manifest；
4. 三个一键入口和最小 headless reset 门禁。

交接只覆盖虚拟仿真。不要上传 `outputs/` 全目录、数据集、视频、缓存或权重，不要在迁移时
重建 Isaac Sim 基础镜像。镜像归档只通过授权的受控通道交付，不公开发布；接收方仍需接受
适用的 NVIDIA/Isaac Sim 许可条款。

## 2. 新 Agent 必须先解决的风险

当前主仓库只有内网 `origin`，没有已验证的 GitHub 主仓库地址；顶层子模块使用 GitHub SSH
URL；正式 runtime layer 又引用被 `.gitignore` 排除的
`outputs/gui_assembly/RM75_scout_curling_scene_v003.usd`，VR 采集还依赖同样不会随 Git clone
下来的 `outputs/datasets/rm75_mimic/d2a_reset_scan.json`。因此仅执行 `docker save/load` 和
普通 `git clone` 不能完成交接。新 Agent 必须先确认并记录真实 GitHub URL，把本次固定提交
发布到其 `main`，验证新机器对两个必要子模块的访问，再制作只含必要 USD 与 D2A manifest
的独立资产包；不得把整个 `outputs/` 强制提交到 Git，也不得用未经验证的占位 URL 宣称完成。

### 2.1 GitHub 地址门禁

仓库当前没有可证明存在的 GitHub 主仓库，本文故意不虚构地址。新 Agent 必须取得授权后的
真实地址，并把以下占位值替换成可访问 URL：

```bash
export PROJECT_GIT_URL=https://github.com/REPLACE_WITH_OWNER/isaac-sim-rm75.git
```

完成前必须在未登录 GitHub 的干净环境执行：

```bash
git ls-remote "$PROJECT_GIT_URL" refs/heads/main
```

若主仓库是私有仓库，应明确 PAT/SSH 的配置方法，并在验收中使用与收件人相同的凭据。
不要静默修改当前内网 `origin`，也不要把 GitHub 地址写成已经可用，除非实际 clone 通过。

### 2.2 子模块门禁

当前产品需要以下固定提交管理的顶层子模块：

```text
robots/
environment/fiveages_env/
```

`.gitmodules` 当前使用 GitHub SSH。Agent 应逐个确认仓库是否公开：公开仓库可把顶层 URL
改成 HTTPS 并提交；私有仓库则保留 SSH，并把授权步骤写清楚。不要默认执行递归初始化所有
机器人子模块；本产品不需要的 humanoid/private 子模块不应成为安装前提。

### 2.3 非 Git 运行资产门禁

资产包只允许包含下列路径，保留原相对目录：

```text
outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd
outputs/gui_assembly/OmniPicker_physics_ready.usd
outputs/gui_assembly/curling_stone.usd
outputs/gui_assembly/scout_mini_chassis_only.usd
outputs/datasets/rm75_mimic/d2a_reset_scan.json
```

不要加入 HDF5、MP4、截图、日志、`.cache/` 或失败产物。若 Agent 发现 USD 还引用新的非 Git
文件，必须用实际加载或 USD 依赖检查证明后再扩充 allowlist，并在交接报告说明理由。

## 3. 交接包布局

最终目录固定包含：

```text
rm75-handoff-<commit>/
├── fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst
├── rm75-runtime-assets.tar.zst
├── SHA256SUMS
├── image-id.txt
├── image-inspect.json
├── project-commit.txt
└── handoff-report.md
```

镜像归档和资产归档不进入 Git。`handoff-report.md` 记录来源机器、Docker/GPU 版本、文件大小、
GitHub URL、提交号、子模块提交、校验和及新机验收结果。

## 4. 教程 A：在原机器打包并压缩镜像

### 4.1 预检

```bash
cd /storage1t/isaac_sim
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
docker image inspect "$FASIM_IMAGE"
nvidia-smi
git status --short
git rev-parse HEAD
df -h .
```

当前已观察到镜像为 `linux/amd64`，逻辑大小约 `17.95 GB`；实际归档大小以本次打包结果为准。
工作树不干净、镜像标签不存在或磁盘不足时停止，不要边修改代码边打包。

安装压缩工具后创建专用目录：

```bash
sudo apt-get update
sudo apt-get install -y zstd

export HANDOFF_ROOT=/storage1t/rm75-handoff
install -d -m 0755 "$HANDOFF_ROOT"
```

`HANDOFF_ROOT` 必须是明确的专用目录，不要指向仓库根、`/` 或用户主目录。

### 4.2 保存镜像

使用 `docker image save`，不要使用 `docker export`。`save` 会保留镜像层、标签和父层，产物可由
`docker image load` 恢复；`export` 只导出容器文件系统，不适合镜像交接。

```bash
docker image inspect "$FASIM_IMAGE" --format '{{.Id}}' \
  > "$HANDOFF_ROOT/image-id.txt"
docker image inspect "$FASIM_IMAGE" \
  > "$HANDOFF_ROOT/image-inspect.json"

docker image save "$FASIM_IMAGE" \
  | zstd -T0 -10 \
  -o "$HANDOFF_ROOT/fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst"
```

不要删除本机原镜像。压缩进程结束后确认文件非空：

```bash
test -s "$HANDOFF_ROOT/fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst"
zstd -t "$HANDOFF_ROOT/fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst"
```

### 4.3 制作最小运行资产包

```bash
cd /storage1t/isaac_sim
git rev-parse HEAD > "$HANDOFF_ROOT/project-commit.txt"

tar --zstd -cf "$HANDOFF_ROOT/rm75-runtime-assets.tar.zst" \
  outputs/gui_assembly/RM75_scout_curling_scene_v003.usd \
  outputs/gui_assembly/Realman_RM75_camera_physics_ready.usd \
  outputs/gui_assembly/OmniPicker_physics_ready.usd \
  outputs/gui_assembly/curling_stone.usd \
  outputs/gui_assembly/scout_mini_chassis_only.usd \
  outputs/datasets/rm75_mimic/d2a_reset_scan.json

tar --zstd -tf "$HANDOFF_ROOT/rm75-runtime-assets.tar.zst"
```

列表必须与第 2.3 节一致。不要为了方便把整个 `outputs/` 打进去。

### 4.4 生成完整性校验

```bash
cd "$HANDOFF_ROOT"
sha256sum \
  fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst \
  rm75-runtime-assets.tar.zst \
  image-id.txt image-inspect.json project-commit.txt \
  > SHA256SUMS
sha256sum -c SHA256SUMS
```

把整个 `HANDOFF_ROOT` 通过受控移动硬盘、内网文件服务器或 `scp` 传到新机器；Git 只传代码，
不用于传镜像和运行资产。

## 5. 教程 B：准备新的 Ubuntu/NVIDIA 主机

本项目唯一已验证基准是 RTX 4060 Ti 8 GB、Linux `amd64`。其他 GPU 可以评估，但不能在没有
实际门禁时写成等价支持。

### 5.1 系统预检

```bash
uname -m
nvidia-smi
df -h
```

期望 `x86_64`，NVIDIA 驱动正常，并有足够空间同时存放压缩包、解压后的 Docker 层、仓库、
cache 和后续 outputs。硬件与驱动先按 Isaac Sim 5.1.0 官方要求确认。

### 5.2 安装 Docker Engine

优先使用 Docker 官方 Ubuntu apt 仓库。以下是交接时的官方流程摘要，执行前仍应核对链接中的
当前版本要求：

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git zstd
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

. /etc/os-release
sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${UBUNTU_CODENAME:-$VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
sudo usermod -aG docker "$(id -un)"
```

退出并重新登录，使 `docker` 组生效，再运行 `docker run --rm hello-world`。Docker 组具有接近
root 的权限，只给实际执行项目的受信任用户。项目一键脚本直接调用非 root `docker`，只验证
`sudo docker` 不算安装完成。若机器已有 Docker，不要盲目卸载；先记录版本并验证兼容性。

### 5.3 安装并配置 NVIDIA Container Toolkit

先确保宿主 `nvidia-smi` 正常，再按 NVIDIA 官方安装指南配置 apt 仓库并安装 toolkit：

```bash
sudo apt-get update
sudo apt-get install -y --no-install-recommends ca-certificates curl gnupg2
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor \
  -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null

sudo apt-get update
export NVIDIA_CONTAINER_TOOLKIT_VERSION=1.20.0-1
sudo apt-get install -y \
  nvidia-container-toolkit="$NVIDIA_CONTAINER_TOOLKIT_VERSION" \
  nvidia-container-toolkit-base="$NVIDIA_CONTAINER_TOOLKIT_VERSION" \
  libnvidia-container-tools="$NVIDIA_CONTAINER_TOOLKIT_VERSION" \
  libnvidia-container1="$NVIDIA_CONTAINER_TOOLKIT_VERSION"
```

版本号取自本文编写时的官方指南；执行时若官方稳定版本已经变化，Agent 应按官方页面更新并
在 `handoff-report.md` 记录实际版本。安装后配置 Docker：

```bash
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
sudo docker run --rm --gpus all ubuntu:24.04 nvidia-smi
```

如果新机器离线，应由 Agent 另行准备官方 `.deb` 离线包；不要假设镜像归档包含宿主驱动、
Docker Engine 或 NVIDIA Container Toolkit。

## 6. 教程 C：新机器加载镜像并拉取项目

本项目的“本地安装”定义为：加载固定派生镜像、clone 固定代码、初始化必要子模块、恢复最小
runtime 资产并通过门禁。Isaac Lab、Mimic、Robomimic、ROS 2 overlay 和项目 Python package
已经装在派生镜像中；不要在宿主机再执行 pip editable install 或 colcon build。

### 6.1 校验并加载镜像

```bash
export HANDOFF_ROOT=/data/rm75-handoff
cd "$HANDOFF_ROOT"
sha256sum -c SHA256SUMS
zstd -t fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst

sudo docker image load \
  --input fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst
sudo docker image inspect fasim-isaac:5.1.0-rm75-lab232
```

`docker image load` 会直接解压 zstd 归档并恢复镜像层与标签，不需要先落一个更大的 `.tar`。
若接收机 Docker 版本不支持该压缩格式，应先升级到本文验证的兼容版本，不另写分叉流程。

对比新机镜像 ID：

```bash
sudo docker image inspect fasim-isaac:5.1.0-rm75-lab232 \
  --format '{{.Id}}'
cat image-id.txt
```

两者必须完全一致。`docker load` 已恢复正确标签时不要重复 retag。

### 6.2 从 GitHub 拉取固定代码

以下 URL 必须由 Agent 在第 2.1 节确认后替换，禁止直接复制占位值执行：

```bash
export PROJECT_GIT_URL=https://github.com/REPLACE_WITH_OWNER/isaac-sim-rm75.git
export PROJECT_ROOT=/storage1t/isaac_sim

git clone --branch main "$PROJECT_GIT_URL" "$PROJECT_ROOT"
cd "$PROJECT_ROOT"

read -r EXPECTED_COMMIT < "$HANDOFF_ROOT/project-commit.txt"
test "$(git rev-parse HEAD)" = "$EXPECTED_COMMIT"
```

若检查失败，说明 GitHub `main` 与镜像/资产包不是同一次交接，不要用 `git reset --hard` 强行
修正；应先发布或拉取正确提交，再继续。

只初始化当前产品需要的顶层资产：

```bash
git submodule sync -- robots environment/fiveages_env
git submodule update --init robots environment/fiveages_env
git submodule status robots environment/fiveages_env
```

两个状态行都不得以 `-` 开头。不要默认加 `--recursive` 拉取无关机器人仓库。

### 6.3 恢复非 Git 运行资产

新 clone 中这些路径应不存在；若已存在，先停止并核对来源，不要覆盖未知文件。

```bash
cd "$PROJECT_ROOT"
test ! -e outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
test ! -e outputs/datasets/rm75_mimic/d2a_reset_scan.json

tar --zstd -xf "$HANDOFF_ROOT/rm75-runtime-assets.tar.zst" \
  -C "$PROJECT_ROOT"

test -s outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
test -s outputs/datasets/rm75_mimic/d2a_reset_scan.json
git check-ignore outputs/
git status --short
```

`git status --short` 必须不显示这些资产，禁止 `git add -f outputs/...`。

## 7. 新机器最小安装验证

### 7.1 镜像与依赖

```bash
cd "$PROJECT_ROOT"
export FASIM_IMAGE=fasim-isaac:5.1.0-rm75-lab232
export ACCEPT_EULA=Y

python3 scripts/validate_rm75_image.py
sudo docker run --rm --gpus all \
  --entrypoint /bin/bash "$FASIM_IMAGE" -lc \
  'nvidia-smi -L && /isaac-sim/python.sh -c "import isaaclab, isaaclab_mimic, robomimic, rm75_curling_mimic; print(\"RM75_IMAGE_IMPORT_OK\")"'
```

### 7.2 入口与 runtime 资产

```bash
./scripts/run_rm75_vr_collection.sh --help
./scripts/run_rm75_vr_to_mimic.sh --help
./scripts/run_rm75_scripted_to_mimic.sh --help

test -f scenes/rm75_curling_runtime.usda
test -f outputs/gui_assembly/RM75_scout_curling_scene_v003.usd
test -f outputs/datasets/rm75_mimic/d2a_reset_scan.json
```

### 7.3 最小 Isaac live 门禁

不要重跑 100 条数据。只运行与迁移风险直接对应的 production reset：

```bash
ACCEPT_EULA=Y ISAACSIM_GUI_MODE=headless \
RM75_RESET_MODE=reachable_xy RM75_AUTO_RESET_COUNT=9 \
./scripts/run_rm75_vr_reset_runtime.sh
```

通过后检查本次日志，并确认 9 个 production anchors、单 writer、场景加载和 GPU 容器均正常。
若涉及相机交付，再启动一次 local GUI，实际查看 global/wrist 像素；不能只依据 Prim 或位姿。

## 8. 验收标准

新 Agent 只有满足以下条件才能提交完成报告：

1. 给出真实可访问的 GitHub 主仓库 URL，GitHub `main` 包含 `project-commit.txt` 指定提交；
2. 必需的两个顶层子模块可在新机器初始化到仓库固定提交；
3. 镜像归档、最小资产归档和 `SHA256SUMS` 均生成且校验通过；
4. 新机器 `docker load` 后镜像标签和 image ID 与原机器一致；
5. v003 scene 与 D2A manifest 从独立资产包恢复，仍被 Git 忽略；
6. 镜像内 GPU、Isaac Lab/Mimic/Robomimic 和项目 package import 通过；
7. 三个一键入口 help 通过，production 9-anchor headless reset 门禁通过；
8. 没有上传 `outputs/` 全目录、数据集、视频、缓存、权重或私密凭据；
9. `handoff-report.md` 记录实际命令、版本、提交、校验和、结果及剩余限制。

任何一项失败都应写入 `docs/problem_log.md`，不得用“镜像已解压”代替完整本地安装验收。

## 9. 给新 Agent 的任务话术

请执行 `docs/plans/2026-08-31-rm75-new-machine-handoff.md`。先解决 GitHub 主仓库地址、必要
子模块访问和 `outputs/` 中正式 runtime 资产不会随 Git clone 迁移的风险，再按教程制作
“镜像归档 + 精确 Git 提交 + 最小资产包”三件套，并在干净的新机器完成 checksum、
`docker load`、GitHub clone、资产恢复、GPU/import、三个入口和 9-anchor headless reset 验收。
不要上传完整 outputs，不要递归拉取无关机器人资产，不要重建基础镜像，也不要把占位 URL、
自动门禁或单纯镜像加载写成已完成。最终提交实际 GitHub URL、提交号、镜像 ID、文件大小、
校验和、子模块状态、验证结果和未完成边界。

## 10. 官方依据

- [Docker：docker image save](https://docs.docker.com/reference/cli/docker/image/save/)
- [Docker：docker image load](https://docs.docker.com/reference/cli/docker/image/load/)
- [Docker Engine：Ubuntu 安装](https://docs.docker.com/engine/install/ubuntu/)
- [NVIDIA Container Toolkit：安装与 Docker 配置](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- [Isaac Sim 5.1.0：System Requirements](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)
