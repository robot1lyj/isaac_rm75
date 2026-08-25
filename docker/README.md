# RM75 FASIM 派生镜像

`fasim-isaac:5.1.0` 是 NVIDIA/FaSim 的固定基础镜像，不在仓库里重建。这里的
`Dockerfile.fasim-isaac-rm75` 只生成一个派生标签，把 RM75 控制核心、规划 URDF、ROS 2
源包（含 C++ `isaac_vr`）和 Mink 运行依赖放进镜像。完整 Jazzy 只用于多阶段编译，
最终仍是单个 FASIM 运行容器：

```bash
export ACCEPT_EULA=Y
docker build \
  --build-arg BASE_IMAGE=fasim-isaac:5.1.0 \
  -f docker/Dockerfile.fasim-isaac-rm75 \
  -t fasim-isaac:5.1.0-rm75 .
```

4090 网络受限时可使用 Docker 内置旧式 Dockerfile 解析器，避免拉取外部
`docker/dockerfile` 前端：

```bash
DOCKER_BUILDKIT=0 docker build \
  -f docker/Dockerfile.fasim-isaac-rm75 \
  -t fasim-isaac:5.1.0-rm75 .
```

若 4090 无法解析 PyPI，先在可联网机器下载与 Python 3.11 和 3.12/`x86_64` 匹配的 wheels，
临时放入 `docker/wheelhouse/`（该目录的 `*.whl` 已被 Git 忽略），再在 4090 使用：

```bash
DOCKER_BUILDKIT=0 docker build \
  --build-arg RM75_OFFLINE=1 \
  -f docker/Dockerfile.fasim-isaac-rm75 \
  -t fasim-isaac:5.1.0-rm75 .
```

wheel 只用于依赖安装，不是项目代码；构建完成后应从工作树移除，不要提交到 Git。

运行时可以令项目 GUI 使用派生镜像：

```bash
FASIM_IMAGE=fasim-isaac:5.1.0-rm75 \
  ACCEPT_EULA=Y ISAACSIM_HOST=172.31.7.235 \
  ./scripts/run_isaac_gui.sh
```

当前 Dockerfile 不把派生镜像覆盖回 `fasim-isaac:5.1.0`。旧派生镜像曾通过 Mink
runtime，但加入 `isaac_vr` 多阶段 overlay 后尚未在 4090 重建；在新镜像构建、C++ 测试
和 Quest live 门禁完成前，不把 `isaac_vr` 写成已部署。第一阶段 launch 仍使用已验证的
compatibility trajectory backend，不冒充正式 Controller Manager。

依赖版本依据 Mink 官方 `pyproject.toml`：
[Mink 1.1.0 metadata](https://raw.githubusercontent.com/kevinzakka/mink/v1.1.0/pyproject.toml)。
Mink 的 API/任务用法见 [quickstart](https://kevinzakka.github.io/mink/tutorial/quickstart.html)
和 [inverse kinematics API](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)。
