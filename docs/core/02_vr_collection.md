# 02 VR 采集

正式 source 必须来自真人 Quest。自动 Recorder 门禁可以验证接口和 HDF5 重开，但它的
manifest 是 `source_kind=runtime_reset_gate`，不能进入 VR→Mimic 主线。

## 一键启动

在本机图形桌面终端运行：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
./scripts/run_rm75_vr_collection.sh --tag quest_001
```

入口依次启动唯一 Isaac Lab collection runtime 和同容器 Quest HTTP/WebSocket mapper，
自动加载 `scenes/rm75_curling_runtime.usda`，使用 D2A manifest 的 9 个 production source
anchors，并把 HDF5、reset manifest 和两个启动日志写入 `outputs/`。它不会启动 Mink、mux、
target adapter 或 trajectory backend。完整选项见：

```bash
./scripts/run_rm75_vr_collection.sh --help
```

默认页面和 WebSocket 地址为：

```text
http://172.31.1.196:8080
ws-direct://172.31.1.196:8443
```

可用 `RM75_QUEST_HOST` 替换地址。入口打印当前 reset 编号、A/B 语义和最终文件路径；
运行日志位于 `outputs/logs/`。关闭运行时后只会回收该入口记录的 runtime/mapper 子进程，
不会杀掉未由它启动的 ROS 或 Docker 进程。

## Quest 操作语义

| 操作 | 结果 |
| --- | --- |
| 进入 XR | 以头部水平前方重新标定机器人 `+X` |
| 右 Grip 第一次按下 | 以当前 EEF 建锚并开始 episode |
| 松右 Grip | 清锚、停止增量运动，但继续写同步 hold step，不 reset |
| Trigger | 控制 OmniPicker 夹爪 |
| 右 A | 请求保存当前 episode；只有写盘、flush、重开校验成功才 reset |
| 右 B | 放弃当前 episode 并 reset；不会增加 HDF5 demo |

每次 reset 后必须先完整松开 Grip，再重新按下。断流超过 `0.25 s` 只进入 PAUSED 并锁存
最后 EEF 目标；等待不会自动 reset。任务成功的连续 10 步指标用于质量信号，不自动结束
episode。第一阶段不推动或抬起冰壶。

## 产物与 provenance

成功的真人 A export 会生成：

```text
outputs/datasets/rm75_vr_<tag>.hdf5
outputs/datasets/rm75_vr_<tag>.json
outputs/logs/rm75_vr_<tag>.runtime.log
outputs/logs/rm75_vr_<tag>.mapper.log
```

reset manifest 的正式 source 标记为 `stage=vr_teleop_source`、`source_kind=vr_teleop`，
逐条保存 `demo → reset_sample/index/offset/seed → HDF5` 映射和
`reset_controller_state`。不完整文件和失败日志必须保留；S1 不覆盖旧文件，重新采集请使用
新的 tag。`--auto-record-steps` 等 synthetic 门禁产生的 `runtime_reset_gate` 不可伪装成
上述结果。

## 采集后放行

先确认 HDF5 可重开、每个 demo 成功、至少 10 条成功 source 覆盖至少 5 个 reset，再把同一对
source 文件交给 [`04 Mimic pipeline`](04_mimic_pipeline.md)。真人 A live、真实 source 回放
和 D3B 是 P5 的停止边界；没有真人 Quest 时只报告代码/自动门禁通过。

相机、显存和 ROS 节点清单见 [`05 验收与交付`](05_validation_delivery.md)，稳定参数见
[`PROJECT_SETUP.md`](../../PROJECT_SETUP.md)。

## 官方依据

- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
