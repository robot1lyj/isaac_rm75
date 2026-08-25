#!/usr/bin/env python3
"""Render the two v003 RGB cameras and save their real pixel arrays."""

from __future__ import annotations

import argparse
from pathlib import Path

from isaacsim import SimulationApp


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--warmup-frames", type=int, default=48)
    return parser


ARGS = _parser().parse_args()
APP = SimulationApp(
    {
        "headless": True,
        "anti_aliasing": 0,
        "width": 720,
        "height": 640,
    }
)

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from isaacsim.core.api import World  # noqa: E402
from isaacsim.core.utils.stage import open_stage  # noqa: E402
from isaacsim.sensors.camera import Camera  # noqa: E402


SCENE_CAMERA_PATH = "/World/Sensors/scene_camera"
WRIST_CAMERA_PATH = (
    "/World/RM75Mount/RM75/link7/ee/ee_fb_405/"
    "camera_stand_d405/d405/wrist_cam/wrist_camera"
)


def _rgb(camera: Camera, expected: tuple[int, int]) -> np.ndarray:
    rgba = camera.get_rgba()
    if rgba is None:
        raise RuntimeError(f"camera returned no pixels: {camera.prim_path}")
    value = np.asarray(rgba)
    if value.dtype != np.uint8:
        value = np.clip(value * 255.0 if value.max() <= 1.0 else value, 0, 255).astype(
            np.uint8
        )
    rgb = value[..., :3]
    expected_shape = (expected[1], expected[0], 3)
    if rgb.shape != expected_shape:
        raise RuntimeError(
            f"{camera.prim_path} pixels={rgb.shape}, expected={expected_shape}"
        )
    if float(rgb.std()) < 1.0:
        raise RuntimeError(f"{camera.prim_path} image is effectively blank")
    return rgb


def main() -> int:
    if not ARGS.scene.is_file():
        raise FileNotFoundError(ARGS.scene)
    if ARGS.warmup_frames < 1:
        raise ValueError("--warmup-frames must be positive")
    ARGS.output_dir.mkdir(parents=True, exist_ok=True)
    if not open_stage(str(ARGS.scene.resolve())):
        raise RuntimeError(f"failed to open stage: {ARGS.scene}")

    world = World(stage_units_in_meters=1.0, physics_dt=1.0 / 60.0)
    scene_camera = Camera(
        prim_path=SCENE_CAMERA_PATH,
        name="rm75_scene_camera",
        resolution=(720, 640),
        frequency=20,
    )
    wrist_camera = Camera(
        prim_path=WRIST_CAMERA_PATH,
        name="rm75_wrist_camera",
        resolution=(225, 225),
        frequency=20,
    )
    world.reset()
    scene_camera.initialize()
    wrist_camera.initialize()
    world.play()
    for _ in range(ARGS.warmup_frames):
        world.step(render=True)

    scene_rgb = _rgb(scene_camera, (720, 640))
    wrist_rgb = _rgb(wrist_camera, (225, 225))
    scene_path = ARGS.output_dir / "rm75_v003_scene_720x640.png"
    wrist_path = ARGS.output_dir / "rm75_v003_wrist_225x225.png"
    Image.fromarray(scene_rgb).save(scene_path)
    Image.fromarray(wrist_rgb).save(wrist_path)
    print(
        "V003_CAMERA_CAPTURE_OK "
        f"scene={scene_path} shape={scene_rgb.shape} std={scene_rgb.std():.3f} "
        f"wrist={wrist_path} shape={wrist_rgb.shape} std={wrist_rgb.std():.3f}",
        flush=True,
    )
    return 0


try:
    raise SystemExit(main())
finally:
    APP.close()
