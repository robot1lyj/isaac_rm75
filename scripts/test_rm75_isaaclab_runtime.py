#!/usr/bin/env python3
"""Runtime gate for the pinned Isaac Lab Mimic and Robomimic stack."""

from __future__ import annotations

import json
from importlib.metadata import version
from pathlib import Path

from isaacsim import SimulationApp


ISAACLAB_COMMIT = "37ddf626871758333d6ed89cf64ad702aef127d0"


def main() -> int:
    app = SimulationApp({"headless": True})
    print("RM75_RUNTIME_STAGE app_created", flush=True)
    sim = None
    try:
        import h5py
        import fastapi
        import isaaclab
        import isaaclab_mimic
        import robomimic
        from isaaclab.envs import ManagerBasedRLMimicEnv
        from isaaclab.managers import RecorderManager
        from isaaclab.sim import SimulationCfg, SimulationContext
        from isaaclab.utils.datasets import HDF5DatasetFileHandler
        from isaaclab_mimic.datagen import DataGenerator

        del h5py, fastapi, isaaclab, isaaclab_mimic, robomimic
        del ManagerBasedRLMimicEnv, RecorderManager, HDF5DatasetFileHandler, DataGenerator

        sim = SimulationContext(SimulationCfg(dt=0.01))
        print("RM75_RUNTIME_STAGE sim_created", flush=True)
        sim.reset()
        print("RM75_RUNTIME_STAGE sim_reset", flush=True)
        sim.step(render=False)
        print("RM75_RUNTIME_STAGE sim_stepped", flush=True)
        sim.clear_all_callbacks()
        print("RM75_RUNTIME_STAGE callbacks_cleared", flush=True)
        sim.clear_instance()
        print("RM75_RUNTIME_STAGE instance_cleared", flush=True)
        sim = None

        commit_file = Path("/opt/IsaacLab/.rm75-source-commit")
        commit = commit_file.read_text(encoding="utf-8").strip()
        if commit != ISAACLAB_COMMIT:
            raise RuntimeError(f"unexpected Isaac Lab source commit: {commit}")

        result = {
            "isaaclab_commit": commit,
            "isaaclab_package": version("isaaclab"),
            "isaaclab_mimic_package": version("isaaclab_mimic"),
            "robomimic_package": version("robomimic"),
            "h5py_package": version("h5py"),
            "fastapi_package": version("fastapi"),
            "starlette_package": version("starlette"),
            "ml_dtypes_package": version("ml-dtypes"),
            "simulation_steps": 1,
        }
        print("RM75_ISAACLAB_RUNTIME_OK", json.dumps(result, sort_keys=True), flush=True)
        return 0
    finally:
        if sim is not None:
            sim.clear_all_callbacks()
            sim.clear_instance()
        app.close()


if __name__ == "__main__":
    raise SystemExit(main())
