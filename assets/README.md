# 项目仿真资产

`rm75_curling/` 是当前唯一正式场景资产包，包含 RM75 + OmniPicker + D405、固定 Scout Mini、
冰壶、双相机和已冻结的生产 reset 配置。生产 reset 配置是记录冰壶初始位置及其可达范围的
JSON 文件。`D2A` 是本项目内部的历史阶段编号，含义是“reset 区域扫描与冻结”；当前文件名中的
`d2a` 为兼容既有脚本保留，不是使用者需要执行的独立阶段。正式入口为：

```text
assets/rm75_curling/RM75_scout_curling_scene_v003.usd
scenes/rm75_curling_runtime.usda
```

USD 只使用相对引用；`robots/` 仅保留该场景实际需要的 16 个 RM75、OmniPicker、D405/D415
依赖文件。不要恢复完整多机器人子模块，也不要把运行生成的 USD 放回本目录。

机器人依赖来自 `fiveages-sim/robot_usds` 固定提交
`2920f31ee87f6c3957f6815be973b16567e65e81`，按其 Apache-2.0 许可证再分发；许可证见
[`robots/LICENSE`](../robots/LICENSE)。本项目对组合层、相机、碰撞和任务配置作了修改。

资产结构遵循 Isaac Sim 5.1 的模块化目录与相对引用建议：
[Asset Structure](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/robot_setup/asset_structure.html)。
