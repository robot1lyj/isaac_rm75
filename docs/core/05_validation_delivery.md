# 05 验证与交付标准

验证依据为落盘后的 HDF5、manifest、回放报告、视频和真实渲染像素。内存状态、USD Prim
层级或自动接口测试不能替代 Quest 遥操作数据。

## 1. 工程验证

| 项目 | 完成标准 |
| --- | --- |
| 场景与资产 | USD 依赖可解析，reset 和双相机契约通过 |
| 自动轨迹数据 | 100 条数据，至少 20 个不同目标位置 |
| 物理回放 | 固定样本至少 `8/10` |
| 视频 | 两个不同目标位置的全局视角视频和报告 |
| VR 软件接口 | 60 Hz 采集、A/B、reset、来源校验 |

最小代码和资产验证：

```bash
cd /storage1t/isaac_sim
python3 -m unittest discover -s tests -p 'test_*.py'
python3 scripts/validate_isaac_vr.py
python3 scripts/validate_rm75_image.py
ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh
bash -n scripts/run_rm75_vr_collection.sh \
  scripts/run_rm75_vr_to_mimic.sh \
  scripts/run_rm75_scripted_to_mimic.sh \
  scripts/run_rm75_mimicgen_pipeline.sh
git diff --check
```

已有批量数据只进行只读校验，不因文档或注释修改重新生成 100 条数据。

## 2. Quest 数据验证

- 至少 10 条成功 `source_kind=vr_teleop` source，覆盖至少 5 个 reset 位置；
- manifest 与 HDF5 demo、reset 样本、偏移和随机种子一一对应；
- 随机抽取至少 3 条 source 通过严格状态和速度回放；
- 使用该 source 完成 Mimic 1 条、10 条和 100 条扩增；
- 100 条数据覆盖至少 20 个不同目标位置，固定抽样物理回放至少 `8/10`；
- 两段不同目标位置的全局视角视频通过真实像素检查；
- 全局视角同时显示 Scout、RM75、OmniPicker、黄色手柄和任务区域，腕部视角无无效帧、
  遮挡、近裁剪或异常滚转。

完成以上项目后，方可声明 Quest 遥操作到 Mimic 数据生成全流程通过。

## 3. 仓库交付检查

- Git 提交中不包含 `outputs/`、`.cache/`、HDF5、MP4、权重和镜像归档；
- 数据来源字段与实际采集方式一致，不修改成功标记或回放报告；
- 运行命令、验证结果、问题和提交均可追溯；
- 镜像归档通过 SHA-256 和 zstd 完整性校验；
- 新机器可加载镜像、克隆固定提交并完成最小验证。

实际运行结果见 [`run_log.md`](../run_log.md)，风险和防复发约束见
[`problem_log.md`](../problem_log.md)，镜像交接见
[`07_image_delivery.md`](07_image_delivery.md)。

## 官方依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Sim 5.1 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
