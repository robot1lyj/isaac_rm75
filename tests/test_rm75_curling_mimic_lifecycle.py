import sys
from pathlib import Path
import unittest

import torch


PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "source/rm75_curling_mimic"
sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic import (  # noqa: E402
    SynchronizedSingleEnvLifecycle,
    validate_observation,
)


def observation(position: float = 0.0):
    return {
        "policy": {
            "eef_pos": torch.tensor([[position, 0.0, 0.5]]),
            "eef_quat": torch.tensor([[1.0, 0.0, 0.0, 0.0]]),
        },
        "datagen_info": {
            "curling_handle_pose": torch.tensor(
                [[0.55, 0.0, 0.18, 1.0, 0.0, 0.0, 0.0]]
            ),
        },
        "subtask_terms": {"grasp_handle": torch.tensor([False])},
    }


class CurlingMimicLifecycleTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.position = 0.0

        def reset_scene(seed):
            self.events.append(("reset", seed))
            generator = torch.Generator().manual_seed(seed)
            self.position = float(torch.rand((), generator=generator))

        def apply_action(action):
            self.events.append(("action", action.clone()))

        def physics_step():
            self.events.append(("physics", None))

        self.lifecycle = SynchronizedSingleEnvLifecycle(
            reset_scene=reset_scene,
            apply_action=apply_action,
            physics_step=physics_step,
            observe=lambda: observation(self.position),
        )

    def test_step_requires_reset_and_exact_action_shape(self):
        with self.assertRaises(RuntimeError):
            self.lifecycle.step(torch.zeros(1, 7))
        self.lifecycle.reset(seed=1)
        with self.assertRaises(ValueError):
            self.lifecycle.step(torch.zeros(7))
        with self.assertRaises(ValueError):
            self.lifecycle.step(torch.full((1, 7), float("nan")))

    def test_one_action_advances_exactly_three_physics_steps(self):
        obs, info = self.lifecycle.reset(seed=7)
        self.assertEqual(info, {"seed": 7, "reset_index": 1})
        self.assertEqual(tuple(obs["policy"]["eef_pos"].shape), (1, 3))
        self.events.clear()
        self.lifecycle.step(torch.zeros(1, 7))
        self.assertEqual([event[0] for event in self.events], [
            "action", "physics", "physics", "physics"
        ])
        self.assertEqual(self.lifecycle.action_steps, 1)
        self.assertEqual(self.lifecycle.physics_steps, 3)
        self.assertEqual(self.lifecycle.total_action_steps, 1)
        self.assertEqual(self.lifecycle.total_physics_steps, 3)
        self.assertAlmostEqual(self.lifecycle.physics_dt, 1.0 / 60.0)
        self.assertAlmostEqual(self.lifecycle.step_dt, 1.0 / 20.0)

    def test_one_hundred_same_seed_resets_are_identical(self):
        reference = None
        for _ in range(100):
            obs, _ = self.lifecycle.reset(seed=20260825)
            pose = obs["policy"]["eef_pos"].clone()
            if reference is None:
                reference = pose
            else:
                torch.testing.assert_close(pose, reference, rtol=0.0, atol=0.0)
        self.assertEqual(self.lifecycle.total_resets, 100)
        self.assertEqual(self.lifecycle.total_action_steps, 0)

    def test_observation_schema_rejects_missing_shape_and_bad_quaternion(self):
        with self.assertRaises(ValueError):
            validate_observation({})
        bad = observation()
        bad["policy"]["eef_pos"] = torch.zeros(3)
        with self.assertRaises(ValueError):
            validate_observation(bad)
        bad = observation()
        bad["policy"]["eef_quat"] = torch.zeros(1, 4)
        with self.assertRaises(ValueError):
            validate_observation(bad)


if __name__ == "__main__":
    unittest.main()
