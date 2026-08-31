# 决策 001：RM75 + D405 + OmniPicker 末端拓扑

- 状态：采用。
- 日期：2026-08-07。

## 背景

官方 `robot_usds` 提供 RM75 基础资产、完整 `ee_fb_405` 外观组件、AIDAL + Inspire 配置和独立 OmniPicker，但没有 RM75 + D405 + OmniPicker 成品配置。本地固定提交与官方 main 在这些文件上没有差异。

官方 Inspire 范例把夹爪作为机器人根下的兄弟实例，通过固定关节直接连接 `link7 -> gripper_base`，并不把相机或法兰建成新的运动链节。`ee_fb_405` 同时含 `R_Link_7_001`、法兰、相机支架和 D405，属于完整 link7 末端外观替换件。

## 决定

- 使用 `Realman_RM75.usd`，不加载直挂 AIDAL 附件。
- 保留 link7 刚体、关节和碰撞，隐藏普通 `link7/visuals`，完整显示零平移 `ee_fb_405`。
- OmniPicker 保持兄弟实例，停用其世界 `root_joint`，用固定关节直接连接 link7。
- D405 法兰几何范围是 `69.61–74.61 mm`；按官方 AIDAL 法兰内偏置换算，夹爪锚点为 `73.5 mm`。
- 不通过平移整套 D405、拆分法兰或顺序嵌套夹爪来改善相机画面。

## 验证条件

- 结构断言：完整 D405 外观可见、普通 link7 外观隐藏、固定关节 body0/body1 分别为 link7/gripper_base。
- 数值断言：启动前和物理步进后的固定锚点间距小于 `1 mm`。
- 视觉断言：近距离全局图中 link7 替换外壳、法兰和 OmniPicker 连续，无悬空或重复相机外观。
