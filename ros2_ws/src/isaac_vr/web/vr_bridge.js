(function () {
  const EVENT_STATUS = 'vrbridge-status';
  const EVENT_LOG = 'vrbridge-log';

  function emitStatus(status, tone) {
    document.dispatchEvent(
      new CustomEvent(EVENT_STATUS, {
        detail: { status, tone },
      })
    );
  }

  function emitLog(message) {
    document.dispatchEvent(
      new CustomEvent(EVENT_LOG, {
        detail: { message },
      })
    );
  }

  function emitStopRequest(source) {
    document.dispatchEvent(
      new CustomEvent('vrbridge-stop-request', {
        detail: { source },
      })
    );
  }

  const bridge = {
    signaling: null,
    peer: null,
    channel: null,
    socket: null,
    url: '',
    ready: false,
    mode: 'webrtc',
    channelName: 'controller',
    reconnectDelayMs: 1500,
    reconnectTimer: null,
    pendingCandidates: [],
    shouldReconnect: false,
    suppressChannelClose: false,
    channelCloseHandler: null,

    connect(url) {
      this.disconnect();
      this.url = url;
      this.shouldReconnect = true;
      this.mode = url.startsWith('ws-direct://') ? 'direct' : 'webrtc';
      this.setStatus('连接中…', 'status--connecting');
      this.log(`🔌 尝试连接 ${url}`);

      if (this.mode === 'direct') {
        this._connectDirect(url.replace(/^ws-direct:\/\//, 'ws://'));
        return;
      }

      if (typeof window.RTCPeerConnection !== 'function') {
        this.log('❌ 当前浏览器不支持 WebRTC');
        this.setStatus('未连接');
        return;
      }

      try {
        const ws = new WebSocket(url);
        this.signaling = ws;

        ws.addEventListener('open', () => {
          this.log('✅ 信令通道已建立');
          this._createPeer();
        });

        ws.addEventListener('message', (event) => {
          this._handleSignal(event.data);
        });

        ws.addEventListener('close', (event) => {
          const reason = event.reason || '信令通道关闭';
          this.log(`⚠️ WebSocket 信令关闭：${reason}`);
          this.setStatus('未连接');
          this.ready = false;
          this._disposePeer();
          emitStopRequest('signaling-close');
        });

        ws.addEventListener('error', (error) => {
          this.log(`❌ WebSocket 信令错误：${error.message || error}`);
        });
      } catch (error) {
        this.log(`❌ 无法创建信令连接：${error.message}`);
        this.setStatus('未连接');
      }
    },

    disconnect() {
      this.shouldReconnect = false;
      this._clearReconnect();

      if (this.signaling && this.signaling.readyState === WebSocket.OPEN) {
        try {
          this.signaling.send(JSON.stringify({ type: 'bye' }));
        } catch (_) {
          /* noop */
        }
      }

      this._closeChannel();
      this._closePeer();
      this._closeDirectSocket();
      this._closeSignaling();

      this.ready = false;
      this.pendingCandidates = [];
      this.setStatus('未连接');
    },

    send(buffer) {
      if (this.mode === 'direct') {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
          this.socket.send(buffer);
        }
        return;
      }
      if (this.channel && this.channel.readyState === 'open') {
        this.channel.send(buffer);
      }
    },

    log(message) {
      emitLog(message);
    },

    setStatus(status, tone) {
      emitStatus(status, tone);
    },

    _createPeer() {
      if (!this.signaling || this.signaling.readyState !== WebSocket.OPEN) {
        this.log('⚠️ 信令通道未就绪，无法建立 PeerConnection');
        return;
      }

      this._disposePeer();
      this.peer = new RTCPeerConnection();
      this.pendingCandidates = [];

      this.peer.addEventListener('icecandidate', (event) => {
        if (!event.candidate) {
          return;
        }
        this._sendSignal({
          type: 'ice',
          candidate: {
            candidate: event.candidate.candidate,
            sdpMid: event.candidate.sdpMid,
            sdpMLineIndex: event.candidate.sdpMLineIndex,
          },
        });
      });

      this.peer.addEventListener('connectionstatechange', () => {
        const state = this.peer?.connectionState;
        if (state) {
          this.log(`ℹ️ 连接状态：${state}`);
        }
        if (state === 'failed' || state === 'disconnected') {
          this.ready = false;
          this.setStatus('连接中…', 'status--connecting');
          emitStopRequest('connection-state');
          this._restartPeer();
        }
      });

      const channel = this.peer.createDataChannel(this.channelName, {
        ordered: false,
        maxRetransmits: 0,
      });
      this._attachChannel(channel);
      this._negotiate();
    },

    _connectDirect(url) {
      try {
        const socket = new WebSocket(url);
        socket.binaryType = 'arraybuffer';
        this.socket = socket;

        socket.addEventListener('open', () => {
          this.ready = true;
          this.setStatus('已连接', 'status--connected');
          this.log('✅ Direct WebSocket 已打开');
        });

        socket.addEventListener('close', (event) => {
          const reason = event.reason || 'Direct WebSocket 关闭';
          this.log(`⚠️ ${reason}`);
          this.ready = false;
          this.setStatus('未连接');
          emitStopRequest('direct-websocket-close');
        });

        socket.addEventListener('error', (error) => {
          this.log(`❌ Direct WebSocket 错误：${error.message || error}`);
        });
      } catch (error) {
        this.log(`❌ 无法创建 Direct WebSocket：${error.message}`);
        this.ready = false;
        this.setStatus('未连接');
      }
    },

    async _negotiate() {
      if (!this.peer || !this.signaling || this.signaling.readyState !== WebSocket.OPEN) {
        return;
      }

      try {
        const offer = await this.peer.createOffer();
        await this.peer.setLocalDescription(offer);
        const local = this.peer.localDescription;
        if (local) {
          this._sendSignal({ type: local.type, sdp: local.sdp });
          this.log('📤 已发送 WebRTC offer');
        }
      } catch (error) {
        this.log(`❌ 创建 offer 失败：${error.message}`);
      }
    },

    async _handleSignal(raw) {
      let payload;
      try {
        payload = typeof raw === 'string' ? JSON.parse(raw) : raw;
      } catch (_) {
        this.log('⚠️ 无法解析信令消息');
        return;
      }

      const { type } = payload || {};
      if (!type) {
        return;
      }

      if (type === 'answer') {
        await this._handleAnswer(payload);
        return;
      }

      if (type === 'ice') {
        await this._handleRemoteCandidate(payload);
        return;
      }

      if (type === 'error') {
        this.log(`❌ 信令错误：${payload.reason || '未知原因'}`);
        return;
      }

      this.log(`⚠️ 未知信令类型：${type}`);
    },

    async _handleAnswer(payload) {
      if (!this.peer) {
        this.log('⚠️ 收到 answer 时 PeerConnection 不存在');
        return;
      }

      const { sdp } = payload;
      if (!sdp) {
        this.log('⚠️ answer 缺少 SDP');
        return;
      }

      try {
        await this.peer.setRemoteDescription({ type: 'answer', sdp });
        this.log('📥 已接收 WebRTC answer');
        await this._flushPendingCandidates();
      } catch (error) {
        this.log(`❌ 设置远端描述失败：${error.message}`);
      }
    },

    async _handleRemoteCandidate(payload) {
      if (!this.peer) {
        return;
      }

      const candidatePayload = payload.candidate;
      if (!candidatePayload) {
        if (payload.endOfCandidates && typeof this.peer.addIceCandidate === 'function') {
          try {
            await this.peer.addIceCandidate(null);
          } catch (error) {
            this.log(`⚠️ 结束 ICE 时出错：${error.message}`);
          }
        }
        return;
      }

      const candidate = new RTCIceCandidate(candidatePayload);
      if (!this.peer.remoteDescription) {
        this.pendingCandidates.push(candidate);
        return;
      }

      try {
        await this.peer.addIceCandidate(candidate);
      } catch (error) {
        this.log(`⚠️ 添加远端 ICE 失败：${error.message}`);
      }
    },

    async _flushPendingCandidates() {
      if (!this.peer || !this.peer.remoteDescription) {
        return;
      }

      const queued = this.pendingCandidates;
      this.pendingCandidates = [];
      for (const candidate of queued) {
        try {
          await this.peer.addIceCandidate(candidate);
        } catch (error) {
          this.log(`⚠️ 添加缓存 ICE 失败：${error.message}`);
        }
      }
    },

    _attachChannel(channel) {
      this.channel = channel;

      channel.addEventListener('open', () => {
        this.ready = true;
        this.setStatus('已连接', 'status--connected');
        this.log('✅ DataChannel 已打开');
      });

      const handleClose = () => {
        this.ready = false;
        if (this.suppressChannelClose) {
          return;
        }
        this.setStatus('连接中…');
        this.log('⚠️ DataChannel 已关闭');
        emitStopRequest('channel-close');
        this._restartPeer();
      };

      channel.addEventListener('close', handleClose);
      this.channelCloseHandler = handleClose;

      channel.addEventListener('error', (event) => {
        const message = event?.message || event?.error?.message;
        this.log(`⚠️ DataChannel 错误：${message || '未知错误'}`);
      });

      channel.addEventListener('message', (event) => {
        if (event?.data) {
          this.log(`ℹ️ 收到 DataChannel 消息：${event.data}`);
        }
      });
    },

    _restartPeer() {
      if (!this.shouldReconnect) {
        return;
      }
      if (!this.signaling || this.signaling.readyState !== WebSocket.OPEN) {
        return;
      }

      this._clearReconnect();
      this.reconnectTimer = window.setTimeout(() => {
        this.reconnectTimer = null;
        this.log('🔁 重新协商 DataChannel');
        this._createPeer();
      }, this.reconnectDelayMs);
    },

    _disposePeer() {
      this._closeChannel();
      this._closePeer();
      this.ready = false;
    },

    _closeChannel() {
      if (!this.channel) {
        return;
      }
      if (this.channelCloseHandler) {
        this.channel.removeEventListener('close', this.channelCloseHandler);
        this.channelCloseHandler = null;
      }
      this.suppressChannelClose = true;
      try {
        this.channel.close();
      } catch (_) {
        /* noop */
      }
      this.channel = null;
      if (this.suppressChannelClose) {
        window.setTimeout(() => {
          this.suppressChannelClose = false;
        }, 0);
      }
    },

    _closePeer() {
      if (!this.peer) {
        return;
      }
      try {
        this.peer.close();
      } catch (_) {
        /* noop */
      }
      this.peer = null;
    },

    _closeSignaling() {
      if (!this.signaling) {
        return;
      }
      try {
        this.signaling.close();
      } catch (_) {
        /* noop */
      }
      this.signaling = null;
    },

    _closeDirectSocket() {
      if (!this.socket) {
        return;
      }
      try {
        this.socket.close();
      } catch (_) {
        /* noop */
      }
      this.socket = null;
    },

    _clearReconnect() {
      if (this.reconnectTimer) {
        window.clearTimeout(this.reconnectTimer);
        this.reconnectTimer = null;
      }
    },

    _sendSignal(message) {
      if (!this.signaling || this.signaling.readyState !== WebSocket.OPEN) {
        return;
      }
      try {
        this.signaling.send(JSON.stringify(message));
      } catch (error) {
        this.log(`⚠️ 发送信令失败：${error.message}`);
      }
    },
  };

  window.VRBridge = bridge;
})();
