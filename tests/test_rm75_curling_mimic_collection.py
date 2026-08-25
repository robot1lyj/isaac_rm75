import sys
from pathlib import Path
import unittest

import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import (  # noqa: E402
    CollectionEffect,
    CollectionEvent,
    CollectionState,
    CollectionStateMachine,
    validate_episode_data,
)


def episode(steps=3, *, datagen=False, images=False):
    payload = {
        "actions": torch.zeros(steps, 7),
        "obs": {
            "policy": {
                "eef_pos": torch.zeros(steps, 3),
                "eef_quat": torch.tensor([[1.0, 0.0, 0.0, 0.0]]).repeat(steps, 1),
            }
        },
    }
    if datagen:
        identity = torch.eye(4).repeat(steps, 1, 1)
        payload["obs"]["datagen_info"] = {
            "eef_pose": {"rm75": identity.clone()},
            "object_pose": {"curling_handle": identity.clone()},
            "target_eef_pose": {"rm75": identity.clone()},
            "subtask_term_signals": {},
        }
    if images:
        payload["obs"]["policy"]["scene_rgb"] = torch.zeros(
            steps, 720, 640, 3, dtype=torch.uint8
        )
        payload["obs"]["policy"]["wrist_rgb"] = torch.zeros(
            steps, 225, 225, 3, dtype=torch.uint8
        )
    return payload


class CollectionStateMachineTest(unittest.TestCase):
    def setUp(self):
        self.machine = CollectionStateMachine()
        self.machine.dispatch(CollectionEvent.RESET_COMPLETE)

    def test_success_exports_then_resets(self):
        started = self.machine.dispatch(CollectionEvent.START)
        self.assertEqual(started.current, CollectionState.RECORDING)
        self.assertEqual(started.effects, (CollectionEffect.BEGIN_EPISODE,))
        completed = self.machine.dispatch(CollectionEvent.SUCCESS)
        self.assertEqual(completed.current, CollectionState.RESETTING)
        self.assertEqual(
            completed.effects,
            (CollectionEffect.EXPORT_SUCCESS, CollectionEffect.RESET_ENVIRONMENT),
        )
        self.assertEqual(self.machine.attempted_episodes, 1)
        self.assertEqual(self.machine.exported_episodes, 1)

    def test_stop_pauses_and_start_resumes_same_episode(self):
        self.machine.dispatch(CollectionEvent.START)
        stopped = self.machine.dispatch(CollectionEvent.STOP)
        self.assertEqual(stopped.current, CollectionState.PAUSED)
        resumed = self.machine.dispatch(CollectionEvent.START)
        self.assertEqual(resumed.effects, (CollectionEffect.RESUME_EPISODE,))
        self.assertEqual(self.machine.attempted_episodes, 1)

    def test_reset_and_failure_discard_active_episode(self):
        self.machine.dispatch(CollectionEvent.START)
        reset = self.machine.dispatch(CollectionEvent.RESET)
        self.assertEqual(reset.current, CollectionState.RESETTING)
        self.assertEqual(reset.effects[0], CollectionEffect.DISCARD_EPISODE)
        self.machine.dispatch(CollectionEvent.RESET_COMPLETE)
        self.machine.dispatch(CollectionEvent.START)
        self.machine.dispatch(CollectionEvent.FAILURE)
        self.assertEqual(self.machine.discarded_episodes, 2)

    def test_invalid_events_fail_closed(self):
        with self.assertRaises(RuntimeError):
            self.machine.dispatch(CollectionEvent.SUCCESS)
        with self.assertRaises(RuntimeError):
            CollectionStateMachine().dispatch(CollectionEvent.START)


class EpisodeDataContractTest(unittest.TestCase):
    def test_raw_and_annotated_state_datasets(self):
        raw = validate_episode_data(episode())
        self.assertEqual(raw.num_samples, 3)
        self.assertFalse(raw.has_datagen_info)
        annotated = validate_episode_data(episode(datagen=True), require_datagen_info=True)
        self.assertTrue(annotated.has_datagen_info)

    def test_visuomotor_extension_requires_both_native_images(self):
        summary = validate_episode_data(episode(images=True), require_images=True)
        self.assertTrue(summary.has_images)
        missing = episode()
        missing["obs"]["policy"]["scene_rgb"] = torch.zeros(
            3, 720, 640, 3, dtype=torch.uint8
        )
        with self.assertRaises(ValueError):
            validate_episode_data(missing)

    def test_rejects_wrong_action_pose_and_image_shapes(self):
        bad = episode()
        bad["actions"] = torch.zeros(3, 8)
        with self.assertRaises(ValueError):
            validate_episode_data(bad)
        bad = episode()
        bad["obs"]["policy"]["eef_quat"] = torch.zeros(3, 4)
        with self.assertRaises(ValueError):
            validate_episode_data(bad)
        bad = episode(images=True)
        bad["obs"]["policy"]["wrist_rgb"] = torch.zeros(
            3, 224, 224, 3, dtype=torch.uint8
        )
        with self.assertRaises(ValueError):
            validate_episode_data(bad)


if __name__ == "__main__":
    unittest.main()
