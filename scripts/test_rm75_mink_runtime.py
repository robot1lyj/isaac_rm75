#!/usr/bin/env python3
"""Run one zero-error Mink step against the packaged RM75 model."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import mujoco

from control.rm75_mink_ik import Rm75MinkRuntime


def main() -> int:
    runtime = Rm75MinkRuntime()
    runtime.update_measured(
        {name: 0.0 for name in runtime.config.joint_names},
        reset_seed=True,
    )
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
    if solution.position_error_m > 1e-8 or solution.orientation_error_rad > 1e-8:
        raise SystemExit(
            "RM75_MINK_RUNTIME_INVALID: zero-error target did not stay at the measured pose"
        )
    print(
        "RM75_MINK_RUNTIME_OK",
        {
            "model": str(Path(runtime.config.urdf_path)),
            "mujoco": mujoco.__version__,
            "joint_names": list(solution.joint_names),
            "position_error_m": solution.position_error_m,
            "orientation_error_rad": solution.orientation_error_rad,
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
