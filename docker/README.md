# RM75 FASIM 派生镜像

`fasim-isaac:5.1.0` 是 NVIDIA/FaSim 的固定基础镜像，不在仓库里重建。这里的
`Dockerfile.fasim-isaac-rm75` 只生成一个派生标签，把 RM75 控制核心、规划 URDF、ROS 2
源包（含 C++ `isaac_vr`）、Mink、固定提交的 Isaac Lab 2.3.2、Isaac Lab Mimic 和
Robomimic 0.4.0 放进镜像。完整 Jazzy 只用于多阶段编译，最终仍是单个 FASIM 运行容器：

```bash
export ACCEPT_EULA=Y
docker buildx build --builder default --load --pull=false --network host --progress plain \
  --build-arg BASE_IMAGE=fasim-isaac:5.1.0 \
  --build-arg ROS_BUILDER_IMAGE=ros:jazzy-ros-base@sha256:2589a8fba5257307857890173c069852c2abf913a0be7970f172478baecb09e4 \
  -f docker/Dockerfile.fasim-isaac-rm75 \
  -t fasim-isaac:5.1.0-rm75-lab232 .
```

Isaac Lab 固定为提交 `37ddf626871758333d6ed89cf64ad702aef127d0`（tag `v2.3.2`）。
Dockerfile 安装与官方 `./isaaclab.sh --install robomimic` 相同的基础扩展、Mimic 和
Robomimic，但拆成可缓存构建层，也不额外安装 SB3、RSL-RL、SKRL 或 rl_games。运行时门禁：

`constraints.isaaclab-2.3.2.txt` 固定了已在 Isaac Sim 5.1 上验证的 Pinocchio/CMeel
依赖链，防止 v2.3.2 的宽松下限在未来解析到要求 NumPy 2 的新版本。

```bash
mkdir -p .cache/isaaclab-runtime/{kit-cache,kit-logs,kit-data}
docker run --rm --gpus all --network host \
  --user ubuntu --env HOME=/home/ubuntu --env PYTHONUNBUFFERED=1 \
  --env ACCEPT_EULA=Y --env PRIVACY_CONSENT=Y \
  --volume "$PWD/.cache/isaaclab-runtime/kit-cache:/isaac-sim/kit/cache" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-logs:/isaac-sim/kit/logs" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-data:/isaac-sim/kit/data" \
  --entrypoint /isaac-sim/python.sh \
  fasim-isaac:5.1.0-rm75-lab232 \
  /opt/rm75/scripts/test_rm75_isaaclab_runtime.py
```

当前标签不重建时，下午可把代码仓库只读挂载并直接运行最新 manager gate；Dockerfile 已
包含同一脚本和任务包，下一次明确重建派生镜像后可改用 `/opt/rm75/scripts/`：

```bash
docker run --rm --gpus all --network host \
  --user ubuntu --env HOME=/home/ubuntu --env PYTHONUNBUFFERED=1 \
  --env ACCEPT_EULA=Y --env PRIVACY_CONSENT=Y \
  --env PYTHONPATH=/workspace/FaSim-Isaac/source/rm75_curling_mimic:/workspace/FaSim-Isaac \
  --volume "$PWD:/workspace/FaSim-Isaac:ro" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-cache:/isaac-sim/kit/cache" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-logs:/isaac-sim/kit/logs" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-data:/isaac-sim/kit/data" \
  --entrypoint /isaac-sim/python.sh \
  fasim-isaac:5.1.0-rm75-lab232 \
  /workspace/FaSim-Isaac/scripts/test_rm75_curling_manager_env.py \
  --scene /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd \
  --steps 2
```

2026-08-26 本机验收镜像为
`sha256:8e66c09751b5eb8b8bd17365905899de91849ab2e8274fb392fa8d0dd1865d54`
（17,944,306,036 bytes）。门禁会真实创建 `SimulationContext`、reset 并推进一个物理步；
4090 尚未同步或重建，因此服务器默认标签仍是 `fasim-isaac:5.1.0`。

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

当前 Dockerfile 不把派生镜像覆盖回 `fasim-isaac:5.1.0`。本机派生镜像已通过 C++
overlay、Mink 和 Isaac Lab/Robomimic 空场景门禁，并用只读源码挂载通过 v003 Gym/
manager reset、step、观测和双指过滤接触张量门禁；当前镜像 ID 未因本次源码修改而重建。
4090 仍未重建，Quest live、禁止碰撞和 RecorderManager 尚未验收。第一阶段 launch 仍
使用已验证的 compatibility trajectory backend，不冒充正式 Controller Manager。

依赖版本依据 Mink 官方 `pyproject.toml`：
[Mink 1.1.0 metadata](https://raw.githubusercontent.com/kevinzakka/mink/v1.1.0/pyproject.toml)。
Mink 的 API/任务用法见 [quickstart](https://kevinzakka.github.io/mink/tutorial/quickstart.html)
和 [inverse kinematics API](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)。
