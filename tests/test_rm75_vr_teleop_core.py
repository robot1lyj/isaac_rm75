import struct
import unittest

from control.rm75_vr_teleop_core import (
    ControllerFrame,
    ControllerPose,
    ControllerQuaternion,
    ControllerSample,
    IncrementalPoseMapper,
    IncrementalPoseMapperConfig,
    LatestFrameBuffer,
    RobotPose,
    decode_vrp1_frame,
    websocket_accept_value,
)


def make_packet(*, timestamp=10, flags=0x02, right_grip=True, right_trigger=0.75, right_x=0.0):
    packet = bytearray(84)
    struct.pack_into("<II", packet, 0, 0x31505256, timestamp)
    packet[10] = flags
    if flags & 0x02:
        offset = 48
        struct.pack_into(
            "<ffffffff",
            packet,
            offset,
            right_x,
            0.0,
            0.0,
            0.0,
            0.0,
            0.0,
            1.0,
            right_trigger,
        )
        packet[offset + 32] = 1 if right_grip else 0
    return bytes(packet)


class Rm75VrTeleopCoreTest(unittest.TestCase):
    def test_decode_vrp1_right_controller(self):
        frame = decode_vrp1_frame(make_packet(right_x=0.25))
        self.assertEqual(frame.client_ts_ms, 10)
        self.assertFalse(frame.left.present)
        self.assertTrue(frame.right.present)
        self.assertAlmostEqual(frame.right.position.x, 0.25, places=6)
        self.assertTrue(frame.right.grip_active)

    def test_decode_rejects_bad_magic_and_size(self):
        with self.assertRaises(ValueError):
            decode_vrp1_frame(b"bad")
        bad = bytearray(make_packet())
        struct.pack_into("<I", bad, 0, 0)
        with self.assertRaises(ValueError):
            decode_vrp1_frame(bad)

    def test_latest_buffer_discards_out_of_order_frame(self):
        buffer = LatestFrameBuffer()
        first = decode_vrp1_frame(make_packet(timestamp=20))
        old = decode_vrp1_frame(make_packet(timestamp=19))
        self.assertTrue(buffer.push(first))
        self.assertFalse(buffer.push(old))
        self.assertEqual(buffer.pop().client_ts_ms, 20)

    def test_anchor_emits_robot_pose_then_increment(self):
        mapper = IncrementalPoseMapper(
            IncrementalPoseMapperConfig(
                vr_to_world_rpy_deg=(0.0, 0.0, 0.0),
                translation_scale=1.0,
                position_smoothing_tau_s=0.0,
                rotation_smoothing_tau_s=0.0,
                position_step_limit_m=0.0,
                rotation_step_limit_rad=0.0,
            )
        )
        robot_pose = RobotPose(ControllerPose(1.0, 2.0, 3.0), ControllerQuaternion())
        sample = ControllerSample(
            present=True,
            position=ControllerPose(),
            orientation=ControllerQuaternion(),
            trigger=1.0,
            grip_active=True,
        )
        anchored = mapper.update(sample, robot_pose, now=0.0)
        self.assertTrue(anchored.publish_pose)
        self.assertEqual(anchored.position, robot_pose.position)
        moved = ControllerSample(
            present=True,
            position=ControllerPose(0.2, 0.0, 0.0),
            orientation=ControllerQuaternion(),
            trigger=1.0,
            grip_active=True,
        )
        command = mapper.update(moved, robot_pose, now=0.02)
        self.assertTrue(command.publish_pose)
        self.assertAlmostEqual(command.position.x, 1.2, places=6)

    def test_release_debounce_resets_anchor(self):
        mapper = IncrementalPoseMapper(IncrementalPoseMapperConfig(grip_release_debounce_s=0.1))
        pose = RobotPose(ControllerPose(), ControllerQuaternion())
        held = ControllerSample(present=True, grip_active=True)
        mapper.update(held, pose, now=0.0)
        released = ControllerSample(present=True, grip_active=False)
        mapper.update(released, pose, now=0.05)
        self.assertTrue(mapper.tracking_active)
        mapper.update(released, pose, now=0.2)
        self.assertFalse(mapper.tracking_active)

    def test_websocket_accept_matches_rfc_example(self):
        self.assertEqual(
            websocket_accept_value("dGhlIHNhbXBsZSBub25jZQ=="),
            "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=",
        )


if __name__ == "__main__":
    unittest.main()
