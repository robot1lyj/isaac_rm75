# 历史实现隔离说明

这里不复制旧代码；当前仓库中的旧脚本和 USD 仍保留原路径，便于追溯历史提交和
比较迁移结果，但它们不属于重启路线。

明确标记为 legacy 的内容包括：

- `scripts/run_original_pick_place.py`、`scripts/run_original_pick_place.sh`；
- `scripts/export_original_episode_hdf5.py`；
- `scripts/fasim_mimicgen_pose_adapter.py`；
- `scripts/run_fruit_scene.sh`、`scripts/validate_scene.py`、`scripts/capture_cameras.py`；
- `assets/rm75_omnipicker.usda` 和 `scenes/rm75_omnipicker_fruit.usda`；
- `outputs/` 中的旧实验产物（不进 Git）。

新功能必须遵循 `docs/architecture/ros2_mimicgen.md`。只有在新 ROS 2 环境通过
模型、控制、reset/step 和 MimicGen 回归后，才决定哪些 legacy 文件可以安全移除；
不要在迁移完成前直接删除它们。
