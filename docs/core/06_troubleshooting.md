# 06 故障排查与恢复

发生故障时先保留日志和产物，再执行与故障直接相关的检查。不得删除有效证据、修改成功条件
或通过第二条控制链规避失败。

## 1. 常见故障

| 现象 | 处理方法 |
| --- | --- |
| EULA、镜像或 GPU 检查失败 | 检查 `ACCEPT_EULA`、`docker image inspect` 和 `nvidia-smi`；不重建基础镜像 |
| 场景或 reset 配置缺失 | 核对 `assets/rm75_curling/` 中的正式 USD 与生产 reset 配置 `d2a_reset_scan.json`（`D2A` 表示“reset 区域扫描与冻结”，文件名为兼容编号） |
| 容器名或 8080/8443 端口占用 | 识别占用进程后由用户处理；入口不会终止非本项目进程 |
| Quest 页面可访问但机械臂无响应 | 检查 mapper 日志、WebSocket 会话、右手输入和 Grip 松开后再按下流程 |
| Grip 松开或断流后末端漂移 | 停止采集，检查单写入者约束、watchdog 和末端目标锁存日志 |
| B 键后仍可操作 | 确认 reset 完成事件，并重新执行 Grip 松开后再按下 |
| A 键未导出数据 | 保留 Recorder 缓冲区，检查写盘、刷新、重开校验和 manifest 日志 |
| Quest 数据入口拒绝 source | 核对来源是否为 `vr_teleop_source/vr_teleop`；自动测试和 scripted 数据应被拒绝 |
| HDF5 与 JSON 不完整 | 不手工补文件；使用新 tag 重新运行，或只恢复已完整分片 |
| 物理回放失败 | 保存报告并停止扩大批次；不修改成功条件或控制参数 |
| 相机验证失败 | 同时查看全局、场景和腕部真实像素，不使用旧视频或 Prim 位姿代替 |

## 2. 日志与恢复

VR 日志位于 `outputs/logs/rm75_vr_<tag>.*.log`。Mimic 运行输出由调用终端保存，正式结论写入
[`run_log.md`](../run_log.md)，问题及防复发约束写入
[`problem_log.md`](../problem_log.md)。

Mimic 路径只允许对完整且校验通过的产物使用 `--resume`。VR 采集不覆盖既有文件，失败后应
保留现场并使用新 tag 重新启动。

## 3. 必须停止后续处理的情况

- 相机持续输出全黑帧、无有效图像或存在严重遮挡；
- GPU 显存不足，或控制频率持续低于配置要求；
- 末端坐标系、安装偏移或 reset 位姿不一致；
- 存在第二个 articulation writer；
- Recorder 写盘或重开校验失败；
- 任一正式 source 无法完成规定回放。

现场 Quest 数据尚未取得时，不得将自动轨迹结果标记为 `vr_teleop`。
