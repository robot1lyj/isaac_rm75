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

当前标签已经包含最新任务包和 manager gate；项目只读挂载只用于提供不进镜像的 v003
场景资产，执行脚本来自 `/opt/rm75/scripts/`：

```bash
docker run --rm --gpus all --network host \
  --user ubuntu --env HOME=/home/ubuntu --env PYTHONUNBUFFERED=1 \
  --env ACCEPT_EULA=Y --env PRIVACY_CONSENT=Y \
  --volume "$PWD:/workspace/FaSim-Isaac:ro" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-cache:/isaac-sim/kit/cache" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-logs:/isaac-sim/kit/logs" \
  --volume "$PWD/.cache/isaaclab-runtime/kit-data:/isaac-sim/kit/data" \
  --entrypoint /isaac-sim/python.sh \
  fasim-isaac:5.1.0-rm75-lab232 \
  /opt/rm75/scripts/test_rm75_curling_manager_env.py \
  --scene /workspace/FaSim-Isaac/outputs/gui_assembly/RM75_scout_curling_scene_v003.usd \
  --resets 100 --steps 2
```

2026-08-26 本机验收镜像为
`sha256:f5de919c6ef72776c22559bf5efbaa18ebc15d959e5dc5d973e3e7494df383b6`
（17,944,411,365 bytes）。镜像内安装版本已在 RTX 4060 Ti 上通过 v003 Gym/manager、
100 reset 和 2 step；采样显存峰值约 4,617 MiB、剩余约 3,178 MiB。4090 按当前交付
决定暂停派生镜像部署，服务器默认标签仍是 `fasim-isaac:5.1.0`。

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
overlay、Mink、Isaac Lab/Robomimic 与镜像内安装版 v003 manager 门禁。该显存结论只覆盖
单环境 state-only headless，不代表 GUI、WebRTC 或双相机同步渲染也一定满足 8 GB。
4090 未部署派生镜像，Quest live、禁止碰撞和 RecorderManager 尚未验收。第一阶段 launch 仍
使用已验证的 compatibility trajectory backend，不冒充正式 Controller Manager。

依赖版本依据 Mink 官方 `pyproject.toml`：
[Mink 1.1.0 metadata](https://raw.githubusercontent.com/kevinzakka/mink/v1.1.0/pyproject.toml)。
Mink 的 API/任务用法见 [quickstart](https://kevinzakka.github.io/mink/tutorial/quickstart.html)
和 [inverse kinematics API](https://kevinzakka.github.io/mink/api/inverse_kinematics.html)。
