#!/usr/bin/env python3
"""Convert and validate one raw FaSim trajectory as a MimicGen source HDF5."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import h5py
import numpy as np

from fasim_mimicgen_pose_adapter import FaSimMimicGenPoseAdapter


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    return parser.parse_args()


def shifted(values: np.ndarray) -> np.ndarray:
    return np.concatenate((values[1:], values[-1:]), axis=0)


def write_dataset(group: h5py.Group, name: str, values: np.ndarray) -> None:
    kwargs: dict[str, object] = {"compression": "gzip", "compression_opts": 4}
    if values.ndim == 4:
        kwargs["chunks"] = (1, *values.shape[1:])
    group.create_dataset(name, data=values, **kwargs)


def require_transition(name: str, values: np.ndarray) -> int:
    transition = np.flatnonzero(np.diff(values.astype(np.int8), prepend=values[0]) == 1)
    if transition.size != 1:
        raise ValueError(f"{name} must contain one 0->1 transition, got {transition.tolist()}")
    return int(transition[0])


def main() -> None:
    args = parse_args()
    with np.load(args.source, allow_pickle=False) as raw:
        arrays = {name: raw[name] for name in raw.files if name != "metadata_json"}
        metadata = json.loads(str(raw["metadata_json"].item()))

    required = {
        "actions",
        "joint_pos",
        "joint_vel",
        "eef_pose",
        "target_pose",
        "apple_pose",
        "place_target_pose",
        "rgb",
        "phase",
        "grasp_signal",
        "place_signal",
        "frame",
    }
    missing = sorted(required - arrays.keys())
    if missing:
        raise ValueError(f"raw episode is missing arrays: {missing}")

    sample_count = int(arrays["actions"].shape[0])
    if sample_count < 50:
        raise ValueError(f"episode is too short: {sample_count} samples")
    for name, values in arrays.items():
        if values.shape[0] != sample_count:
            raise ValueError(f"length mismatch for {name}: {values.shape[0]} != {sample_count}")
    if arrays["actions"].shape[1:] != (7,):
        raise ValueError(f"actions must be [T, 7], got {arrays['actions'].shape}")
    for name in ("eef_pose", "target_pose", "apple_pose", "place_target_pose"):
        if arrays[name].shape[1:] != (4, 4):
            raise ValueError(f"{name} must be [T, 4, 4], got {arrays[name].shape}")
    if arrays["rgb"].ndim != 4 or arrays["rgb"].shape[-1] != 3:
        raise ValueError(f"rgb must be [T, H, W, 3], got {arrays['rgb'].shape}")
    if not all(np.isfinite(values).all() for name, values in arrays.items() if name != "rgb"):
        raise ValueError("episode contains non-finite numeric values")
    if float(np.std(arrays["rgb"].astype(np.float32))) < 5.0:
        raise ValueError("recorded RGB frames have insufficient pixel variation")

    grasp_transition = require_transition("grasp_signal", arrays["grasp_signal"])
    place_transition = require_transition("place_signal", arrays["place_signal"])
    if grasp_transition >= place_transition:
        raise ValueError("grasp transition must occur before place transition")
    if not metadata.get("success", False):
        raise ValueError("raw episode is not marked successful")

    adapter = FaSimMimicGenPoseAdapter(
        position_scale_m=float(metadata["position_action_scale_m"]),
        rotation_scale_rad=float(metadata["rotation_action_scale_rad"]),
    )
    reconstructed_targets = np.stack(
        [
            adapter.action_to_target_pose(eef_pose, action)
            for eef_pose, action in zip(arrays["eef_pose"], arrays["actions"])
        ]
    )
    target_pose_error = float(
        np.max(np.abs(reconstructed_targets - arrays["target_pose"]))
    )
    if target_pose_error > 1e-5:
        raise ValueError(
            "actions and target poses are not mutually consistent: "
            f"max_error={target_pose_error:.8f}"
        )

    args.destination.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(args.destination, "w") as output:
        output.attrs["format"] = metadata["format"]
        output.attrs["format_version"] = 1
        output.attrs["env_name"] = "FaSimOriginalRM75ApplePickPlace"
        output.attrs["env_args"] = json.dumps(
            {
                "env_name": "FaSimOriginalRM75ApplePickPlace",
                "type": "isaac_sim_raw",
                "env_kwargs": {
                    "scene": metadata["scene"],
                    "robot": metadata["robot"],
                },
            }
        )
        output.attrs["metadata_json"] = json.dumps(metadata, ensure_ascii=False)

        data = output.create_group("data")
        data.attrs["total"] = sample_count
        demo = data.create_group("demo_0")
        demo.attrs["num_samples"] = sample_count
        demo.attrs["success"] = True
        demo.attrs["grasp_mode"] = metadata["grasp_mode"]
        demo.attrs["model_file"] = metadata["scene"]

        write_dataset(demo, "actions", arrays["actions"].astype(np.float32))
        states = np.concatenate((arrays["joint_pos"], arrays["joint_vel"]), axis=1)
        write_dataset(demo, "states", states.astype(np.float32))
        rewards = np.zeros(sample_count, dtype=np.float32)
        rewards[-1] = 1.0
        dones = np.zeros(sample_count, dtype=np.uint8)
        dones[-1] = 1
        write_dataset(demo, "rewards", rewards)
        write_dataset(demo, "dones", dones)
        write_dataset(demo, "phase", arrays["phase"].astype(np.int16))
        write_dataset(demo, "frame", arrays["frame"].astype(np.int32))

        obs = demo.create_group("obs")
        next_obs = demo.create_group("next_obs")
        observation_arrays = {
            "joint_pos": arrays["joint_pos"].astype(np.float32),
            "joint_vel": arrays["joint_vel"].astype(np.float32),
            "eef_pose": arrays["eef_pose"].astype(np.float32),
            "apple_pose": arrays["apple_pose"].astype(np.float32),
            "agentview_image": arrays["rgb"].astype(np.uint8),
        }
        for name, values in observation_arrays.items():
            write_dataset(obs, name, values)
            write_dataset(next_obs, name, shifted(values))

        datagen = demo.create_group("datagen_info")
        write_dataset(datagen, "eef_pose", arrays["eef_pose"].astype(np.float32))
        write_dataset(datagen, "target_pose", arrays["target_pose"].astype(np.float32))
        write_dataset(datagen, "gripper_action", arrays["actions"][:, -1:].astype(np.float32))
        object_poses = datagen.create_group("object_poses")
        write_dataset(object_poses, "apple", arrays["apple_pose"].astype(np.float32))
        write_dataset(
            object_poses,
            "place_target",
            arrays["place_target_pose"].astype(np.float32),
        )
        signals = datagen.create_group("subtask_term_signals")
        write_dataset(signals, "grasp", arrays["grasp_signal"][:, None].astype(np.uint8))
        write_dataset(signals, "place", arrays["place_signal"][:, None].astype(np.uint8))

    with h5py.File(args.destination, "r") as check:
        demo = check["data/demo_0"]
        assert int(demo.attrs["num_samples"]) == sample_count
        assert demo["obs/agentview_image"].shape[0] == sample_count
        assert demo["datagen_info/eef_pose"].shape == (sample_count, 4, 4)

    size_mb = args.destination.stat().st_size / (1024 * 1024)
    print(
        "ORIGINAL_EPISODE_HDF5 "
        f"{args.destination} samples={sample_count} size_mb={size_mb:.2f} "
        f"grasp_transition={grasp_transition} place_transition={place_transition} "
        f"target_pose_error={target_pose_error:.2e}"
    )


if __name__ == "__main__":
    main()
