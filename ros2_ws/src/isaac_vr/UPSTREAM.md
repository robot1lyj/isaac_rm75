# OpenArm VR 上游复用清单

来源仓库：`/home/lyj/openarm_ros2_docker`，提交
`4aca8756fc7258b85449bbb1fbb6a8f81c8b9211`。

以下目录/文件按字节原样迁入，不在 `isaac_vr` 中做 RM75 修改：

- `include/openarm_vr/`：VRP1、最新帧处理、增量位姿映射、WebSocket 接口；
- `src/binary_protocol.cpp`、`controller_frame_processor.cpp`、
  `incremental_pose_mapper.cpp`、`websocket_server.cpp`；
- `test/test_openarm_vr_*.cpp`；
- `web/`，包括 A-Frame 1.7.1 vendor 文件。

RM75 差异只放在 `src/isaac_vr_control_node.cpp`、`config/` 和 `launch/`。页面保持上游
HTTP/直接 WebSocket 用法，地址由使用者在页面中填写，不加入证书、HTTPS 或 WSS 分支。
