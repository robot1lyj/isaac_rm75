#!/usr/bin/env python3
"""Build v003 with a repeatable work-ready pose and two calibrated cameras.

The supplier USDs and v002 contracts remain untouched.  This builder creates a
new composition that:

* initializes the seven RM75 joints in the agreed ``work_ready`` posture;
* repairs the GUI-authored wrist camera by putting its extrinsic on the
  ``wrist_cam`` mount and making the Camera child identity-local;
* adds a fixed scene camera; and
* authors one USD RenderProduct per camera at the requested resolutions.

Pixel composition is a separate runtime gate.  Static transforms alone never
mark either camera as accepted.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from pxr import Gf, Sdf, Usd, UsdGeom, UsdRender

from build_rm75_scout_curling_scene import RM75_FORWARD_X_DEFAULT
from build_rm75_scout_curling_scene_v002 import build_v002


ROBOT_ROOT = "/World/RM75Mount/RM75"
WRIST_PARENT_PATH = (
    f"{ROBOT_ROOT}/link7/ee/ee_fb_405/camera_stand_d405/d405"
)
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
SCENE_CAMERA_TARGET = Gf.Vec3d(0.25, 0.0, 0.40)


def _prim(stage: Usd.Stage, path: str) -> Usd.Prim:
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"missing prim required by v003: {path}")
    return prim


def _look_at_world(
    eye: Gf.Vec3d, target: Gf.Vec3d, up: Gf.Vec3d = Gf.Vec3d(0.0, 0.0, 1.0)
) -> Gf.Matrix4d:
    if (target - eye).GetLength() < 1.0e-6:
        raise ValueError("camera eye and target must differ")
    # SetLookAt returns the world-to-camera view transform.  USD cameras look
    # down local -Z with local +Y up, so its inverse is camera-to-world.
    return Gf.Matrix4d().SetLookAt(eye, target, up).GetInverse()


def _set_local_matrix(prim: Usd.Prim, matrix: Gf.Matrix4d) -> None:
    xformable = UsdGeom.Xformable(prim)
    xformable.ClearXformOpOrder()
    xformable.AddTransformOp(UsdGeom.XformOp.PrecisionDouble).Set(matrix)


def _configure_camera(
    camera: UsdGeom.Camera,
    *,
    focal_length_mm: float,
    horizontal_aperture_mm: float,
    vertical_aperture_mm: float,
) -> None:
    camera.CreateProjectionAttr().Set(UsdGeom.Tokens.perspective)
    camera.CreateFocalLengthAttr().Set(focal_length_mm)
    camera.CreateHorizontalApertureAttr().Set(horizontal_aperture_mm)
    camera.CreateVerticalApertureAttr().Set(vertical_aperture_mm)
    camera.CreateFocusDistanceAttr().Set(0.5)
    camera.CreateClippingRangeAttr().Set(Gf.Vec2f(0.01, 10.0))


def _set_work_ready(stage: Usd.Stage) -> dict[str, float]:
    for joint_name, degrees in WORK_READY_DEG.items():
        joint = _prim(stage, f"{ROBOT_ROOT}/joints/{joint_name}")
        lower = joint.GetAttribute("physics:lowerLimit").Get()
        upper = joint.GetAttribute("physics:upperLimit").Get()
        if lower is None or upper is None or not float(lower) < degrees < float(upper):
            raise RuntimeError(
                f"work_ready {joint_name}={degrees} outside ({lower}, {upper})"
            )
        joint.GetAttribute("state:angular:physics:position").Set(float(degrees))
        joint.GetAttribute("state:angular:physics:velocity").Set(0.0)
        joint.GetAttribute("drive:angular:physics:targetPosition").Set(float(degrees))
        joint.GetAttribute("drive:angular:physics:targetVelocity").Set(0.0)

    root = _prim(stage, ROBOT_ROOT)
    root.CreateAttribute(
        "userProperties:initialPoseName", Sdf.ValueTypeNames.String, custom=True
    ).Set("work_ready")
    root.CreateAttribute(
        "userProperties:initialJointNames", Sdf.ValueTypeNames.StringArray, custom=True
    ).Set(list(WORK_READY_DEG))
    radians = [math.radians(value) for value in WORK_READY_DEG.values()]
    root.CreateAttribute(
        "userProperties:initialJointPositionsRad",
        Sdf.ValueTypeNames.DoubleArray,
        custom=True,
    ).Set(radians)
    return {name: math.radians(value) for name, value in WORK_READY_DEG.items()}


def _finger_target(stage: Usd.Stage) -> Gf.Vec3d:
    cache = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(), [UsdGeom.Tokens.default_, UsdGeom.Tokens.render]
    )
    centers = []
    for name in ("narrow3_Link", "wide3_Link"):
        prim = _prim(stage, f"{ROBOT_ROOT}/OmniPicker_physics_ready/{name}")
        centers.append(cache.ComputeWorldBound(prim).ComputeAlignedRange().GetMidpoint())
    return Gf.Vec3d(0.5 * (centers[0] + centers[1]))


def _repair_wrist_camera(stage: Usd.Stage) -> dict[str, object]:
    parent = _prim(stage, WRIST_PARENT_PATH)
    parent_world = UsdGeom.Xformable(parent).ComputeLocalToWorldTransform(
        Usd.TimeCode.Default()
    )
    parent_eye = Gf.Vec3d(parent_world.ExtractTranslation())
    target = _finger_target(stage)
    forward = (target - parent_eye).GetNormalized()
    eye = parent_eye + 0.010 * forward
    desired_world = _look_at_world(eye, target)
    mount_local = desired_world * parent_world.GetInverse()

    mount = UsdGeom.Xform.Define(stage, Sdf.Path(WRIST_MOUNT_PATH))
    _set_local_matrix(mount.GetPrim(), mount_local)
    camera = UsdGeom.Camera.Define(stage, Sdf.Path(WRIST_CAMERA_PATH))
    _set_local_matrix(camera.GetPrim(), Gf.Matrix4d(1.0))
    _configure_camera(
        camera,
        focal_length_mm=11.0,
        horizontal_aperture_mm=20.955,
        vertical_aperture_mm=20.955,
    )
    return {
        "path": WRIST_CAMERA_PATH,
        "mount": WRIST_MOUNT_PATH,
        "eye": tuple(eye),
        "target": tuple(target),
        "resolution": (225, 225),
    }


def _add_scene_camera(stage: Usd.Stage) -> dict[str, object]:
    UsdGeom.Scope.Define(stage, Sdf.Path("/World/Sensors"))
    camera = UsdGeom.Camera.Define(stage, Sdf.Path(SCENE_CAMERA_PATH))
    _set_local_matrix(
        camera.GetPrim(), _look_at_world(SCENE_CAMERA_EYE, SCENE_CAMERA_TARGET)
    )
    horizontal_aperture = 20.955
    _configure_camera(
        camera,
        focal_length_mm=18.0,
        horizontal_aperture_mm=horizontal_aperture,
        vertical_aperture_mm=horizontal_aperture / (720.0 / 640.0),
    )
    return {
        "path": SCENE_CAMERA_PATH,
        "eye": tuple(SCENE_CAMERA_EYE),
        "target": tuple(SCENE_CAMERA_TARGET),
        "resolution": (720, 640),
    }


def _render_product(
    stage: Usd.Stage, path: str, camera_path: str, resolution: tuple[int, int]
) -> str:
    product = UsdRender.Product.Define(stage, Sdf.Path(path))
    product.CreateCameraRel().SetTargets([Sdf.Path(camera_path)])
    product.CreateResolutionAttr().Set(Gf.Vec2i(*resolution))
    return str(product.GetPath())


def add_v003_features(stage: Usd.Stage) -> dict[str, object]:
    work_ready = _set_work_ready(stage)
    wrist = _repair_wrist_camera(stage)
    scene = _add_scene_camera(stage)
    products = {
        "scene": _render_product(
            stage,
            SCENE_RENDER_PRODUCT_PATH,
            SCENE_CAMERA_PATH,
            scene["resolution"],
        ),
        "wrist": _render_product(
            stage,
            WRIST_RENDER_PRODUCT_PATH,
            WRIST_CAMERA_PATH,
            wrist["resolution"],
        ),
    }
    return {
        "work_ready_rad": work_ready,
        "scene_camera": scene,
        "wrist_camera": wrist,
        "render_products": products,
    }


def build_v003(
    *,
    rm75_path: Path,
    scout_path: Path,
    curling_path: Path,
    output_path: Path,
    stone_x: float,
    stone_y: float,
    stone_scale: float,
    rm75_forward_x: float = RM75_FORWARD_X_DEFAULT,
) -> dict[str, object]:
    result = build_v002(
        rm75_path=rm75_path,
        scout_path=scout_path,
        curling_path=curling_path,
        output_path=output_path,
        stone_x=stone_x,
        stone_y=stone_y,
        stone_scale=stone_scale,
        rm75_forward_x=rm75_forward_x,
    )
    stage = Usd.Stage.Open(str(output_path), load=Usd.Stage.LoadAll)
    if not stage:
        raise RuntimeError(f"cannot reopen generated v003 scene: {output_path}")
    result["v003"] = add_v003_features(stage)
    stage.GetRootLayer().Save()
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rm75", type=Path, required=True)
    parser.add_argument("--scout", type=Path, required=True)
    parser.add_argument("--curling-stone", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--stone-x", type=float, default=0.55)
    parser.add_argument("--stone-y", type=float, default=0.0)
    parser.add_argument("--stone-scale", type=float, default=1.0)
    parser.add_argument(
        "--rm75-forward-x", type=float, default=RM75_FORWARD_X_DEFAULT
    )
    args = parser.parse_args()
    if args.stone_scale <= 0.0:
        raise SystemExit("--stone-scale must be positive")
    result = build_v003(
        rm75_path=args.rm75.resolve(),
        scout_path=args.scout.resolve(),
        curling_path=args.curling_stone.resolve(),
        output_path=args.output.resolve(),
        stone_x=args.stone_x,
        stone_y=args.stone_y,
        stone_scale=args.stone_scale,
        rm75_forward_x=args.rm75_forward_x,
    )
    for key, value in result.items():
        print(f"{key}={value}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
