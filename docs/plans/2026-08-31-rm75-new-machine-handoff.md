# RM75 新机器交接教程

本教程交付两项内容：GitHub 代码和本地派生镜像。正式场景、最小机器人 USD 与 production
reset 清单均已进入 Git；`outputs/`、数据集、视频、缓存和权重不参与交接。

## 1. 固定信息

```text
代码：git@github.com:robot1lyj/isaac_rm75.git
分支：main
镜像：fasim-isaac:5.1.0-rm75-lab232
架构：linux/amd64
已验证硬件：RTX 4060 Ti 8 GB
```

镜像归档体积很大，只通过移动硬盘、内网文件服务或受控 `scp` 交付，不进入 GitHub。接收方
仍需接受适用的 NVIDIA/Isaac Sim 许可条款。

## 2. 原机器：打包并压缩镜像

安装 `zstd`，确认镜像和代码状态：

```bash
sudo apt-get update
sudo apt-get install -y zstd
cd /storage1t/isaac_sim
docker image inspect fasim-isaac:5.1.0-rm75-lab232
git status --short
git rev-parse HEAD
df -h /storage1t
```

只在工作树干净、镜像存在且磁盘空间足够时继续。创建独立交接目录：

```bash
export RM75_HANDOFF_DIR=/storage1t/rm75-handoff
install -d -m 0755 "$RM75_HANDOFF_DIR"
git rev-parse HEAD > "$RM75_HANDOFF_DIR/project-commit.txt"
docker image inspect fasim-isaac:5.1.0-rm75-lab232 \
  > "$RM75_HANDOFF_DIR/image-inspect.json"
docker image save fasim-isaac:5.1.0-rm75-lab232 \
  | zstd -T0 -10 \
  -o "$RM75_HANDOFF_DIR/fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst"
```

校验归档完整性：

```bash
zstd -t "$RM75_HANDOFF_DIR/fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst"
cd "$RM75_HANDOFF_DIR"
sha256sum fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst \
  image-inspect.json project-commit.txt > SHA256SUMS
sha256sum -c SHA256SUMS
```

交接目录最终只需四个文件：镜像归档、`image-inspect.json`、`project-commit.txt` 和
`SHA256SUMS`。不要打包 `outputs/`。

## 3. 新机器：系统准备

先确认 `x86_64`、NVIDIA 驱动、GPU 和磁盘：

```bash
uname -m
nvidia-smi
df -h
```

然后按官方教程安装 Docker Engine 与 NVIDIA Container Toolkit，并完成 Docker GPU 验证：

- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [NVIDIA Container Toolkit install guide](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- [Isaac Sim 5.1 system requirements](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)

项目只验证过 RTX 4060 Ti 8 GB；其他 GPU 必须重新执行显存与 live 门禁。

## 4. 新机器：校验并加载镜像

把交接目录复制到新机器后执行：

```bash
cd /path/to/rm75-handoff
sha256sum -c SHA256SUMS
zstd -t fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst
zstd -dc fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst \
  | docker image load
docker image inspect fasim-isaac:5.1.0-rm75-lab232
```

这里必须使用 `docker image save/load`，不能用 `docker export/import`；后者不会保留完整镜像层
和标签。加载完成后保留归档，直到第 6 节验收通过。

## 5. 新机器：拉取项目并本地安装

配置可访问 GitHub 的 SSH key，然后克隆固定仓库：

```bash
git ls-remote git@github.com:robot1lyj/isaac_rm75.git refs/heads/main
git clone git@github.com:robot1lyj/isaac_rm75.git /storage1t/isaac_sim
cd /storage1t/isaac_sim
git checkout main
git pull --ff-only origin main
```

如需复现交接时的精确版本，用交接文件中的提交号：

```bash
cd /storage1t/isaac_sim
git checkout "$(tr -d '[:space:]' < /path/to/rm75-handoff/project-commit.txt)"
```

仓库不再使用外部 USD 子模块，无需执行 `git submodule update`。场景和 reset 资产应直接存在：

```bash
test -f assets/rm75_curling/RM75_scout_curling_scene_v003.usd
test -f assets/rm75_curling/d2a_reset_scan.json
test -f robots/manipulators/Realman_RM75/configuration/Realman_RM75_base.usd
test -f robots/grippers/OmniPicker/configuration/OmniPicker_base.usd
```

“本地安装”不需要在宿主机重复安装 Isaac Lab、Mimic 或 ROS 2；这些依赖已在派生镜像中。
仓库由一键脚本只读挂载，`outputs/` 与 `.cache/` 在首次运行时创建。

## 6. 最小验收

```bash
cd /storage1t/isaac_sim
python3 scripts/validate_rm75_image.py
python3 -m unittest discover -s tests -p 'test_*.py'
ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh
bash -n scripts/run_rm75_vr_collection.sh \
  scripts/run_rm75_vr_to_mimic.sh \
  scripts/run_rm75_scripted_to_mimic.sh
git diff --check
git status --short
```

再在 Isaac Python 中检查 USD 引用，并运行一次最小 headless reset 门禁；具体命令以
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md) 和脚本 `--help` 为准。涉及相机时必须查看真实
渲染像素，不能只以 USD 能打开或 Prim 存在判定成功。

验收通过后可启动真人 VR：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_vr_collection.sh --tag quest_001
```

## 7. 交接完成标准

- GitHub `main` 可克隆，HEAD 与 `project-commit.txt` 一致；
- 镜像校验和通过，标签可 inspect，容器能识别 GPU；
- 正式场景、16 个最小机器人依赖和 D2A manifest 随 Git 到位；
- 静态测试、USD 引用检查和最小 reset 门禁通过；
- `outputs/` 未进入 Git，真人 VR/L2 未完成时不写成已完成。
