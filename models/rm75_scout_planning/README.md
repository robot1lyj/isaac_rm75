# RM75 + Scout Mini planning model

这是第一阶段的轻量运动学/避障模型，不是 Isaac Sim 的完整 USD 替代品。

## 文件

- `rm75_scout_planning.urdf`：固定底盘、RM75 七轴、OmniPicker 工具帧、夹爪主关节和
  D405 支架的规划 URDF。只使用盒体碰撞，不引用渲染 mesh。
- `planning_scene.json`：底盘/支架碰撞盒、地面、冰壶手柄碰撞体、允许接触对、关节
  和安装高度标定记录。

## 坐标与来源

`base_footprint` 位于地面，第一阶段 Scout 不运动。Scout 的实际 USD 放置计算得到：

- `scout_chassis_link` 高度：`0.181030472 m`；
- RM75 base 底部/安装面高度：`0.250238710 m`；
- RM75 相对 Scout base frame 的安装偏移：`0.069208238 m`；
- RM75 安装基座沿世界 `+X` 前移：`0.05 m`；
- 当前 USD 的 `link7 → OmniPicker gripper_base` 固定偏移：`0.0735 m`。

RM75 关节轴、前六个关节原点和关节限制来自当前 `Realman_RM75.usd`。当前 USD 的
`joint7` 原点是 `0.115 m`；RealMan 官方公开 Xacro 的默认 Link7 变体是 `0.144 m`。
因此这份模型当前标记为 `usd_derived_pending_physical_calibration`，不能在校准前
宣称和当前仿真 USD 完全一致。

官方参考：

- [RealMan RM75 ROS 2 description](https://develop.realman-robotics.com/robot4th/ros2/description/)
- [RealMan rm_75.urdf.xacro](https://raw.githubusercontent.com/RealManRobot/ros2_rm_robot/humble/rm_description/urdf/rm_75.urdf.xacro)
- [Mink collision avoidance limits](https://kevinzakka.github.io/mink/api/limits.html)

## 当前边界

1. 该 URDF 用于 Mink/FK/局部碰撞规避，不承载 USD 的灯光、材质、PhysX Drive 或 ROS
   Action Graph。
2. Scout 车体用保守盒体表达；轮子、`cmd_vel` 和底盘 articulation 控制暂不加入。
3. 冰壶手柄仍是场景物体，不属于机器人 URDF。手柄与夹爪的预期接触在 JSON 中显式
   允许，不能用“全部碰撞禁用”代替接触规划。
4. 相机支架目前是保守碰撞盒；通过真实 USD 像素和测量外参验收后再更新尺寸。

验证：

```bash
python3 scripts/validate_rm75_scout_planning.py
```

后续 Mink 节点将读取该 URDF 和 JSON，再把 `/rm75/joint_target` 交给 ROS 2 control
控制器；Isaac USD 只通过仿真硬件适配器接收平滑关节目标。
