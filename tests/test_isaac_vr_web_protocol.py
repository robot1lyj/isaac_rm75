import shutil
import subprocess
from pathlib import Path
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "ros2_ws/src/isaac_vr/web"


@unittest.skipUnless(shutil.which("node"), "node is required for WebXR protocol tests")
class IsaacVrWebProtocolTest(unittest.TestCase):
    def run_node(self, source: str) -> None:
        subprocess.run(
            ["node", "-e", textwrap.dedent(source)],
            cwd=ROOT,
            check=True,
        )

    def test_vrp1_keeps_84_bytes_and_encodes_a_b_sequences(self):
        protocol = WEB / "binary_protocol.js"
        self.run_node(
            f"""
            const fs = require('fs');
            const vm = require('vm');
            global.window = {{}};
            vm.runInThisContext(fs.readFileSync({str(protocol)!r}, 'utf8'));
            const state = {{
              position: {{x: 0, y: 0, z: 0}},
              quaternion: {{x: 0, y: 0, z: 0, w: 1}},
              trigger: 0,
              gripActive: false,
              primaryButtonSeq: 17,
              secondaryButtonSeq: 23,
            }};
            const frame = window.BinaryProtocol.encodeFrame(null, state, 1234);
            const bytes = new Uint8Array(frame);
            if (bytes.length !== 84) throw new Error(`size=${{bytes.length}}`);
            if (bytes[81] !== 17) throw new Error(`A=${{bytes[81]}}`);
            if (bytes[82] !== 23) throw new Error(`B=${{bytes[82]}}`);
            """
        )

    def test_quest_a_b_only_increment_on_press_edges(self):
        stream = WEB / "controller_stream.js"
        self.run_node(
            f"""
            const fs = require('fs');
            const vm = require('vm');
            let component = null;
            global.window = {{VRBridge: {{log: () => {{}}}}}};
            global.AFRAME = {{registerComponent: (_name, value) => {{component = value;}}}};
            vm.runInThisContext(fs.readFileSync({str(stream)!r}, 'utf8'));
            const instance = Object.assign({{}}, component);
            const state = {{
              hand: 'right', primaryButtonSeq: 0, secondaryButtonSeq: 0,
              _primaryButtonPressed: false, _secondaryButtonPressed: false,
            }};
            const source = {{
              profiles: ['meta-quest-touch-plus'],
              gamepad: {{mapping: 'xr-standard'}},
            }};
            const buttons = Array.from({{length: 6}}, () => ({{pressed: false, value: 0}}));
            buttons[4] = {{pressed: true, value: 1}};
            instance._updateEpisodeButtons(state, source, buttons);
            instance._updateEpisodeButtons(state, source, buttons);
            if (state.primaryButtonSeq !== 1) throw new Error(`A=${{state.primaryButtonSeq}}`);
            buttons[4] = {{pressed: false, value: 0}};
            buttons[5] = {{pressed: true, value: 1}};
            instance._updateEpisodeButtons(state, source, buttons);
            if (state.secondaryButtonSeq !== 1) throw new Error(`B=${{state.secondaryButtonSeq}}`);
            source.gamepad.mapping = '';
            buttons[4] = {{pressed: true, value: 1}};
            instance._updateEpisodeButtons(state, source, buttons);
            if (state.primaryButtonSeq !== 1) throw new Error('unsupported mapping accepted');
            """
        )

    def test_viewer_yaw_alignment_maps_session_heading_to_robot_forward(self):
        stream = WEB / "controller_stream.js"
        self.run_node(
            f"""
            const fs = require('fs');
            const vm = require('vm');
            global.window = {{VRBridge: {{log: () => {{}}}}}};
            global.AFRAME = {{registerComponent: () => {{}}}};
            vm.runInThisContext(fs.readFileSync({str(stream)!r}, 'utf8'));
            const transforms = window.IsaacVrFrameTransforms;
            const s = Math.sqrt(0.5);
            // Viewer raw forward (-Z) has been yawed to tracking-space +X.
            const alignment = transforms.viewerYawAlignment({{x: 0, y: -s, z: 0, w: s}});
            const aligned = transforms.alignPoseToViewerForward({{
              transform: {{
                position: {{x: 1, y: 0, z: 0}},
                orientation: {{x: 0, y: -s, z: 0, w: s}},
              }},
            }}, alignment);
            if (Math.abs(aligned.position.x) > 1e-6) throw new Error(`x=${{aligned.position.x}}`);
            if (Math.abs(aligned.position.z + 1) > 1e-6) throw new Error(`z=${{aligned.position.z}}`);
            """
        )


if __name__ == "__main__":
    unittest.main()
