# RM75 FASIM 派生镜像

`fasim-isaac:5.1.0` 是 NVIDIA/FaSim 的固定基础镜像，不在仓库里重建。这里的
`Dockerfile.fasim-isaac-rm75` 只生成一个派生标签，把 RM75 控制核心、规划 URDF、ROS 2
源包（含 `rm75_vr_teleop`）和 Mink 运行依赖放进镜像：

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

若 4090 无法解析 PyPI，先在可联网机器下载与 Python 3.11/`x86_64` 匹配的 wheels，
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

当前 Dockerfile 不把派生镜像覆盖回 `fasim-isaac:5.1.0`。本机和 4090 均已完成一次
构建及 `RM75_MINK_RUNTIME_OK` 门禁；4090 本次使用临时 wheelhouse，构建后已移出 Git
工作树。后续构建前先确认 Docker 能访问 PyPI，或按上面的方式放入同样版本的 wheels。
`ros2_control/controller_manager` 仍需完整 ROS 2 Jazzy workspace，不能因为源包已 COPY
进镜像就宣称 Controller Manager 已安装。

依赖版本依据 Mink 官方 `pyproject.toml`：
[Mink 1.1.0 metadata](https://raw.githubusercontent.com/kevinzakka/mink/v1.1.0/pyproject.toml)。
Mink 的 API/任务用法见 [quickstart](https://kevinzakka.github.io/mink/tutorial/quickstart.html)
和 [inverse kinematics API](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)。
