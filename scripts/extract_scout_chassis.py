#!/usr/bin/env python3
"""Extract the Scout Mini chassis from the vendor scene without editing the source USD.

The vendor file contains a warehouse, an Action Graph, and Isaac Sim 4.5 sensor
references.  This script references only the ``/scout_mini`` subroot, disables the
external RealSense/Ouster children in the composition layer, and keeps a single
PhysicsScene.  With ``--flatten`` it also writes a self-contained USD layer.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from pxr import Sdf, Usd


SENSOR_CHILDREN = (
    "camera_link/Realsense",
    "camera_link/Imu_Sensor",
    "laser_link/OS0_REV6_128_10hz___1024_resolution",
)


def build_stage(source: Path, output: Path, reference_path: str) -> Usd.Stage:
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Usd.Stage.CreateNew(str(output))
    source_stage = Usd.Stage.Open(str(source))
    if not source_stage:
        raise RuntimeError(f"cannot open source USD: {source}")

    stage.SetMetadata("metersPerUnit", source_stage.GetMetadata("metersPerUnit") or 1.0)
    stage.SetMetadata("upAxis", source_stage.GetMetadata("upAxis") or "Z")

    chassis = stage.DefinePrim("/ScoutMiniChassis", "Xform")
    chassis.GetReferences().AddReference(reference_path, "/scout_mini")
    stage.SetDefaultPrim(chassis)

    # Reference the vendor PhysicsScene only; Warehouse and vendor ActionGraph are
    # siblings of /scout_mini and therefore intentionally not composed.
    physics_scene = stage.DefinePrim("/physicsScene", "PhysicsScene")
    physics_scene.GetReferences().AddReference(reference_path, "/physicsScene")

    for child in SENSOR_CHILDREN:
        prim = stage.OverridePrim(f"/ScoutMiniChassis/{child}")
        prim.SetActive(False)

    stage.GetRootLayer().Save()
    return stage


def write_flattened(stage: Usd.Stage, output: Path) -> None:
    flattened = stage.Flatten(addSourceFileComment=False)
    # Flattening a layer with deactivated sensor children must not resurrect the
    # external references.  ``Layer.Export`` keeps the anonymous layer's USDA
    # format, so explicitly transfer it to a .usd layer when a binary output was
    # requested; this keeps the self-contained chassis near the vendor file size
    # instead of producing a 160 MB text USDA.
    if output.suffix.lower() == ".usd":
        binary = Sdf.Layer.CreateNew(str(output))
        binary.TransferContent(flattened)
        binary.Save()
    else:
        flattened.Export(str(output))


def audit(path: Path) -> None:
    stage = Usd.Stage.Open(str(path))
    if not stage:
        raise RuntimeError(f"cannot reopen output USD: {path}")
    root = stage.GetDefaultPrim()
    if not root or root.GetPath() != Sdf.Path("/ScoutMiniChassis"):
        raise RuntimeError(f"unexpected default prim: {root.GetPath() if root else None}")
    paths = {prim.GetPath().pathString for prim in stage.Traverse()}
    if "/Warehouse" in paths or "/ActionGraph" in paths:
        raise RuntimeError("environment or vendor ActionGraph leaked into chassis output")
    if any(path in paths for path in ("/ScoutMiniChassis/camera_link/Realsense",
                                      "/ScoutMiniChassis/camera_link/Imu_Sensor",
                                      "/ScoutMiniChassis/laser_link/OS0_REV6_128_10hz___1024_resolution")):
        # In a flattened layer inactive specs may remain as metadata, but they must
        # not be active on the composed stage.
        for path in SENSOR_CHILDREN:
            if stage.GetPrimAtPath(f"/ScoutMiniChassis/{path}").IsActive():
                raise RuntimeError(f"sensor child is still active: {path}")
    if not stage.GetPrimAtPath("/ScoutMiniChassis/base_link").IsValid():
        raise RuntimeError("Scout chassis base_link is missing")
    if not stage.GetPrimAtPath("/physicsScene").IsValid():
        raise RuntimeError("PhysicsScene is missing")

    rigid_bodies = sum("PhysicsRigidBodyAPI" in prim.GetAppliedSchemas() for prim in stage.Traverse())
    colliders = sum("PhysicsCollisionAPI" in prim.GetAppliedSchemas() for prim in stage.Traverse())
    print(f"output={path}")
    print(f"defaultPrim={root.GetPath()}")
    print(f"physicsScenes={sum(prim.GetTypeName() == 'PhysicsScene' for prim in stage.Traverse())}")
    print(f"rigidBodies={rigid_bodies}")
    print(f"collisionAPIs={colliders}")
    print(f"activeCameras={sum(prim.GetTypeName() == 'Camera' and prim.IsActive() for prim in stage.Traverse())}")
    print(f"activeGraphs={sum(prim.GetTypeName() == 'OmniGraph' and prim.IsActive() for prim in stage.Traverse())}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reference-path", required=True)
    parser.add_argument("--flatten", type=Path)
    args = parser.parse_args()

    stage = build_stage(args.source.resolve(), args.output.resolve(), args.reference_path)
    audit(args.output.resolve())
    if args.flatten:
        write_flattened(stage, args.flatten.resolve())
        audit(args.flatten.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
