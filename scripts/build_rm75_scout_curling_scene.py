#!/usr/bin/env python3
"""Build the first fixed-base RM75 + Scout + curling-stone composition.

This creates a new composition layer and never edits the source USD assets.  The
Scout chassis is placed with its lowest wheel at world Z=0, all of its rigid
bodies are made kinematic for the first fixed-base phase, and the RM75 root is
attached to the Scout base with a PhysicsFixedJoint.  The curling stone keeps
its source scale; its placement parent is at Z=0 and the referenced stone is
offset just enough for its collision body's bottom to touch the ground.

Run this script with the USD/PXR shipped by ``fasim-isaac:5.1.0``.  The output
is intentionally a composition layer rather than a flatten so that each source
asset remains independently replaceable.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, UsdPhysics, UsdShade


SCOUT_DEFAULT = "/ScoutMiniChassis"
RM75_DEFAULT = "/Realman_RM75"
STONE_DEFAULT = "/CurlingStone"
RM75_FORWARD_X_DEFAULT = 0.05


def _register_physx_schema() -> object | None:
    """Register Isaac Sim's PhysxSchema when this is run inside Kit Python."""

    try:
        from pxr import PhysxSchema, Plug
    except ImportError:
        return None

    schema_root = Path(
        "/isaac-sim/extscache/omni.usd.schema.physx-107.3.26+107.3.3."
        "lx64.r.cp311.u353/plugins/PhysxSchema/resources/plugInfo.json"
    )
    if schema_root.is_file():
        Plug.Registry().RegisterPlugins(str(schema_root))
    return PhysxSchema


def _set_physics_scene(stage: Usd.Stage, path: str) -> None:
    scene = UsdPhysics.Scene.Define(stage, Sdf.Path(path))
    scene.CreateGravityDirectionAttr().Set(Gf.Vec3f(0.0, 0.0, -1.0))
    scene.CreateGravityMagnitudeAttr().Set(9.81)

    physx_schema = _register_physx_schema()
    if physx_schema is not None:
        try:
            physx_scene = physx_schema.PhysxSceneAPI.Apply(scene.GetPrim())
            physx_scene.CreateTimeStepsPerSecondAttr().Set(60)
            physx_scene.CreateEnableCCDAttr().Set(True)
            return
        except Exception:
            pass

    api_schemas = scene.GetPrim().GetMetadata("apiSchemas")
    if api_schemas is None:
        api_schemas = Sdf.TokenListOp()
    if not api_schemas.HasItem("PhysxSceneAPI"):
        if api_schemas.isExplicit:
            api_schemas.explicitItems = list(api_schemas.explicitItems) + [
                "PhysxSceneAPI"
            ]
        else:
            api_schemas.prependedItems = list(api_schemas.prependedItems) + [
                "PhysxSceneAPI"
            ]
        scene.GetPrim().SetMetadata("apiSchemas", api_schemas)
    scene.GetPrim().CreateAttribute(
        "physxScene:timeStepsPerSecond", Sdf.ValueTypeNames.UInt, custom=False
    ).Set(60)
    scene.GetPrim().CreateAttribute(
        "physxScene:enableCCD", Sdf.ValueTypeNames.Bool, custom=False
    ).Set(True)


def _world_bounds(stage: Usd.Stage, path: str) -> tuple[Gf.Vec3d, Gf.Vec3d]:
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"missing prim for bounds: {path}")
    cache = UsdGeom.BBoxCache(
        Usd.TimeCode.Default(), ["default", "render", "proxy"], useExtentsHint=True
    )
    bound = cache.ComputeWorldBound(prim).GetRange()
    return bound.GetMin(), bound.GetMax()


def _add_reference(
    stage: Usd.Stage,
    target_path: str,
    asset_path: str,
    source_prim: str,
) -> Usd.Prim:
    xform = UsdGeom.Xform.Define(stage, Sdf.Path(target_path))
    prim = xform.GetPrim()
    prim.GetReferences().AddReference(asset_path, source_prim)
    return prim


def _set_translation(prim: Usd.Prim, translation: Gf.Vec3d) -> None:
    xf = UsdGeom.Xformable(prim)
    xf.ClearXformOpOrder()
    translate = xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
    translate.Set(translation)


def _add_ground(stage: Usd.Stage, size: float = 4.0) -> None:
    half = size / 2.0
    ground = UsdGeom.Mesh.Define(stage, Sdf.Path("/World/GroundPlane"))
    ground.CreatePointsAttr().Set(
        [
            Gf.Vec3f(-half, -half, 0.0),
            Gf.Vec3f(half, -half, 0.0),
            Gf.Vec3f(half, half, 0.0),
            Gf.Vec3f(-half, half, 0.0),
        ]
    )
    ground.CreateFaceVertexCountsAttr().Set([4])
    ground.CreateFaceVertexIndicesAttr().Set([0, 1, 2, 3])
    ground.CreateExtentAttr().Set(
        [Gf.Vec3f(-half, -half, 0.0), Gf.Vec3f(half, half, 0.0)]
    )
    UsdPhysics.CollisionAPI.Apply(ground.GetPrim())

    material = UsdShade.Material.Define(stage, Sdf.Path("/World/Looks/GroundMaterial"))
    shader = UsdShade.Shader.Define(
        stage, Sdf.Path("/World/Looks/GroundMaterial/PreviewSurface")
    )
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(
        Gf.Vec3f(0.16, 0.18, 0.20)
    )
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.75)
    material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    UsdShade.MaterialBindingAPI(ground.GetPrim()).Bind(material)


def _add_lighting(stage: Usd.Stage) -> None:
    lighting = UsdGeom.Xform.Define(stage, Sdf.Path("/World/Lighting"))
    dome = UsdLux.DomeLight.Define(stage, lighting.GetPath().AppendChild("DomeLight"))
    dome.CreateIntensityAttr(600.0)
    # Neutral blue-grey environment: visible background, but not a baked HDRI.
    dome.CreateColorAttr(Gf.Vec3f(0.12, 0.14, 0.18))

    distant = UsdLux.DistantLight.Define(
        stage, lighting.GetPath().AppendChild("DistantLight")
    )
    distant.CreateIntensityAttr(1200.0)
    distant.CreateColorAttr(Gf.Vec3f(1.0, 0.96, 0.90))
    xf = UsdGeom.Xformable(distant.GetPrim())
    rotate = xf.AddRotateXYZOp(UsdGeom.XformOp.PrecisionFloat)
    rotate.Set(Gf.Vec3f(28.0, -32.0, -25.0))


def _deactivate_nested_scenes(stage: Usd.Stage) -> None:
    for path in (
        "/World/ScoutMiniMount/ScoutMini/physicsScene",
        "/World/RM75Mount/RM75/physicsScene",
    ):
        prim = stage.OverridePrim(Sdf.Path(path))
        if prim and prim.IsValid():
            prim.SetActive(False)


def _freeze_scout(stage: Usd.Stage, source_stage: Usd.Stage) -> None:
    source_root = source_stage.GetDefaultPrim()
    if not source_root or source_root.GetPath() != Sdf.Path(SCOUT_DEFAULT):
        raise RuntimeError(f"unexpected Scout default prim: {source_root.GetPath() if source_root else None}")

    for source_prim in source_stage.Traverse():
        if "PhysicsRigidBodyAPI" not in source_prim.GetAppliedSchemas():
            continue
        relative = str(source_prim.GetPath())[len(SCOUT_DEFAULT) :]
        target = stage.OverridePrim(
            Sdf.Path("/World/ScoutMiniMount/ScoutMini" + relative)
        )
        attr = target.GetAttribute("physics:kinematicEnabled")
        if not attr:
            attr = target.CreateAttribute(
                "physics:kinematicEnabled", Sdf.ValueTypeNames.Bool, custom=False
            )
        attr.Set(True)


def _add_fixed_mount(stage: Usd.Stage) -> None:
    body0_path = Sdf.Path("/World/ScoutMiniMount/ScoutMini/base_link")
    body1_path = Sdf.Path("/World/RM75Mount/RM75/base_link")
    joint = UsdPhysics.FixedJoint.Define(
        stage, Sdf.Path("/World/RM75ScoutFixedJoint")
    )
    joint.CreateBody0Rel().SetTargets([body0_path])
    joint.CreateBody1Rel().SetTargets([body1_path])
    # Preserve the already-authored assembly offset when PhysX starts.  A
    # zero/zero joint anchor would try to coincide the two body frames and can
    # pull the arm back into the Scout, hiding the requested +X mount offset.
    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
    body0_world = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(body0_path))
    body1_world = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(body1_path))
    body0_position = body0_world.ExtractTranslation()
    body1_position = body1_world.ExtractTranslation()
    anchor_in_body0 = body1_position - body0_position
    joint.CreateLocalPos0Attr().Set(Gf.Vec3f(anchor_in_body0))
    joint.CreateLocalPos1Attr().Set(Gf.Vec3f(0.0, 0.0, 0.0))
    joint.CreateCollisionEnabledAttr().Set(False)


def build_scene(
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
    for path in (rm75_path, scout_path, curling_path):
        if not path.is_file():
            raise FileNotFoundError(path)
    if output_path.resolve() in {p.resolve() for p in (rm75_path, scout_path, curling_path)}:
        raise ValueError("output must be separate from all input assets")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    scout_source = Usd.Stage.Open(str(scout_path), load=Usd.Stage.LoadAll)
    rm_source = Usd.Stage.Open(str(rm75_path), load=Usd.Stage.LoadAll)
    stone_source = Usd.Stage.Open(str(curling_path), load=Usd.Stage.LoadAll)
    if not scout_source or not rm_source or not stone_source:
        raise RuntimeError("failed to open one or more source USDs")

    scout_min, _ = _world_bounds(scout_source, SCOUT_DEFAULT)
    scout_base_min, scout_base_max = _world_bounds(
        scout_source, f"{SCOUT_DEFAULT}/base_link"
    )
    rm_base_min, _ = _world_bounds(rm_source, f"{RM75_DEFAULT}/base_link")
    stone_min, _ = _world_bounds(stone_source, STONE_DEFAULT)

    scout_ground_offset = -float(scout_min[2])
    scout_base_top = float(scout_base_max[2]) + scout_ground_offset
    rm_mount_z = scout_base_top - float(rm_base_min[2])
    stone_ground_offset = -float(stone_min[2]) * stone_scale

    stage = Usd.Stage.CreateNew(str(output_path))
    stage.SetMetadata("metersPerUnit", 1.0)
    stage.SetMetadata("upAxis", "Z")
    stage.SetMetadata("timeCodesPerSecond", 60.0)
    stage.SetMetadata("framesPerSecond", 60.0)
    world = UsdGeom.Xform.Define(stage, Sdf.Path("/World"))
    stage.SetDefaultPrim(world.GetPrim())

    def rel(asset: Path) -> str:
        return os.path.relpath(asset, output_path.parent)

    scout_mount = UsdGeom.Xform.Define(
        stage, Sdf.Path("/World/ScoutMiniMount")
    )
    _set_translation(scout_mount.GetPrim(), Gf.Vec3d(0.0, 0.0, scout_ground_offset))
    _add_reference(
        stage,
        "/World/ScoutMiniMount/ScoutMini",
        rel(scout_path),
        SCOUT_DEFAULT,
    )
    rm_mount = UsdGeom.Xform.Define(stage, Sdf.Path("/World/RM75Mount"))
    _set_translation(
        rm_mount.GetPrim(), Gf.Vec3d(rm75_forward_x, 0.0, rm_mount_z)
    )
    _add_reference(stage, "/World/RM75Mount/RM75", rel(rm75_path), RM75_DEFAULT)

    placement = UsdGeom.Xform.Define(
        stage, Sdf.Path("/World/CurlingStonePlacement")
    )
    placement_xf = UsdGeom.Xformable(placement.GetPrim())
    placement_xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
        Gf.Vec3d(stone_x, stone_y, 0.0)
    )
    stone = UsdGeom.Xform.Define(
        stage, Sdf.Path("/World/CurlingStonePlacement/Stone")
    )
    stone.GetPrim().GetReferences().AddReference(rel(curling_path), STONE_DEFAULT)
    stone_xf = UsdGeom.Xformable(stone.GetPrim())
    stone_xf.ClearXformOpOrder()
    stone_translate = stone_xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
    stone_translate.Set(Gf.Vec3d(0.0, 0.0, stone_ground_offset))
    stone_scale_op = stone_xf.AddScaleOp(UsdGeom.XformOp.PrecisionDouble)
    stone_scale_op.Set(Gf.Vec3d(stone_scale, stone_scale, stone_scale))
    stone_xf.SetXformOpOrder([stone_translate, stone_scale_op])

    _add_ground(stage)
    _add_lighting(stage)
    _set_physics_scene(stage, "/World/physicsScene")
    _deactivate_nested_scenes(stage)
    _freeze_scout(stage, scout_source)
    _add_fixed_mount(stage)

    stage.GetRootLayer().Save()
    return {
        "scout_ground_offset": scout_ground_offset,
        "scout_base_top": scout_base_top,
        "rm_mount_z": rm_mount_z,
        "rm75_forward_x": rm75_forward_x,
        "stone_ground_offset": stone_ground_offset,
        "stone_scale": stone_scale,
        "output": str(output_path),
    }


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
        "--rm75-forward-x",
        type=float,
        default=RM75_FORWARD_X_DEFAULT,
        help="RM75 mount translation along world +X in metres",
    )
    args = parser.parse_args()
    if args.stone_scale <= 0.0:
        raise SystemExit("--stone-scale must be positive")
    result = build_scene(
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
