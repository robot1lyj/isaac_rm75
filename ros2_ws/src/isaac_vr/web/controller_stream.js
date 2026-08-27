(function () {
  const MAX_BUFFERED_BYTES = 1024;
  const LOW_POWER_PIXEL_RATIO = 0.5;
  const LOW_POWER_FRAMEBUFFER_SCALE = 0.5;
  const MAX_FOVEATION = 1;
  const PREFERRED_FRAME_RATES = [90, 72];
  const XR_SESSION_WAIT_MS = 2500;
  const XR_SESSION_POLL_MS = 50;
  const PRIMARY_BUTTON_INDEX = 4;
  const SECONDARY_BUTTON_INDEX = 5;
  const QUEST_TOUCH_PROFILE_PREFIXES = ['oculus-touch', 'meta-quest-touch'];

  function normalizeQuaternion(quaternion) {
    const q = quaternion || {};
    const x = Number(q.x) || 0;
    const y = Number(q.y) || 0;
    const z = Number(q.z) || 0;
    const w = Number.isFinite(Number(q.w)) ? Number(q.w) : 1;
    const norm = Math.hypot(x, y, z, w);
    if (norm < 1e-9) return { x: 0, y: 0, z: 0, w: 1 };
    return { x: x / norm, y: y / norm, z: z / norm, w: w / norm };
  }

  function multiplyQuaternion(left, right) {
    const a = normalizeQuaternion(left);
    const b = normalizeQuaternion(right);
    return normalizeQuaternion({
      x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
      y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
      z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
      w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
    });
  }

  function rotateVector(quaternion, vector) {
    const q = normalizeQuaternion(quaternion);
    const vx = Number(vector.x) || 0;
    const vy = Number(vector.y) || 0;
    const vz = Number(vector.z) || 0;
    const tx = 2 * (q.y * vz - q.z * vy);
    const ty = 2 * (q.z * vx - q.x * vz);
    const tz = 2 * (q.x * vy - q.y * vx);
    return {
      x: vx + q.w * tx + (q.y * tz - q.z * ty),
      y: vy + q.w * ty + (q.z * tx - q.x * tz),
      z: vz + q.w * tz + (q.x * ty - q.y * tx),
    };
  }

  function viewerYawAlignment(viewerOrientation) {
    // WebXR is right-handed, Y-up and looks along local -Z.  Remove only the
    // viewer's session-start yaw so physical forward is canonical -Z; pitch
    // and roll must not tilt the robot's horizontal plane.
    const forward = rotateVector(viewerOrientation, { x: 0, y: 0, z: -1 });
    const horizontalNorm = Math.hypot(forward.x, forward.z);
    if (horizontalNorm < 1e-6) return null;
    const yaw = Math.atan2(forward.x / horizontalNorm, -forward.z / horizontalNorm);
    return { x: 0, y: Math.sin(0.5 * yaw), z: 0, w: Math.cos(0.5 * yaw) };
  }

  function alignPoseToViewerForward(pose, alignment) {
    const correction = alignment || { x: 0, y: 0, z: 0, w: 1 };
    return {
      position: rotateVector(correction, pose.transform.position),
      orientation: multiplyQuaternion(correction, pose.transform.orientation),
    };
  }

  // Export the pure transform helpers for the Node-based protocol gate.
  window.IsaacVrFrameTransforms = {
    viewerYawAlignment,
    alignPoseToViewerForward,
    rotateVector,
  };

  function createControllerState(hand) {
    return {
      hand,
      position: { x: 0, y: 0, z: 0 },
      quaternion: { x: 0, y: 0, z: 0, w: 1 },
      gripActive: false,
      trigger: 0,
      primaryButtonSeq: 0,
      secondaryButtonSeq: 0,
      _primaryButtonPressed: false,
      _secondaryButtonPressed: false,
    };
  }

  function getBridge() {
    return window.VRBridge || null;
  }

  AFRAME.registerComponent('controller-stream', {
    schema: {
      hands: { type: 'string', default: 'both' },
    },

    init() {
      this.scene = this.el.sceneEl || this.el;
      this._xrSession = null;
      this._refSpace = null;
      this._active = false;
      this._frameRateNegotiated = false;
      this._prevPixelRatio = null;
      this._prevFoveation = null;
      this._binaryMissingWarned = false;
      this._missingGripSpaceWarned = false;
      this._sessionWaitWarned = false;
      this._onXRFrame = this._onXRFrame.bind(this);
      this._emptyButtons = [];
      this._leftState = createControllerState('left');
      this._rightState = createControllerState('right');
      this._gripWasActive = false;
      this._viewerYawAlignment = null;
      this._viewerYawLogged = false;

      this._handleEnterVR = () => {
        this._startXRLoop();
      };
      this._handleExitVR = () => {
        this._stopXRLoop();
      };
      if (this.scene) {
        this.scene.addEventListener('enter-vr', this._handleEnterVR);
        this.scene.addEventListener('exit-vr', this._handleExitVR);
      }
    },

    pause() {
      this._stopXRLoop();
    },

    remove() {
      if (this.scene) {
        this.scene.removeEventListener('enter-vr', this._handleEnterVR);
        this.scene.removeEventListener('exit-vr', this._handleExitVR);
      }
      this._stopXRLoop();
    },

    async _startXRLoop() {
      if (this._active || !this.scene) {
        return;
      }
      const renderer = this.scene.renderer;
      const session = await this._waitForXRSession(renderer);
      if (!session) {
        const bridge = getBridge();
        if (bridge && !this._sessionWaitWarned) {
          this._sessionWaitWarned = true;
          bridge.log('⚠️ 已进入 VR，但暂未拿到 XRSession，手柄发送循环未启动');
        }
        return;
      }

      this._applyRendererRuntimeProfile(renderer);

      this._xrSession = session;
      try {
        this._refSpace = await session.requestReferenceSpace('local');
      } catch (firstError) {
        try {
          this._refSpace = await session.requestReferenceSpace('local-floor');
        } catch (_) {
          const bridge = getBridge();
          if (bridge) {
            bridge.log(`⚠️ 无法获取 XR referenceSpace：${firstError.message || firstError}`);
          }
          this._xrSession = null;
          this._refSpace = null;
          return;
        }
      }
      this._active = true;
      this._frameRateNegotiated = false;

      session.addEventListener('end', () => this._stopXRLoop(), { once: true });
      session.requestAnimationFrame(this._onXRFrame);
    },

    async _waitForXRSession(renderer) {
      if (!renderer || !renderer.xr || typeof renderer.xr.getSession !== 'function') {
        return null;
      }
      const deadline = performance.now() + XR_SESSION_WAIT_MS;
      let session = renderer.xr.getSession();
      while (!session && performance.now() < deadline) {
        await new Promise((resolve) => window.setTimeout(resolve, XR_SESSION_POLL_MS));
        session = renderer.xr.getSession();
      }
      return session || null;
    },

    _stopXRLoop() {
      this._active = false;
      this._restoreRendererRuntimeProfile(this.scene ? this.scene.renderer : null);
      this._xrSession = null;
      this._refSpace = null;
      this._frameRateNegotiated = false;
      this._prevPixelRatio = null;
      this._prevFoveation = null;
      this._viewerYawAlignment = null;
      this._viewerYawLogged = false;
    },

    _getHandsMode() {
      const rawMode = this.data.hands;
      return rawMode === 'left' || rawMode === 'right' ? rawMode : 'both';
    },

    _readButtonValue(button) {
      if (!button) return 0;
      if (typeof button.value === 'number') {
        return button.value;
      }
      return button.pressed ? 1 : 0;
    },

    _isButtonPressed(button) {
      if (!button) return false;
      return Boolean(button.pressed) || this._readButtonValue(button) > 0.5;
    },

    _isQuestTouchSource(source) {
      const profiles = Array.isArray(source.profiles) ? source.profiles : [];
      return profiles.some((profile) => (
        QUEST_TOUCH_PROFILE_PREFIXES.some((prefix) => profile.startsWith(prefix))
      ));
    },

    _updateEpisodeButtons(state, source, buttons) {
      // 第一阶段只使用 Quest 右手 A/B：A 提交成功，B 放弃并重置。
      // 使用按下沿序号而不是持续布尔量，使 latest-only 接收端不会因长按
      // 重复触发，也不会因中间帧被覆盖而漏掉一次已经发生的事件。
      if (state.hand !== 'right') {
        state.primaryButtonSeq = 0;
        state.secondaryButtonSeq = 0;
        state._primaryButtonPressed = false;
        state._secondaryButtonPressed = false;
        return;
      }
      const supported = (
        this._isQuestTouchSource(source)
        && source.gamepad
        && source.gamepad.mapping === 'xr-standard'
      );
      const primaryPressed = supported
        && buttons.length > PRIMARY_BUTTON_INDEX
        && this._isButtonPressed(buttons[PRIMARY_BUTTON_INDEX]);
      const secondaryPressed = supported
        && buttons.length > SECONDARY_BUTTON_INDEX
        && this._isButtonPressed(buttons[SECONDARY_BUTTON_INDEX]);

      if (primaryPressed && !state._primaryButtonPressed) {
        state.primaryButtonSeq = (state.primaryButtonSeq + 1) & 0xff;
        const bridge = getBridge();
        if (bridge) bridge.log(`🟢 右手 A：提交成功 episode #${state.primaryButtonSeq}`);
      }
      if (secondaryPressed && !state._secondaryButtonPressed) {
        state.secondaryButtonSeq = (state.secondaryButtonSeq + 1) & 0xff;
        const bridge = getBridge();
        if (bridge) bridge.log(`🔴 右手 B：放弃并重置 episode #${state.secondaryButtonSeq}`);
      }
      state._primaryButtonPressed = primaryPressed;
      state._secondaryButtonPressed = secondaryPressed;
    },

    _applyRendererRuntimeProfile(renderer) {
      if (!renderer) {
        return;
      }
      if (typeof renderer.getPixelRatio === 'function' && typeof renderer.setPixelRatio === 'function') {
        try {
          this._prevPixelRatio = renderer.getPixelRatio();
          renderer.setPixelRatio(LOW_POWER_PIXEL_RATIO);
        } catch (_) {
          this._prevPixelRatio = null;
        }
      }
      if (renderer.xr && typeof renderer.xr.setFoveation === 'function') {
        try {
          this._prevFoveation =
            typeof renderer.xr.getFoveation === 'function' ? renderer.xr.getFoveation() : null;
          renderer.xr.setFoveation(MAX_FOVEATION);
        } catch (_) {
          this._prevFoveation = null;
        }
      }
      if (renderer.xr && typeof renderer.xr.setFramebufferScaleFactor === 'function') {
        try {
          renderer.xr.setFramebufferScaleFactor(LOW_POWER_FRAMEBUFFER_SCALE);
        } catch (_) {
          // ignore
        }
      }
    },

    _restoreRendererRuntimeProfile(renderer) {
      if (!renderer) {
        return;
      }
      if (this._prevPixelRatio != null && typeof renderer.setPixelRatio === 'function') {
        try {
          renderer.setPixelRatio(this._prevPixelRatio);
        } catch (_) {
          // ignore
        }
      }
      if (
        this._prevFoveation != null
        && renderer.xr
        && typeof renderer.xr.setFoveation === 'function'
      ) {
        try {
          renderer.xr.setFoveation(this._prevFoveation);
        } catch (_) {
          // ignore
        }
      }
    },

    _negotiateFrameRate(frame) {
      if (this._frameRateNegotiated) {
        return;
      }
      this._frameRateNegotiated = true;
      const session = frame.session;
      const bridge = getBridge();
      const log = bridge ? bridge.log.bind(bridge) : console.log;

      const supportedRates = session.supportedFrameRates;
      let numericRates = [];
      if (supportedRates != null) {
        try {
          numericRates = Array.from(supportedRates).filter(
            (val) => typeof val === 'number' && Number.isFinite(val),
          );
        } catch (_) {
          numericRates = [];
        }
      }
      if (numericRates.length) {
        log(`🎯 supportedFrameRates: ${numericRates.join(', ')} Hz`);
      } else {
        log('🎯 supportedFrameRates: unavailable');
      }

      const currentRate = session.frameRate;
      if (typeof currentRate === 'number' && Number.isFinite(currentRate)) {
        log(`🎯 current frameRate: ${currentRate} Hz`);
      } else if (currentRate !== undefined) {
        log(`🎯 current frameRate: ${currentRate}`);
      } else {
        log('🎯 current frameRate: unavailable');
      }

      if (typeof session.updateTargetFrameRate !== 'function') {
        log('🎯 updateTargetFrameRate: unsupported');
        return;
      }
      if (!numericRates.length) {
        log('🎯 updateTargetFrameRate supported but rates unavailable');
        return;
      }

      let targetRate = null;
      for (const rate of PREFERRED_FRAME_RATES) {
        if (numericRates.includes(rate)) {
          targetRate = rate;
          break;
        }
      }
      if (targetRate == null) {
        const le90 = numericRates.filter((rate) => rate <= 90);
        targetRate = le90.length ? Math.max(...le90) : Math.max(...numericRates);
      }
      session.updateTargetFrameRate(targetRate).then(
        () => {
          log(`🎯 updateTargetFrameRate(${targetRate}) ok`);
        },
        (err) => {
          const message = err && err.message ? err.message : String(err);
          log(`⚠️ updateTargetFrameRate(${targetRate}) failed: ${message}`);
        },
      );
    },

    _isChannelBackedUp(channel) {
      return Boolean(
        channel
        && typeof channel.bufferedAmount === 'number'
        && channel.bufferedAmount > MAX_BUFFERED_BYTES
      );
    },

    _updateControllerState(state, pose, source, emptyButtons) {
      const { position, orientation } = alignPoseToViewerForward(
        pose,
        this._viewerYawAlignment,
      );
      const buttons =
        source.gamepad && Array.isArray(source.gamepad.buttons) ? source.gamepad.buttons : emptyButtons;
      const triggerValue = this._readButtonValue(buttons[0]);
      const gripValue = this._readButtonValue(buttons[1]);
      this._updateEpisodeButtons(state, source, buttons);

      const pos = state.position;
      pos.x = position.x;
      pos.y = position.y;
      pos.z = position.z;
      const quat = state.quaternion;
      quat.x = orientation.x;
      quat.y = orientation.y;
      quat.z = orientation.z;
      quat.w = orientation.w;
      state.gripActive = gripValue > 0.5;
      state.trigger = triggerValue;
      return state;
    },

    _collectControllerStates(frame) {
      const mode = this._getHandsMode();
      const shouldSend = (handKey) => mode === 'both' || mode === handKey;

      let leftState = null;
      let rightState = null;
      const emptyButtons = this._emptyButtons;
      for (const source of frame.session.inputSources) {
        const handKey = source.handedness;
        if ((handKey !== 'left' && handKey !== 'right') || !shouldSend(handKey)) {
          continue;
        }
        const space = source.gripSpace;
        if (!space) {
          if (!this._missingGripSpaceWarned) {
            this._missingGripSpaceWarned = true;
            const bridge = getBridge();
            if (bridge) {
              bridge.log('⚠️ 手柄 gripSpace 不可用，已跳过该帧');
            }
          }
          continue;
        }
        const pose = frame.getPose(space, this._refSpace);
        if (!pose) {
          continue;
        }
        const state = handKey === 'left' ? this._leftState : this._rightState;
        const updated = this._updateControllerState(state, pose, source, emptyButtons);
        if (handKey === 'left') {
          leftState = updated;
        } else {
          rightState = updated;
        }
      }
      return { leftState, rightState };
    },

    _onXRFrame(_time, frame) {
      if (!this._active || !frame || !this._xrSession || !this._refSpace) {
        return;
      }

      this._negotiateFrameRate(frame);
      if (!this._viewerYawAlignment && typeof frame.getViewerPose === 'function') {
        const viewerPose = frame.getViewerPose(this._refSpace);
        if (viewerPose && viewerPose.transform) {
          this._viewerYawAlignment = viewerYawAlignment(viewerPose.transform.orientation);
          if (this._viewerYawAlignment && !this._viewerYawLogged) {
            this._viewerYawLogged = true;
            const bridge = getBridge();
            if (bridge) {
              bridge.log('🧭 已标定朝向：进入 VR 时的头部前方 = 机器人 +X');
            }
          }
        }
      }

      const bridge = getBridge();
      if (!bridge || !bridge.ready) {
        this._xrSession.requestAnimationFrame(this._onXRFrame);
        return;
      }

      const protocol = window.BinaryProtocol;
      if (!protocol || typeof protocol.encodeFrame !== 'function') {
        if (!this._binaryMissingWarned) {
          this._binaryMissingWarned = true;
          bridge.log('❌ BinaryProtocol 未加载，无法发送手柄数据');
        }
        this._xrSession.requestAnimationFrame(this._onXRFrame);
        return;
      }

      if (this._isChannelBackedUp(bridge.channel || bridge.socket)) {
        this._xrSession.requestAnimationFrame(this._onXRFrame);
        return;
      }

      const now = Date.now();
      const { leftState, rightState } = this._collectControllerStates(frame);
      // 握持状态变化 → 通知 UI 更新指示灯
      const gripNow = (leftState && leftState.gripActive) || (rightState && rightState.gripActive);
      if (gripNow !== this._gripWasActive) {
        this._gripWasActive = gripNow;
        document.dispatchEvent(new CustomEvent('grip-state-change', { detail: { active: gripNow } }));
      }
      if ((leftState || rightState) && typeof bridge.send === 'function') {
        try {
          const buffer = protocol.encodeFrame(leftState, rightState, now);
          bridge.send(buffer);
        } catch (err) {
          console.warn('Failed to send binary controller state', err);
        }
      }

      this._xrSession.requestAnimationFrame(this._onXRFrame);
    },
  });
})();
