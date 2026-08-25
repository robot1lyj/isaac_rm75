#!/usr/bin/env python3
"""Run one zero-error Mink step against the packaged RM75 model."""

from __future__ import annotations

import importlib.metadata
from pathlib import Path

import numpy as np
import mujoco

from control.rm75_mink_ik import Rm75MinkRuntime


def main() -> int:
    mink_version = importlib.metadata.version("mink")
    mujoco_version = tuple(int(part) for part in mujoco.__version__.split(".")[:3])
    if mink_version != "1.1.0":
        raise SystemExit(f"RM75_MINK_RUNTIME_INVALID: expected Mink 1.1.0, got {mink_version}")
    if mujoco_version < (3, 3, 6):
        raise SystemExit(
            f"RM75_MINK_RUNTIME_INVALID: MuJoCo >=3.3.6 required, got {mujoco.__version__}"
        )
    print("RM75_MINK_IMAGE_OK", mink_version, mujoco.__version__)
    runtime = Rm75MinkRuntime()
    runtime.update_measured(
        {name: 0.0 for name in runtime.config.joint_names},
        reset_seed=True,
    )
    measured_position, measured_orientation = runtime.measured_tool_pose()
    mujoco.mj_forward(runtime.model, runtime.configuration.data)
    body_id = mujoco.mj_name2id(
        runtime.model,
        mujoco.mjtObj.mjOBJ_BODY,
        runtime.config.ee_frame,
    )
    rotation = runtime.configuration.data.xmat[body_id].reshape(3, 3)
    target_position = runtime.configuration.data.xpos[body_id] + rotation @ np.asarray(
        runtime.config.tool_offset_xyz
    )
    solution = runtime.solve(target_position, (0.0, 0.0, 0.0, 1.0))
    if not np.allclose(measured_position, target_position) or not np.allclose(
        measured_orientation, (0.0, 0.0, 0.0, 1.0)
    ):
        raise SystemExit(
            "RM75_MINK_RUNTIME_INVALID: measured tool FK does not match model data"
        )
    if solution.position_error_m > 1e-8 or solution.orientation_error_rad > 1e-8:
        raise SystemExit(
            "RM75_MINK_RUNTIME_INVALID: zero-error target did not stay at the measured pose"
        )
    print(
        "RM75_MINK_RUNTIME_OK",
        {
            "model": str(Path(runtime.config.urdf_path)),
            "mink": mink_version,
            "mujoco": mujoco.__version__,
            "joint_names": list(solution.joint_names),
            "position_error_m": solution.position_error_m,
            "orientation_error_rad": solution.orientation_error_rad,
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
