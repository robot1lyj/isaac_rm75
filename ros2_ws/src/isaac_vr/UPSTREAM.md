# OpenArm VR 上游复用与本项目派生边界

来源仓库：`/home/lyj/openarm_ros2_docker`，提交
`4aca8756fc7258b85449bbb1fbb6a8f81c8b9211`。Quest A/B 序号设计参考
`/home/lyj/orin_VR`的 latest-only 按下沿实现，但本项目不复用其姿态切换或底盘语义。

仍保持原样的范围：

- 直接 HTTP/WebSocket 拓扑，不加 HTTPS/WSS/证书；
- 84-byte VRP1 总长、pose/grip/trigger 偏移；
- latest-only frame processor、增量 mapper 和 WebSocket server；
- A-Frame vendor 资源。

已显式派生、不再字节等于 OpenArm 源提交的文件：

- `web/controller_stream.js`：Quest Touch `xr-standard` 右 A/B 按下沿；进入 XR 时用头部水平
  朝向消除 WebXR `local` reference space 的会话 yaw，再交给原增量 mapper；
- `web/interface.js`：默认 WebSocket 主机跟随当前 HTTP 页面主机，避免复制旧机器 IP；
- `web/index.html`：显示进入 VR 时朝向机器人 `+X` 的标定说明；
- `web/binary_protocol.js`：右手块 `+33/+34` 携带 A/B `uint8` 序号；
- `include/openarm_vr/binary_protocol.hpp`、`src/binary_protocol.cpp`：解码序号；
- `button_sequence_observer.hpp`：去重、wrap 和浏览器重载基线；
- `src/isaac_vr_control_node.cpp`：发布中性成功/放弃事件。

RM75/Mimic 语义仅存在节点话题名和采集 runtime；二进制协议不 reset USD、
不写 HDF5，也不将任务质量指标当作自动成功。
