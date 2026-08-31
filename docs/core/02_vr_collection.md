# 02 Quest 遥操作采集

Quest 遥操作是本项目的主要示教数据来源。Quest Browser 通过 WebXR（浏览器访问头显和手柄
追踪的标准接口）读取右手柄，再经 WebSocket（浏览器与主机之间的持续双向连接）把输入发送
给 Isaac Lab。采集运行时使用 Recorder 同步记录每个控制步，并输出 HDF5 数据文件及配套的
JSON manifest（记录来源、reset 位置、随机种子和文件映射的清单）。

只有 Quest 会话经 Recorder 成功导出的数据可标记为 `source_kind=vr_teleop`。自动接口测试
产生的数据标记为 `runtime_reset_gate`，自动轨迹数据标记为 `scripted`，不得修改为 Quest
来源。

## 1. 准备网络和主机 IP

Quest 与运行 Isaac Sim 的计算机必须接入同一局域网。主机执行：

```bash
ip -4 route get 1.1.1.1
```

使用输出中 `src` 后的地址，例如 `192.168.1.23`。不要使用 `127.0.0.1`、Docker 网桥地址、
VPN 地址或不属于 Quest 当前网络的地址。下文用 `192.168.1.23` 表示主机局域网 IP。

若主机启用了防火墙，应允许 Quest 访问 TCP `8080` 和 `8443`。其中 `8080` 提供控制网页，
`8443` 接收手柄 WebSocket 数据。可先检查：

```bash
sudo ufw status
ss -ltn | grep -E ':(8080|8443)\b'
```

## 2. 启动采集运行时

在主机图形桌面的终端执行：

```bash
cd /storage1t/isaac_sim
export ACCEPT_EULA=Y
export RM75_QUEST_HOST=192.168.1.23
./scripts/run_rm75_vr_collection.sh --tag quest_001
```

`RM75_QUEST_HOST` 必须填写上一步取得的主机局域网 IP。`--tag` 是本次产物名称的一部分，
只允许字母、数字、下划线和连字符；每次采集使用新 tag，入口不会覆盖既有文件。

等待终端出现：

```text
RM75_VR_COLLECTION_READY
Quest Browser: http://192.168.1.23:8080
Quest WebSocket: ws-direct://192.168.1.23:8443
```

入口会加载 `scenes/rm75_curling_runtime.usda`，并读取生产 reset 配置
`assets/rm75_curling/d2a_reset_scan.json`。其中 `D2A` 是本项目内部的历史阶段编号，含义是
“reset 区域扫描与冻结”：扫描可达位置并固定为后续 reset 使用的配置。它不是 Isaac Sim 或
Mimic 的标准术语，也不是使用者需要执行的阶段。该文件提供 9 个已确认可达的冰壶位置。

采集期间保持此终端运行，不要并行启动 Mink、目标合并器、轨迹适配器或其他关节写入程序。
完整启动参数见：

```bash
./scripts/run_rm75_vr_collection.sh --help
```

## 3. 在 Quest Browser 中授权 HTTP 开发地址

本项目当前在受控局域网内使用 HTTP 提供控制页。WebXR 要求页面属于安全来源；仅能打开
`http://192.168.1.23:8080` 并不代表 WebXR 已获授权。直接通过局域网 IP 使用时，在 Quest
Browser 中执行以下一次性设置：

1. 在地址栏打开 `chrome://flags/#unsafely-treat-insecure-origin-as-secure`。
2. 在 **Insecure origins treated as secure** 中填写精确来源
   `http://192.168.1.23:8080`，设为 **Enabled**。
3. 按页面提示重新启动 Quest Browser。
4. 打开 `http://192.168.1.23:8080`。如浏览器显示 HTTP 风险提示，仅在确认这是本机地址后
   继续访问。
5. 点击页面的“开启手柄追踪”后，浏览器会请求进入沉浸式 VR 并访问空间追踪数据，选择
   “允许”。如果以前选择过“阻止”，在地址栏的网站信息或权限设置中清除该站点权限，再
   重新打开页面。

该 Chromium 开发选项只应用于可信的隔离局域网和精确地址。采集结束后应恢复为 Disabled；
若主机 IP 改变，必须同步更新该地址。Meta 的常规 WebXR 部署建议使用 HTTPS，本项目的 HTTP
信任仅用于本地仿真采集。

页面“实时日志”必须同时出现以下两项，才能继续：

```text
安全上下文=是 navigator.xr=是
WebXR immersive-vr 支持：是
```

如果 Quest Browser 当前版本不提供上述开发选项，可启用 Quest 开发者模式、用 USB 连接
主机，并把主机端口反向映射为 Quest 本机端口：

```bash
adb devices
adb reverse tcp:8080 tcp:8080
adb reverse tcp:8443 tcp:8443
```

随后在 Quest Browser 打开 `http://localhost:8080`。`http://localhost` 属于浏览器认可的本机
开发来源，页面会自动使用 `ws-direct://localhost:8443`。断开 USB 前不要使用此方式。

## 4. 填写 WebSocket 并进入 VR

从正确的主机地址打开网页后，**WebSocket 地址**通常会自动填写为：

```text
ws-direct://192.168.1.23:8443
```

若自动值不是当前主机 IP，手动改为上面的格式。`ws-direct://` 是本项目用于选择直接
WebSocket 模式的页面前缀，不能填写 `http://`、`ws://` 或容器 IP。

按以下顺序操作：

1. 点击“连接”，等待状态变为“已连接”，实时日志显示“Direct WebSocket 已打开”。
2. 选择“单臂（右）”。当前 RM75 采集只使用 Quest 右手柄。
3. 面向希望的机器人 `+X` 方向，点击“开启手柄追踪”。
4. 在浏览器权限提示中选择“允许”，等待日志显示“VR 会话已建立”和
   “已标定朝向：进入 VR 时的头部前方 = 机器人 +X”。
5. 等待主机日志显示当前 reset 已完成，先松开右 Grip，再按住 Grip 建立末端锚点并开始
   当前 episode。

页面能打开只说明 HTTP 正常；“已连接”只说明 WebSocket 正常；必须再看到 WebXR 支持、
VR 会话建立和朝向标定，手柄位姿才会进入采集运行时。

## 5. 右手柄操作

| Quest 操作 | 系统行为 |
| --- | --- |
| 进入 XR | 以头部水平方向标定机器人 `+X` |
| 首次按下右 Grip | 建立末端锚点并开始当前 episode |
| 松开右 Grip | 暂停增量运动，继续记录同步保持步，不执行 reset |
| 右 Trigger | 控制 OmniPicker 闭合量 |
| 右 A | 保存当前 episode；写盘并重新打开文件确认成功后执行 reset |
| 右 B | 放弃当前 episode 并执行 reset，不增加 HDF5 中的 demo 数量 |

每次 reset 后都必须先松开、再按下 Grip。输入中断超过 `0.25 s` 时，运行时暂停控制并锁存
最后一个末端目标，不自动 reset。任务成功信号只用于数据质量记录，不自动保存 episode。

按 A 后，等待主机运行日志出现 `RM75_COLLECTION_EXPORT_OK` 和新的
`RM75_VR_RESET_COMPLETE`，再开始下一条。按 B 后同样等待新的 reset 完成。可在另一个终端
查看：

```bash
tail -f outputs/logs/rm75_vr_quest_001.runtime.log
```

## 6. 结束采集与输出

最后一条数据按 A 保存并出现 `RM75_COLLECTION_EXPORT_OK` 后，在启动终端按 `Ctrl+C`。入口
会停止本次创建的运行时和 mapper，不终止其他容器。输出为：

```text
outputs/datasets/rm75_vr_<tag>.hdf5
outputs/datasets/rm75_vr_<tag>.json
outputs/logs/rm75_vr_<tag>.runtime.log
outputs/logs/rm75_vr_<tag>.mapper.log
```

manifest 中的 `stage` 表示数据处理类型，Quest 数据应为 `vr_teleop_source`；`source_kind`
表示实际采集方法，应为 `vr_teleop`。每个 demo 还应对应一个 reset 样本、索引、位置偏移、
随机种子、HDF5 名称和控制器初始状态。

建议先采集至少 10 条成功 episode，并覆盖至少 5 个 reset 位置。确认 HDF5 可重新打开、
manifest 与 demo 一一对应后，把同一组 HDF5 和 manifest 交给
[`04 Mimic 数据处理`](04_mimic_pipeline.md)。

## 7. 常见连接问题

| 现象 | 检查方法 |
| --- | --- |
| Quest 无法打开网页 | 核对主机 IP、同一局域网、TCP 8080、防火墙和主机终端是否仍在运行 |
| 页面日志显示“安全上下文=否” | HTTP 开发信任未生效；核对完整来源、重启浏览器，或改用 ADB localhost |
| `immersive-vr 支持：否` | 使用 Quest Browser，恢复该站点 WebXR 权限，并确认页面处于前台 |
| 点击“连接”后仍为“未连接” | 核对 `ws-direct://主机IP:8443`、TCP 8443 和 mapper 日志 |
| 已进入 VR 但机械臂不动 | 先松开再按下右 Grip；检查右手模式、reset 完成和输入断流日志 |
| A/B 没有反应 | 确认使用 Quest Touch 右手柄，且页面已建立 WebXR 与 WebSocket 两条连接 |

进一步恢复方法见 [`06 故障排查`](06_troubleshooting.md)。

## 官方依据

- [Meta Quest Browser](https://developers.meta.com/horizon/documentation/web/)
- [Meta WebXR 本地测试与 HTTPS 要求](https://developers.meta.com/horizon/documentation/iwsdk/guides/02-testing-experience/)
- [Chromium 不安全来源开发选项](https://www.chromium.org/Home/chromium-security/deprecating-powerful-features-on-insecure-origins/)
- [WebXR Device API 安全说明](https://immersive-web.github.io/webxr/privacy-security-explainer.html)
- [Isaac Lab 2.3.2 Teleoperation and Imitation Learning with Mimic](https://isaac-sim.github.io/IsaacLab/v2.3.2/source/overview/imitation-learning/teleop_imitation.html)
- [Isaac Sim 5.1 ROS 2 Reference Architecture](https://docs.isaacsim.omniverse.nvidia.com/5.1.0/ros2_tutorials/ros2_reference_architecture.html)
