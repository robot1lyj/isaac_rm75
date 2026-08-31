# 模式：仿真与相机

用于 RM75、OmniPicker、冰壶场景、腕部相机、全局相机和数据集视觉视角。

## 先读

1. `PROJECT_SETUP.md`
2. `docs/problem_log.md`
3. `docs/reference/rm75_scout_curling_v003_cameras.md`
4. `scripts/validate_rm75_scout_curling_scene_v003.py`

## 当前边界

- 完整 `ee_fb_405` 替换普通 link7 外观，但不新增刚体；OmniPicker 是兄弟实例，通过固定关节直接连接 link7，禁止把相机/法兰/夹爪顺序串联。
- 镜头沿夹爪工作方向，保持固定外参，禁止运行时对冰壶单独 look-at。
- 截图时机械臂必须保持任务准备关节目标，不能只写初始 state 后任其回弹。
- 全局相机用于 VLA 数据时应覆盖机械臂全身、夹爪、主要工作台和目标物，并减少无关背景。
- 正式 USD 已固定在 `assets/rm75_curling/`；不恢复旧场景构建脚本，修改前先保留原层并做依赖检查。

## 视觉验收

- 用全局相机确认机械臂实际姿态和腕部相机实体位置。
- 腕部图像下方能辨认 OmniPicker，中央/前方能看到操作区和目标物。
- 不把货架边缘、机械臂外壳或阴影误认为夹爪。
- 检查无大面积黑色遮挡、穿模、近裁剪或异常滚转。
- 输出姿态日志，确认 camera、link7、gripper_base 的关系符合预期。
- 检查完整末端外观连续性；锚点重合不能替代近距离像素验收。

## 写回

- 稳定路径、安装与运行方式：`PROJECT_SETUP.md`。
- 失败现象、根因和防复发：`docs/problem_log.md`。
- 完成渲染与验证：`docs/run_log.md`。
