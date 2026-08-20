#!/usr/bin/env python3
"""Static USD audit for the fixed-base RM75/Scout/curling composition."""

from __future__ import annotations

import argparse
from pathlib import Path

from pxr import Usd, UsdGeom


REQUIRED = (
    "/World",
    "/World/ScoutMiniMount/ScoutMini",
    "/World/ScoutMiniMount/ScoutMini/base_link",
    "/World/RM75Mount/RM75",
    "/World/RM75Mount/RM75/base_link",
    "/World/CurlingStonePlacement",
    "/World/CurlingStonePlacement/Stone",
    "/World/GroundPlane",
    "/World/Lighting/DomeLight",
    "/World/Lighting/DistantLight",
    "/World/physicsScene",
    "/World/RM75ScoutFixedJoint",
)


def _bounds(stage: Usd.Stage, path: str):
    cache = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(), ["default", "render", "proxy"], useExtentsHint=True
    )
    return cache.ComputeWorldBound(stage.GetPrimAtPath(path)).GetRange()


def validate(path: Path) -> None:
    stage = Usd.Stage.Open(str(path), load=Usd.Stage.LoadAll)
    if not stage:
        raise RuntimeError(f"cannot open {path}")
    missing = [p for p in REQUIRED if not stage.GetPrimAtPath(p).IsValid()]
    if missing:
        raise RuntimeError(f"missing required prims: {missing}")

    scenes = [
        prim.GetPath().pathString
        for prim in stage.Traverse()
        if prim.GetTypeName() == "PhysicsScene"
    ]
    if scenes != ["/World/physicsScene"]:
        raise RuntimeError(f"active PhysicsScene set is {scenes}")
    nested_scenes = (
        "/World/ScoutMiniMount/ScoutMini/physicsScene",
        "/World/RM75Mount/RM75/physicsScene",
    )
    if any(stage.GetPrimAtPath(p).IsActive() for p in nested_scenes):
        raise RuntimeError("a referenced PhysicsScene is still active")

    joint = stage.GetPrimAtPath("/World/RM75ScoutFixedJoint")
    body0 = [str(path) for path in joint.GetRelationship("physics:body0").GetTargets()]
    body1 = [str(path) for path in joint.GetRelationship("physics:body1").GetTargets()]
    if body0 != ["/World/ScoutMiniMount/ScoutMini/base_link"] or body1 != [
        "/World/RM75Mount/RM75/base_link"
    ]:
        raise RuntimeError(f"unexpected mount joint targets: {body0}, {body1}")

    scout_kinematic = []
    for prim in stage.Traverse():
        path_string = prim.GetPath().pathString
        if not path_string.startswith("/World/ScoutMiniMount/ScoutMini"):
            continue
        if "PhysicsRigidBodyAPI" in prim.GetAppliedSchemas():
            scout_kinematic.append(
                (path_string, prim.GetAttribute("physics:kinematicEnabled").Get())
            )
    if not scout_kinematic or not all(value for _, value in scout_kinematic):
        raise RuntimeError(f"Scout is not fully fixed: {scout_kinematic}")

    scout = _bounds(stage, "/World/ScoutMiniMount/ScoutMini")
    base = _bounds(stage, "/World/ScoutMiniMount/ScoutMini/base_link")
    rm_base = _bounds(stage, "/World/RM75Mount/RM75/base_link")
    stone = _bounds(stage, "/World/CurlingStonePlacement/Stone")
    if abs(float(scout.GetMin()[2])) > 1e-5:
        raise RuntimeError(f"Scout lowest point is not at Z=0: {scout.GetMin()[2]}")
    if abs(float(stone.GetMin()[2])) > 1e-5:
        raise RuntimeError(f"curling stone lowest point is not at Z=0: {stone.GetMin()[2]}")
    if abs(float(base.GetMax()[2]) - float(rm_base.GetMin()[2])) > 1e-5:
        raise RuntimeError(
            f"RM75 is not seated on Scout: Scout base top={base.GetMax()[2]}, "
            f"RM75 base bottom={rm_base.GetMin()[2]}"
        )

    print(f"SCENE_OK path={path}")
    print(f"ACTIVE_PHYSICS_SCENES {scenes}")
    print(f"SCOUT_BOUNDS min={scout.GetMin()} max={scout.GetMax()}")
    print(f"SCOUT_BASE_BOUNDS min={base.GetMin()} max={base.GetMax()}")
    print(f"RM75_BASE_BOUNDS min={rm_base.GetMin()} max={rm_base.GetMax()}")
    print(f"STONE_BOUNDS min={stone.GetMin()} max={stone.GetMax()}")
    print(f"SCOUT_KINEMATIC count={len(scout_kinematic)}")
    print(f"MOUNT_JOINT body0={body0} body1={body1}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("scene", type=Path)
    args = parser.parse_args()
    validate(args.scene.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
