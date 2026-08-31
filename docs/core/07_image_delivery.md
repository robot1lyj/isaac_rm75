# 07 镜像与新机器交接

交接内容由 GitHub 项目代码和 Docker 镜像归档组成。数据集、视频、缓存、运行日志和权重不
属于代码交付；如需移交，应使用独立的数据交付流程。

本文中的 Docker 镜像是包含 Isaac Sim 运行环境的可加载软件包；`x86_64` 表示常见的英特尔或
AMD 64 位主机架构；zstd 是压缩工具；SHA-256 是用于确认文件未损坏的校验摘要。

## 1. 固定信息

```text
Git 仓库：git@github.com:robot1lyj/isaac_rm75.git
分支：main
镜像标签：fasim-isaac:5.1.0-rm75-lab232
镜像平台：linux/amd64
已验证 GPU：RTX 4060 Ti 8 GB
```

镜像包含 Isaac Sim、Omniverse Kit 及相关组件，应仅通过受控存储或受控网络传输。交付方与
接收方均应遵守适用的 NVIDIA 许可条款；镜像归档不上传到 GitHub。

## 2. 导出镜像

确认镜像、代码提交和磁盘空间后执行：

```bash
cd /storage1t/isaac_sim
docker image inspect fasim-isaac:5.1.0-rm75-lab232
git status --short
git rev-parse HEAD
df -h /storage1t

export RM75_HANDOFF_DIR=/storage1t/rm75-handoff
install -d -m 0755 "$RM75_HANDOFF_DIR"
git rev-parse HEAD > "$RM75_HANDOFF_DIR/project-commit.txt"
docker image inspect fasim-isaac:5.1.0-rm75-lab232 \
  > "$RM75_HANDOFF_DIR/image-inspect.json"
docker image save fasim-isaac:5.1.0-rm75-lab232 \
  | zstd -T0 -10 \
  -o "$RM75_HANDOFF_DIR/fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst"
```

生成完整性校验文件：

```bash
zstd -t "$RM75_HANDOFF_DIR/fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst"
cd "$RM75_HANDOFF_DIR"
sha256sum fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst \
  image-inspect.json project-commit.txt > SHA256SUMS
sha256sum -c SHA256SUMS
```

交付目录应包含镜像归档、`image-inspect.json`、`project-commit.txt` 和 `SHA256SUMS`。

## 3. 准备新机器

新机器应为 `x86_64`，安装兼容的 NVIDIA 驱动、Docker Engine、NVIDIA Container Toolkit
和 `zstd`。安装后先运行 `nvidia-smi` 并完成 Docker GPU 验证。其他 GPU 型号需要重新执行
显存和运行验证。

- [Docker Engine on Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
- [NVIDIA Container Toolkit Installation](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)
- [Isaac Sim 5.1 System Requirements](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/requirements.html)

## 4. 校验并加载镜像

```bash
cd /path/to/rm75-handoff
sha256sum -c SHA256SUMS
zstd -t fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst
zstd -dc fasim-isaac_5.1.0-rm75-lab232_linux-amd64.tar.zst \
  | docker image load
docker image inspect fasim-isaac:5.1.0-rm75-lab232
```

必须使用 `docker image save/load`，以保留镜像层和标签；不得使用
`docker export/import` 替代。

## 5. 拉取项目

配置 GitHub SSH 密钥后执行：

```bash
git ls-remote git@github.com:robot1lyj/isaac_rm75.git refs/heads/main
git clone git@github.com:robot1lyj/isaac_rm75.git /storage1t/isaac_sim
cd /storage1t/isaac_sim
git checkout main
git pull --ff-only origin main
```

如需复现交接时的固定提交：

```bash
git checkout "$(tr -d '[:space:]' < /path/to/rm75-handoff/project-commit.txt)"
```

仓库不依赖外部 USD 子模块。Isaac Lab、Mimic 和 ROS 2 已包含在派生镜像中，无需在宿主机
重复安装；运行脚本以只读方式挂载项目，并单独创建 `outputs/` 和 `.cache/`。

## 6. 新机器验证

```bash
cd /storage1t/isaac_sim
python3 scripts/validate_rm75_image.py
python3 -m unittest discover -s tests -p 'test_*.py'
ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh
bash -n scripts/run_rm75_vr_collection.sh \
  scripts/run_rm75_vr_to_mimic.sh \
  scripts/run_rm75_scripted_to_mimic.sh
git status --short
```

完成静态检查后运行最小 headless reset，并在涉及相机时查看实际渲染像素。全部通过后可按
[`02_vr_collection.md`](02_vr_collection.md) 开始 Quest 遥操作采集。

## 官方依据

- [Docker image save](https://docs.docker.com/reference/cli/docker/image/save/)
- [Isaac Sim 5.1 Licenses](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/common/licenses-isaac-sim.html)
- [Isaac Sim 5.1 Python Installation](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/installation/install_python.html)
