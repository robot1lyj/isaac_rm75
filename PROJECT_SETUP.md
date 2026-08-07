# RM75 + OmniPicker 水果抓取项目

当前项目复用本机的 `fasim-isaac:5.1.0` 镜像，不重新构建 Isaac Sim。

## 已选资产

- RM75：`robots/manipulators/Realman_RM75/arm_with_ee/RM75_aidal.usd`
- OmniPicker：`robots/grippers/OmniPicker/OmniPicker.usd`
- 水果场景：`environment/fiveages_env/tasks/table_optical/grasp fruits.usd`
- 组合机器人：`assets/rm75_omnipicker.usda`
- 项目入口场景：`scenes/rm75_omnipicker_fruit.usda`

项目入口以仓库自带的 RM75 水果抓取场景为底层，停用其中原有的 Inspire 夹爪机器人实例，再加载 RM75 + OmniPicker 组合。OmniPicker 的独立 `root_joint` 被停用，并通过 `AssemblerFixedJoint` 固定到 RM75 的 `link7`。

## 启动

先阅读并接受 NVIDIA Isaac Sim EULA，然后启动：

```bash
export ACCEPT_EULA=Y
./scripts/run_fruit_scene.sh
```

要对照仓库原始场景，可传入相对路径：

```bash
./scripts/run_fruit_scene.sh robots/manipulators/Realman_RM75/env/grasp_fruits.usd
```

当前项目使用两个相机：

- 场景相机：`/World/project_scene_camera`
- 腕部相机：`/World/RM75_OmniPicker/OmniPicker/gripper_base/wrist_camera`

腕部相机是 `gripper_base` 的子节点，使用固定外参，会随 OmniPicker 一起平移和旋转。截图脚本为 `scripts/capture_cameras.py`，默认将两张 1280×720 PNG 保存到被 Git 忽略的 `outputs/screenshots/`。

启动脚本使用镜像内与宿主机同为 UID 1000 的 `ubuntu` 用户读取项目，同时将 Kit 的 cache、data 和 logs 映射到项目内被 Git 忽略的 `.cache/isaac-sim/`。这样既能读取当前严格权限下的 USD 资产，又不会因 `/isaac-sim/kit/cache` 不可写而导致渲染初始化失败。

可在容器内执行无界面加载与短步进验证：

```bash
mkdir -p .cache/isaac-sim/{kit-cache,kit-data,kit-logs}
docker run --rm --gpus all --user ubuntu \
  -e HOME=/home/ubuntu \
  -v "$PWD:/workspace/FaSim-Isaac:ro" \
  -v "$PWD/.cache/isaac-sim/kit-cache:/isaac-sim/kit/cache" \
  -v "$PWD/.cache/isaac-sim/kit-data:/isaac-sim/kit/data" \
  -v "$PWD/.cache/isaac-sim/kit-logs:/isaac-sim/kit/logs" \
  --entrypoint /isaac-sim/python.sh \
  fasim-isaac:5.1.0 \
  /workspace/FaSim-Isaac/scripts/validate_scene.py
```

## Git

主仓库使用本地身份：

- `user.name=linyongjia`
- `user.email=991348580@qq.com`

`robots/` 与 `environment/fiveages_env/` 都由主仓库以固定提交的 Git 子模块管理。私有的 `environment/fa-project-usd/` 尚未初始化，因为当前环境没有该私有仓库的 GitHub 凭据，且本次公开水果场景不依赖它。
