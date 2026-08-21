(() => {
  const MAGIC = 0x31505256;
  const PACKET_SIZE = 84;
  const status = document.getElementById('status');
  const wsUrl = document.getElementById('wsUrl');
  const defaultHost = window.location.hostname || '127.0.0.1';
  wsUrl.value = `ws://${defaultHost}:8443`;
  let socket = null;
  let xrSession = null;
  let referenceSpace = null;

  function log(message) {
    status.textContent = `${new Date().toLocaleTimeString()} ${message}`;
  }

  function writeController(view, offset, source, frame) {
    if (!source || !source.gripSpace || !referenceSpace) return false;
    const pose = frame.getPose(source.gripSpace, referenceSpace);
    if (!pose) return false;
    const p = pose.transform.position;
    const q = pose.transform.orientation;
    view.setFloat32(offset + 0, p.x, true);
    view.setFloat32(offset + 4, p.y, true);
    view.setFloat32(offset + 8, p.z, true);
    view.setFloat32(offset + 12, q.x, true);
    view.setFloat32(offset + 16, q.y, true);
    view.setFloat32(offset + 20, q.z, true);
    view.setFloat32(offset + 24, q.w, true);
    const trigger = source.gamepad && source.gamepad.buttons[0] ? source.gamepad.buttons[0].value : 0;
    const grip = source.gamepad && source.gamepad.buttons[1] ? source.gamepad.buttons[1].pressed : false;
    view.setFloat32(offset + 28, trigger || 0, true);
    view.setUint8(offset + 32, grip ? 1 : 0);
    return true;
  }

  function sendFrame(time, frame) {
    if (!socket || socket.readyState !== WebSocket.OPEN || !xrSession) return;
    const view = new DataView(new ArrayBuffer(PACKET_SIZE));
    view.setUint32(0, MAGIC, true);
    view.setUint32(4, (Math.floor(time) >>> 0), true);
    let flags = 0;
    let left = null;
    let right = null;
    for (const source of xrSession.inputSources) {
      if (source.handedness === 'left') left = source;
      if (source.handedness === 'right') right = source;
    }
    if (writeController(view, 12, left, frame)) flags |= 0x01;
    if (writeController(view, 48, right, frame)) flags |= 0x02;
    if (flags) {
      view.setUint8(10, flags);
      socket.send(view.buffer);
    }
    xrSession.requestAnimationFrame(sendFrame);
  }

  document.getElementById('connect').addEventListener('click', () => {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.close();
      return;
    }
    socket = new WebSocket(wsUrl.value.trim());
    socket.binaryType = 'arraybuffer';
    socket.onopen = () => log(`WebSocket 已连接：${wsUrl.value}`);
    socket.onclose = () => log('WebSocket 已断开');
    socket.onerror = () => log('WebSocket 连接失败，请检查 4090 的 8443 端口');
  });

  document.getElementById('enterVr').addEventListener('click', async () => {
    if (!navigator.xr) {
      log('当前浏览器没有 WebXR；请使用 Quest Browser');
      return;
    }
    try {
      xrSession = await navigator.xr.requestSession('immersive-vr', { optionalFeatures: ['local-floor'] });
      referenceSpace = await xrSession.requestReferenceSpace('local-floor');
      xrSession.addEventListener('end', () => { xrSession = null; referenceSpace = null; log('VR 会话结束'); });
      xrSession.requestAnimationFrame(sendFrame);
      log('VR 会话已建立；按住右手 grip 开始遥操作');
    } catch (error) {
      log(`无法进入 VR：${error.message}`);
    }
  });
})();
