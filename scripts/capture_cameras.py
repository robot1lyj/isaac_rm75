"""Capture the scene and OmniPicker wrist cameras in Isaac Sim."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image

from isaacsim import SimulationApp


SCENE = (
    sys.argv[1]
    if len(sys.argv) > 1
    else "/workspace/FaSim-Isaac/scenes/rm75_omnipicker_fruit.usda"
)
OUTPUT_DIR = Path(
    sys.argv[2]
    if len(sys.argv) > 2
    else "/workspace/FaSim-Isaac/outputs/screenshots"
)
RESOLUTION = (1280, 720)
ARM_JOINT_POSITIONS_DEG = (0, 0, 0, 88.99594, 0, 90.49582, 0)
WRIST_CAMERA_PATH = (
    "/World/RM75_OmniPicker/Realman_RM75/link7/ee/ee_fb_405/"
    "camera_stand_d405/d405/wrist_camera"
)


def save_rgba(camera, output_path: Path) -> None:
    rgba = camera.get_rgba()
    if rgba is None or rgba.size == 0:
        raise RuntimeError(f"camera returned no pixels: {camera.prim_path}")

    pixels = np.asarray(rgba)
    if pixels.dtype != np.uint8:
        if np.nanmax(pixels) <= 1.0:
            pixels = pixels * 255.0
        pixels = np.clip(pixels, 0, 255).astype(np.uint8)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels[:, :, :3]).save(output_path)
    print(
        f"FASIM_CAPTURED {camera.prim_path} -> {output_path} "
        f"shape={pixels.shape}",
        flush=True,
    )


app = SimulationApp(
    {
        "headless": True,
        "width": RESOLUTION[0],
        "height": RESOLUTION[1],
    }
)

try:
    import omni.timeline
    import omni.usd
    from isaacsim.core.prims import Articulation
    from isaacsim.sensors.camera import Camera

    context = omni.usd.get_context()
    context.open_stage(SCENE)
    for update_count in range(2000):
        app.update()
        if update_count >= 5 and context.get_stage_loading_status()[2] == 0:
            break
    else:
        raise TimeoutError("scene did not finish loading after 2000 updates")

    stage = context.get_stage()
    stage.Load()
    for _ in range(30):
        app.update()

    cameras = (
        (
            Camera(
                prim_path="/World/project_scene_camera",
                name="scene_camera",
                resolution=RESOLUTION,
            ),
            OUTPUT_DIR / "scene_camera.png",
        ),
        (
            Camera(
                prim_path=WRIST_CAMERA_PATH,
                name="wrist_camera",
                resolution=RESOLUTION,
            ),
            OUTPUT_DIR / "wrist_camera.png",
        ),
    )

    for camera, _ in cameras:
        camera.initialize()

    timeline = omni.timeline.get_timeline_interface()
    timeline.play()
    for _ in range(2):
        app.update()

    robot = Articulation(
        prim_paths_expr="/World/RM75_OmniPicker/Realman_RM75",
        name="rm75_for_capture",
    )
    robot.initialize()
    arm_joint_positions = np.radians([ARM_JOINT_POSITIONS_DEG])
    arm_joint_indices = np.arange(7)
    robot.set_joint_positions(
        arm_joint_positions,
        joint_indices=arm_joint_indices,
    )
    robot.set_joint_position_targets(
        arm_joint_positions,
        joint_indices=arm_joint_indices,
    )
    for _ in range(120):
        app.update()

    from pxr import UsdGeom

    xform_cache = UsdGeom.XformCache()
    for prim_path in (
        WRIST_CAMERA_PATH,
        "/World/RM75_OmniPicker/Realman_RM75/link7",
        (
            "/World/RM75_OmniPicker/Realman_RM75/link7/ee/"
            "ee_fb_405/flange_basic"
        ),
        "/World/RM75_OmniPicker/OmniPicker/gripper_base",
        "/World/grasp_fruits/apple",
        "/World/grasp_fruits/banana",
    ):
        prim = stage.GetPrimAtPath(prim_path)
        matrix = xform_cache.GetLocalToWorldTransform(prim)
        print(
            f"FASIM_POSE {prim_path} position={matrix.ExtractTranslation()} "
            f"rotation={matrix.ExtractRotationQuat()}",
            flush=True,
        )

    for camera, output_path in cameras:
        save_rgba(camera, output_path)

    timeline.stop()
finally:
    app.close()
