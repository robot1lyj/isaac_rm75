import json
import sys
import tempfile
import unittest
from pathlib import Path

import h5py
import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import (  # noqa: E402
    CollectionEffect,
    CollectionEvent,
    CollectionState,
    CollectionStateMachine,
    OperatorEventLatch,
    validate_episode_data,
    validate_episode_hdf5_attributes,
    validate_episode_hdf5,
)


def episode(steps=3, *, datagen=False, images=False):
    payload = {
        "initial_state": {"robot": torch.zeros(15)},
        "states": {"robot": torch.zeros(steps, 15)},
        "actions": torch.zeros(steps, 7),
        "obs": {
            "eef_pos": torch.zeros(steps, 3),
            "eef_quat": torch.tensor([[1.0, 0.0, 0.0, 0.0]]).repeat(steps, 1),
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
        payload["obs"]["scene_rgb"] = torch.zeros(
            steps, 720, 640, 3, dtype=torch.uint8
        )
        payload["obs"]["wrist_rgb"] = torch.zeros(
            steps, 225, 225, 3, dtype=torch.uint8
        )
    return payload


class CollectionStateMachineTest(unittest.TestCase):
    def setUp(self):
        self.machine = CollectionStateMachine()
        self.machine.dispatch(CollectionEvent.RESET_COMPLETE)

    def test_operator_commit_exports_before_reset(self):
        started = self.machine.dispatch(CollectionEvent.START)
        self.assertEqual(started.current, CollectionState.RECORDING)
        self.assertEqual(started.effects, (CollectionEffect.BEGIN_EPISODE,))
        committed = self.machine.dispatch(CollectionEvent.COMMIT_SUCCESS)
        self.assertEqual(committed.current, CollectionState.FINALIZING)
        self.assertEqual(committed.effects, (CollectionEffect.EXPORT_SUCCESS,))
        self.assertEqual(self.machine.exported_episodes, 0)
        completed = self.machine.dispatch(CollectionEvent.EXPORT_COMPLETE)
        self.assertEqual(completed.current, CollectionState.RESETTING)
        self.assertEqual(
            completed.effects,
            (CollectionEffect.RESET_ENVIRONMENT,),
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

    def test_export_failure_holds_buffer_until_retry(self):
        self.machine.dispatch(CollectionEvent.START)
        self.machine.dispatch(CollectionEvent.COMMIT_SUCCESS)
        failed = self.machine.dispatch(CollectionEvent.EXPORT_FAILED)
        self.assertEqual(failed.current, CollectionState.SAVE_ERROR)
        self.assertEqual(failed.effects, ())
        retried = self.machine.dispatch(CollectionEvent.RETRY_EXPORT)
        self.assertEqual(retried.current, CollectionState.FINALIZING)
        self.assertEqual(retried.effects, (CollectionEffect.EXPORT_SUCCESS,))

    def test_reset_abort_and_timeout_discard_active_episode(self):
        self.machine.dispatch(CollectionEvent.START)
        reset = self.machine.dispatch(CollectionEvent.RESET)
        self.assertEqual(reset.current, CollectionState.RESETTING)
        self.assertEqual(reset.effects[0], CollectionEffect.DISCARD_EPISODE)
        self.machine.dispatch(CollectionEvent.RESET_COMPLETE)
        self.machine.dispatch(CollectionEvent.START)
        self.machine.dispatch(CollectionEvent.ABORT)
        self.assertEqual(self.machine.discarded_episodes, 2)
        self.machine.dispatch(CollectionEvent.RESET_COMPLETE)
        ready_abort = self.machine.dispatch(CollectionEvent.ABORT)
        self.assertEqual(ready_abort.effects, (CollectionEffect.RESET_ENVIRONMENT,))
        self.assertEqual(self.machine.discarded_episodes, 2)

    def test_invalid_events_fail_closed(self):
        with self.assertRaises(RuntimeError):
            self.machine.dispatch(CollectionEvent.COMMIT_SUCCESS)
        with self.assertRaises(RuntimeError):
            CollectionStateMachine().dispatch(CollectionEvent.START)


class OperatorEventLatchTest(unittest.TestCase):
    def test_repeated_sequence_after_reconnect_is_accepted_and_abort_wins(self):
        latch = OperatorEventLatch()
        self.assertTrue(latch.push_commit(1))
        self.assertEqual(latch.pop().event, CollectionEvent.COMMIT_SUCCESS)
        self.assertTrue(latch.push_commit(1))
        self.assertTrue(latch.push_abort(1))
        pending = latch.pop()
        self.assertIsNotNone(pending)
        self.assertEqual(pending.event, CollectionEvent.ABORT)
        self.assertEqual(pending.sequence, 1)
        self.assertIsNone(latch.pop())

    def test_accepts_uint8_wrap_and_rejects_out_of_range(self):
        latch = OperatorEventLatch()
        latch.push_commit(255)
        self.assertEqual(latch.pop().sequence, 255)
        latch.push_commit(0)
        self.assertEqual(latch.pop().sequence, 0)
        with self.assertRaises(ValueError):
            latch.push_abort(256)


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
        missing["obs"]["scene_rgb"] = torch.zeros(
            3, 720, 640, 3, dtype=torch.uint8
        )
        with self.assertRaises(ValueError):
            validate_episode_data(missing)

    def test_rejects_wrong_action_pose_and_image_shapes(self):
        bad = episode()
        bad["actions"] = torch.zeros(3, 8)
        with self.assertRaises(ValueError):
            validate_episode_data(bad)

    def test_official_hdf5_layout_reopens_with_success_attributes(self):
        payload = episode(datagen=True)
        summary = validate_episode_data(payload, require_datagen_info=True)

        def write_tree(group, tree):
            for key, value in tree.items():
                if isinstance(value, dict):
                    write_tree(group.create_group(key), value)
                else:
                    group.create_dataset(key, data=torch.as_tensor(value).numpy())

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dataset.hdf5"
            with h5py.File(path, "w") as file:
                data = file.create_group("data")
                data.attrs["total"] = summary.num_samples
                data.attrs["env_args"] = json.dumps(
                    {"env_name": "Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0"}
                )
                demo = data.create_group("demo_0")
                demo.attrs["num_samples"] = summary.num_samples
                demo.attrs["seed"] = 42
                demo.attrs["success"] = True
                write_tree(demo, payload)
                file.flush()
            with h5py.File(path, "r") as file:
                demo = file["data/demo_0"]
                reopened = validate_episode_hdf5_attributes(demo.attrs, summary)
                self.assertEqual(reopened.num_samples, 3)
                self.assertEqual(reopened.seed, 42)
                self.assertTrue(reopened.success)
            reopened_file = validate_episode_hdf5(
                str(path), "demo_0", require_datagen_info=True
            )
            self.assertEqual(reopened_file.demo_name, "demo_0")
            self.assertEqual(reopened_file.data.num_samples, 3)
            self.assertEqual(reopened_file.attributes.seed, 42)

    def test_hdf5_attributes_reject_failed_or_mismatched_episode(self):
        summary = validate_episode_data(episode())
        with self.assertRaises(ValueError):
            validate_episode_hdf5_attributes(
                {"num_samples": 2, "seed": 7, "success": True}, summary
            )
        with self.assertRaises(ValueError):
            validate_episode_hdf5_attributes(
                {"num_samples": 3, "seed": 7, "success": False}, summary
            )
        bad = episode()
        bad["obs"]["eef_quat"] = torch.zeros(3, 4)
        with self.assertRaises(ValueError):
            validate_episode_data(bad)
        bad = episode(images=True)
        bad["obs"]["wrist_rgb"] = torch.zeros(
            3, 224, 224, 3, dtype=torch.uint8
        )
        with self.assertRaises(ValueError):
            validate_episode_data(bad)


if __name__ == "__main__":
    unittest.main()
