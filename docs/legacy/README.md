# 历史实现隔离说明

旧水果抓放代码已从当前工作树移除，历史实现仍可从 Git 历史追溯。共享资产子模块
保持固定提交，不为项目清理而改写其上游内容。

2026-08-24 从当前工作树移除的项目级入口包括：

- `scripts/run_original_pick_place.py`、`scripts/run_original_pick_place.sh`；
- `scripts/export_original_episode_hdf5.py`；
- `scripts/fasim_mimicgen_pose_adapter.py`；
- `scripts/validate_scene.py`、`scripts/capture_cameras.py`；
- `scenes/rm75_omnipicker_fruit.usda`；
- `outputs/` 中的旧实验产物（不进 Git）。

`assets/rm75_omnipicker.usda` 是不含水果任务的机器人装配参考，暂时保留。新功能只面向
当前冰壶场景，并遵循 `docs/architecture/ros2_mimicgen.md`。
