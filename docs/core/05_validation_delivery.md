# 05 验收与交付

验收只接受落盘后的 HDF5、manifest、replay、视频和真实像素证据。内存 buffer、Prim 层级或
synthetic 结果不能替代正式 source。

## 验收等级

| 等级 | 内容 | 当前状态 |
| --- | --- | --- |
| L0 | 场景/版本/控制边界、Recorder、provenance、静态和主机测试 | 已完成 |
| L1 | scripted source 多位置、官方 Mimic、物理回放、样本和两段视频 | D2C 已完成 |
| L2 | 真人 Quest `vr_teleop` source、至少 10 条/5 reset，再完成 VR→Mimic 100 条 | 等待真人 |

D2C 最终 scripted batch 已通过 `verify-batch`：100 条、抽样 `9/10`，两个不同 target 的
global scene 视频和真实像素证据均已落盘。失败历史和诊断证据只在运行日志/问题记录及本机
outputs 中维护；不要修改 success 或既有 100 条数据。

## 最小验证

```bash
cd /storage1t/isaac_sim
python3 -m unittest discover -s tests -p 'test_*.py'
ACCEPT_EULA=Y ./scripts/validate_rm75_assets.sh
bash -n scripts/run_rm75_vr_collection.sh scripts/run_rm75_vr_to_mimic.sh \
  scripts/run_rm75_scripted_to_mimic.sh scripts/run_rm75_mimicgen_pipeline.sh
git diff --check
```

三个一键入口必须支持 `--help`、拒绝未知/非法参数；S2 必须拒绝
`source_kind=runtime_reset_gate`。已有批量产物只做：

```bash
ACCEPT_EULA=Y RM75_MIMIC_OUTPUT_TAG=d2c \
  ./scripts/run_rm75_mimicgen_pipeline.sh verify-batch --resume
```

实际新批次由对应一键入口执行并由其最终 `verify-batch` 放行。不要为文档更新重跑 100 条。

## 交付清单

- manifest 的 `source_kind` 与 source 实际来源一致；VR 还必须有 demo/reset/seed/HDF5 一一映射；
- 每个 demo 的 `success=true`、样本维度和 finite 数值通过验证；
- source replay 使用严格 state/velocity gate；generated replay 使用显式 physical-success gate；
- 抽样达到至少 `8/10`，100 条批次覆盖至少 20 个不同 target XY；
- 两个视频来自不同 target，camera 为 `scene_camera_global_view`，报告和 MP4 同时存在；
- 真实渲染像素已查看，不能只看文件大小；
- 运行日志、问题记录、命令和 Git 提交可追溯；
- `git status` 和最新提交不包含 `outputs/`、`.cache/`、HDF5、MP4、权重。

## 尚未完成的硬边界

D3B 需要真人完成 Quest A live、至少 10 条成功 source、至少 5 个 reset 和 3 条 source replay；
D4 再用该 `vr_teleop` source 完成 Mimic 1→10→100。完成前只能说“代码、scripted fallback
和自动门禁通过”，不能说“VR→Mimic 全流程完成”。

详细运行结果见 [`run_log.md`](../run_log.md)，问题和根因见 [`problem_log.md`](../problem_log.md)。

## 官方依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Lab 2.3.2 Mimic datagen API](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/api/lab_mimic/isaaclab_mimic.datagen.html)
- [Isaac Sim 5.1 Simulation Fundamentals](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/physics/simulation_fundamentals.html)
