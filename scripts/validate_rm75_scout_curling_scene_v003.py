#!/usr/bin/env python3
"""Static contract gate for v003 work-ready pose and dual cameras."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

_SIMULATION_APP = None
try:
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdRender
except ModuleNotFoundError:
    # Isaac Sim 5.1 exposes pxr only after Kit starts.  This keeps the
    # validator directly runnable through /isaac-sim/python.sh while still
    # allowing reuse from an already initialized application.
    from isaacsim import SimulationApp

    _SIMULATION_APP = SimulationApp({"headless": True})
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdRender

ROBOT_ROOT = "/World/RM75Mount/RM75"
WRIST_PARENT_PATH = f"{ROBOT_ROOT}/link7/ee/ee_fb_405/camera_stand_d405/d405"
WRIST_MOUNT_PATH = f"{WRIST_PARENT_PATH}/wrist_cam"
WRIST_CAMERA_PATH = f"{WRIST_MOUNT_PATH}/wrist_camera"
SCENE_CAMERA_PATH = "/World/Sensors/scene_camera"
SCENE_RENDER_PRODUCT_PATH = "/Render/Products/scene_camera_rgb"
WRIST_RENDER_PRODUCT_PATH = "/Render/Products/wrist_camera_rgb"
WORK_READY_DEG = {
    "joint1": -3.0,
    "joint2": 20.0,
    "joint3": 10.0,
    "joint4": 50.0,
    "joint5": -10.0,
    "joint6": 80.0,
    "joint7": 0.0,
}
SCENE_CAMERA_EYE = Gf.Vec3d(1.35, -1.35, 1.20)


def _prim(stage: Usd.Stage, path: str) -> Usd.Prim:
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"missing v003 prim: {path}")
    return prim


def _near(actual: float, expected: float, label: str, tol: float = 1.0e-5) -> None:
    if abs(actual - expected) > tol:
        raise RuntimeError(f"{label}={actual}, expected {expected}")


def _check_product(
    stage: Usd.Stage,
    product_path: str,
    camera_path: str,
    resolution: tuple[int, int],
) -> None:
    product = UsdRender.Product(_prim(stage, product_path))
    if product.GetCameraRel().GetTargets() != [Sdf.Path(camera_path)]:
        raise RuntimeError(f"{product_path} targets wrong camera")
    value = product.GetResolutionAttr().Get()
    if tuple(value) != resolution:
        raise RuntimeError(
            f"{product_path} resolution={tuple(value)}, expected {resolution}"
        )


def validate(path: Path) -> None:
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from validate_rm75_scout_curling_scene_v002 import validate as validate_v002

    validate_v002(path)
    stage = Usd.Stage.Open(str(path), load=Usd.Stage.LoadAll)
    if not stage:
        raise RuntimeError(f"cannot open v003 scene: {path}")

    root = _prim(stage, ROBOT_ROOT)
    if root.GetAttribute("userProperties:initialPoseName").Get() != "work_ready":
        raise RuntimeError("v003 initial pose is not work_ready")
    names = list(root.GetAttribute("userProperties:initialJointNames").Get())
    radians = list(
        root.GetAttribute("userProperties:initialJointPositionsRad").Get()
    )
    if names != list(WORK_READY_DEG) or len(radians) != 7:
        raise RuntimeError("v003 work_ready metadata mismatch")
    for index, (joint_name, degrees) in enumerate(WORK_READY_DEG.items()):
        joint = _prim(stage, f"{ROBOT_ROOT}/joints/{joint_name}")
        _near(
            float(joint.GetAttribute("state:angular:physics:position").Get()),
            degrees,
            f"{joint_name} initial position",
        )
        _near(
            float(joint.GetAttribute("drive:angular:physics:targetPosition").Get()),
            degrees,
            f"{joint_name} drive target",
        )
        _near(radians[index], math.radians(degrees), f"{joint_name} radians")

    cameras = [prim for prim in stage.Traverse() if prim.IsA(UsdGeom.Camera)]
    camera_paths = {str(prim.GetPath()) for prim in cameras}
    expected_cameras = {SCENE_CAMERA_PATH, WRIST_CAMERA_PATH}
    if camera_paths != expected_cameras:
        raise RuntimeError(
            f"v003 cameras={sorted(camera_paths)}, expected={sorted(expected_cameras)}"
        )

    wrist = _prim(stage, WRIST_CAMERA_PATH)
    wrist_local = UsdGeom.Xformable(wrist).GetLocalTransformation()
    if not Gf.IsClose(wrist_local, Gf.Matrix4d(1.0), 1.0e-9):
        raise RuntimeError("wrist Camera child must be identity-local")
    parent_world = UsdGeom.Xformable(_prim(stage, WRIST_PARENT_PATH)).ComputeLocalToWorldTransform(
        Usd.TimeCode.Default()
    )
    mount_world = UsdGeom.Xformable(_prim(stage, WRIST_MOUNT_PATH)).ComputeLocalToWorldTransform(
        Usd.TimeCode.Default()
    )
    mount_distance = (
        mount_world.ExtractTranslation() - parent_world.ExtractTranslation()
    ).GetLength()
    if not 0.005 <= mount_distance <= 0.03:
        raise RuntimeError(f"wrist optical offset={mount_distance}m is implausible")
    wrist_world = UsdGeom.Xformable(wrist).ComputeLocalToWorldTransform(
        Usd.TimeCode.Default()
    )
    if wrist_world.ExtractTranslation().GetLength() > 5.0:
        raise RuntimeError("wrist camera is still outside the scene")

    scene_world = UsdGeom.Xformable(_prim(stage, SCENE_CAMERA_PATH)).ComputeLocalToWorldTransform(
        Usd.TimeCode.Default()
    )
    if not Gf.IsClose(scene_world.ExtractTranslation(), SCENE_CAMERA_EYE, 1.0e-6):
        raise RuntimeError("scene camera eye does not match the frozen v003 contract")

    _check_product(
        stage,
        SCENE_RENDER_PRODUCT_PATH,
        SCENE_CAMERA_PATH,
        (720, 640),
    )
    _check_product(
        stage,
        WRIST_RENDER_PRODUCT_PATH,
        WRIST_CAMERA_PATH,
        (225, 225),
    )
    print(f"V003_SCENE_OK path={path}")
    print(f"V003_WORK_READY_DEG {WORK_READY_DEG}")
    print(
        "V003_CAMERAS "
        f"scene={SCENE_CAMERA_PATH}:720x640 "
        f"wrist={WRIST_CAMERA_PATH}:225x225 wrist_offset_m={mount_distance:.6f}"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("scene", type=Path)
    args = parser.parse_args()
    validate(args.scene.resolve())
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        if _SIMULATION_APP is not None:
            _SIMULATION_APP.close()
