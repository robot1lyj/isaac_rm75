# 问题与防复发记录

本文件是问题、根因、最终修复和防复发检查项的唯一归属。按问题追加，避免记录长终端输出。

## CAM-20260807-01 腕部相机视角不符合真实 eye-in-hand 安装

- 状态：已修复。
- 影响：早期截图虽然能看到水果，但相机被脚本单独瞄准目标；随后机械臂回弹到竖直姿态、夹爪不在有效画面内，不能用于 VLA 数据。
- 直接根因：
  - 相机最初挂在夹爪子树但使用动态 look-at，不能代表固定外参。
  - USD 只写关节初始 state，没有同步 drive target，物理启动后姿态回弹。
  - 原 RM75 D405 支架与当前 OmniPicker 的横向偏置、高度不适配，镜头容易看不到或被夹爪遮挡。
- 流程根因：只验证了层级和位姿，没有把腕部像素与全局画面交叉核对；曾把货架边缘误认为夹爪。调整父级 Xform 时一度覆盖原 `xformOpOrder`，遗漏 `rotateX:unitsResolve`，导致光轴错误。
- 最终修复：
  - 相机位于 RM75 原 `ee_fb_405/camera_stand_d405/d405` 下，D405 外壳与镜头一起移动。
  - D405 父级平移为 `(0.04322, 0.0005, -0.14465)`，并完整保留 translate/orient/scale/rotateX 操作顺序。
  - 相机局部朝向为 `(0, 0.70710677, 0, -0.70710677)`，沿夹爪工作方向，滚转使夹爪位于画面下方。
  - 任务姿态同时写入关节 state 和 drive target；截图脚本再次设置并保持相同目标。
- 防复发检查：
  1. 腕部相机不得按水果坐标动态 look-at。
  2. 同时打印 camera、link7、gripper_base 位姿，并用全局图确认实际姿态。
  3. 腕部图下方必须能辨认 OmniPicker，中央必须保留操作区；不能以轮廓猜测物体身份。
  4. 检查大面积黑屏、近裁剪、外壳遮挡和滚转方向。
  5. 覆盖 USD Xform 前读取并保留完整 `xformOpOrder`。
  6. 仿真关节姿态必须同时验证 state、drive target 和实际步进后的结果。
- 验证：当时的 1280×720 图中香蕉居中、苹果可见，headless 加载和物理短步进通过；但画面下方的大块黑白部件后来确认包含未停用的 AIDAL 末端，不能作为“只看到 OmniPicker”的最终验收，见 `CAM-20260807-02`。
- 功能提交：`508ddba`（修复：校准腕部相机安装与任务姿态）。

## CAM-20260807-02 腕部出现两套相机外观

- 状态：已修复。
- 影响：全局画面里腕部同时出现 D405 和另一套相机形状组件，容易误认为 OmniPicker 自带第二个相机。
- 根因：组合机器人引用的 `RM75_aidal.usd` 在 `link7/ee_aidal` 直接加载了可见 AIDAL 末端组件，其中含名为 `camera` 的 Xform/网格；它不受基础资产 `link7/ee` 下的 `EE=None` 变体隐藏控制。启用 `ee_fb_405` 后，两套 RM75 末端外观同时可见。
- 来源结论：额外组件来自 RM75，不来自 OmniPicker；最终场景中 OmniPicker 子树没有 `Camera` Prim，也没有名称含 camera/sensor/d405 的组件。
- 最终修复：在组合层停用 `/World/RM75_OmniPicker/Realman_RM75/link7/ee_aidal`，只保留 `link7/ee/ee_fb_405` 的 D405、唯一腕部 `Camera` Prim和 OmniPicker。
- 防复发检查：
  1. 组合 RM75 末端时同时检查 `link7/ee/*` 变体组件和 `link7/*` 直挂组件。
  2. 验证脚本必须断言直挂 `link7/ee_aidal` 非激活，并列出 OmniPicker 子树中的 `Camera` Prim。
  3. 用全局渲染确认腕部只有一套相机外观，不能仅统计 `UsdGeom.Camera` 数量。
- 验证：去重后的全局图只保留一套 D405 支架和 OmniPicker；腕部图下方可见圆柱形 OmniPicker。场景验证断言 `link7/ee_aidal` 非激活、OmniPicker 子树内 `Camera` Prim 列表为空。
