#!/usr/bin/env python3
"""Build the fixed-base RM75/OmniPicker curling scene with contact and ROS 2.

The v001 composition intentionally kept the referenced source layers untouched,
but it did not carry the RM75 asset's sibling ``/Graph`` prim into the new
world.  This v002 builder keeps the same placements and adds a small, explicit
composition layer for:

* two primitive colliders matching the curling-stone handle;
* a dedicated handle contact material, while preserving the low-friction ice
  material on the stone body;
* a physics-purpose finger material on the four moving finger links; and
* separate ROS 2 joint-state graphs for the arm and OmniPicker articulation.

Run inside the Isaac Sim 5.1.0 container, using the repository's PXR Python.
No input USD is modified and the result remains a replaceable composition.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

from build_rm75_scout_curling_scene import RM75_FORWARD_X_DEFAULT, build_scene


ARM_ROOT = "/World/RM75Mount/RM75/root_joint"
# The assembly layer disables the source gripper root_joint and connects its
# links to the RM75 articulation.  PhysX therefore exposes one 15-DOF
# articulation, not a second nested gripper articulation.
GRIPPER_ROOT = ARM_ROOT
GRAPH_SOURCE = "/Graph"
GRIPPER_GRAPH_PATH = "/GraphGripper"


def _physics_material(
    stage: Usd.Stage,
    path: str,
    *,
    static_friction: float,
    dynamic_friction: float,
    restitution: float,
    role: str,
) -> UsdShade.Material:
    material = UsdShade.Material.Define(stage, Sdf.Path(path))
    api = UsdPhysics.MaterialAPI.Apply(material.GetPrim())
    api.CreateStaticFrictionAttr().Set(static_friction)
    api.CreateDynamicFrictionAttr().Set(dynamic_friction)
    api.CreateRestitutionAttr().Set(restitution)
    material.GetPrim().CreateAttribute(
        "userProperties:contactRole", Sdf.ValueTypeNames.String, custom=True
    ).Set(role)
    return material


def _bind_physics_material(prim: Usd.Prim, material: UsdShade.Material) -> None:
    # The explicit physics purpose prevents a render material from being
    # confused with a PhysX contact material.
    UsdShade.MaterialBindingAPI(prim).Bind(material, materialPurpose="physics")


def _add_handle_colliders(stage: Usd.Stage) -> dict[str, object]:
    collisions = UsdGeom.Scope.Define(
        stage, Sdf.Path("/World/CurlingStonePlacement/Stone/Collisions")
    )
    # The source HandleBar is a capsule on X with this exact local transform.
    bar = UsdGeom.Capsule.Define(
        stage, collisions.GetPath().AppendChild("HandleBar")
    )
    bar.CreateAxisAttr().Set("X")
    bar.CreateRadiusAttr().Set(0.014)
    bar.CreateHeightAttr().Set(0.112)
    bar_xf = UsdGeom.Xformable(bar.GetPrim())
    bar_xf.ClearXformOpOrder()
    bar_xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
        Gf.Vec3d(0.028, 0.0, 0.123)
    )
    UsdPhysics.CollisionAPI.Apply(bar.GetPrim())

    # The source HandleHub has two translate ops whose net translation is
    # (-0.028, 0, 0.096).  Keeping the hub collidable prevents a finger from
    # passing through the handle's mounting point.
    hub = UsdGeom.Cylinder.Define(
        stage, collisions.GetPath().AppendChild("HandleHub")
    )
    hub.CreateAxisAttr().Set("Z")
    hub.CreateRadiusAttr().Set(0.016)
    hub.CreateHeightAttr().Set(0.05)
    hub_xf = UsdGeom.Xformable(hub.GetPrim())
    hub_xf.ClearXformOpOrder()
    hub_xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
        Gf.Vec3d(-0.028, 0.0, 0.096)
    )
    UsdPhysics.CollisionAPI.Apply(hub.GetPrim())

    material = _physics_material(
        stage,
        "/World/CurlingStonePlacement/Stone/Physics/HandleContact",
        static_friction=0.60,
        dynamic_friction=0.45,
        restitution=0.0,
        role="curling_handle_to_gripper_contact",
    )
    _bind_physics_material(bar.GetPrim(), material)
    _bind_physics_material(hub.GetPrim(), material)
    return {
        "bar": str(bar.GetPath()),
        "hub": str(hub.GetPath()),
        "material": str(material.GetPath()),
    }


def _add_finger_material(stage: Usd.Stage) -> dict[str, object]:
    material = _physics_material(
        stage,
        "/World/RM75Mount/RM75/OmniPickerFingerContact",
        static_friction=0.80,
        dynamic_friction=0.60,
        restitution=0.0,
        role="omnipicker_finger_contact",
    )
    links = (
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/narrow2_Link",
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/narrow3_Link",
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/wide2_Link",
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/wide3_Link",
    )
    for path in links:
        prim = stage.GetPrimAtPath(path)
        if not prim or not prim.IsValid():
            raise RuntimeError(f"missing OmniPicker finger link: {path}")
        _bind_physics_material(prim, material)
    return {"material": str(material.GetPath()), "links": links}


def _reference_graph(
    stage: Usd.Stage,
    *,
    graph_path: str,
    rm75_path: Path,
    target_root: str,
    state_topic: str,
    command_topic: str,
    disable_clock_and_service: bool,
) -> dict[str, object]:
    # The source ``/Graph`` is an untyped container with an ``OmniGraph``
    # child.  Preserve that shape; making the container itself an
    # ``OmniGraph`` prevents Kit from evaluating the referenced graph.
    graph = stage.DefinePrim(Sdf.Path(graph_path))
    graph.GetReferences().AddReference(str(rm75_path), GRAPH_SOURCE)
    node_root = f"{graph_path}/ROS_JointStates"

    # The source graph was authored at absolute path ``/Graph``.  A USD
    # reference relocates the prims but does not rewrite absolute connection
    # paths, so repair every internal connection before overriding its target
    # articulation and topic names.
    source_prefix = Sdf.Path(GRAPH_SOURCE)
    destination_prefix = Sdf.Path(graph_path)
    for prim in Usd.PrimRange(graph):
        for attr in prim.GetAttributes():
            connections = attr.GetConnections()
            if connections:
                attr.SetConnections(
                    [
                        connection.ReplacePrefix(
                            source_prefix, destination_prefix
                        )
                        for connection in connections
                    ]
                )
        for relationship in prim.GetRelationships():
            targets = relationship.GetTargets()
            if targets:
                relationship.SetTargets(
                    [
                        target.ReplacePrefix(
                            source_prefix, destination_prefix
                        )
                        for target in targets
                    ]
                )
    publisher = stage.OverridePrim(
        Sdf.Path(f"{node_root}/PublisherJointState")
    )
    subscriber = stage.OverridePrim(
        Sdf.Path(f"{node_root}/SubscriberJointState")
    )
    controller = stage.OverridePrim(
        Sdf.Path(f"{node_root}/ArticulationController")
    )
    publisher.GetRelationship("inputs:targetPrim").SetTargets(
        [Sdf.Path(target_root)]
    )
    controller.GetRelationship("inputs:targetPrim").SetTargets(
        [Sdf.Path(target_root)]
    )
    publisher.GetAttribute("inputs:topicName").Set(state_topic)
    subscriber.GetAttribute("inputs:topicName").Set(command_topic)
    # The source RM75 graph uses the example namespace ``isaac``.  Export the
    # project interface at the explicit root topics instead of silently
    # producing /isaac/<topic> names.
    for name in (
        "PublisherJointState",
        "SubscriberJointState",
        "ros2_publish_clock",
        "ros2_service_prim",
    ):
        node = stage.OverridePrim(Sdf.Path(f"{node_root}/{name}"))
        node.GetAttribute("inputs:nodeNamespace").Set("")
    if disable_clock_and_service:
        for name in ("ros2_publish_clock", "ros2_service_prim"):
            prim = stage.OverridePrim(Sdf.Path(f"{node_root}/{name}"))
            prim.SetActive(False)
    return {
        "graph": graph_path,
        "state_topic": state_topic,
        "command_topic": command_topic,
        "target_root": target_root,
    }


def _add_ros2_graphs(stage: Usd.Stage, rm75_path: Path) -> dict[str, object]:
    arm = _reference_graph(
        stage,
        graph_path="/Graph",
        rm75_path=rm75_path,
        target_root=ARM_ROOT,
        state_topic="/joint_states",
        command_topic="/joint_command",
        disable_clock_and_service=False,
    )
    gripper = _reference_graph(
        stage,
        graph_path=GRIPPER_GRAPH_PATH,
        rm75_path=rm75_path,
        target_root=GRIPPER_ROOT,
        state_topic="/gripper/joint_states",
        command_topic="/gripper/joint_command",
        disable_clock_and_service=True,
    )
    return {"arm": arm, "gripper": gripper}


def add_v002_features(stage: Usd.Stage, rm75_path: Path) -> dict[str, object]:
    handle = _add_handle_colliders(stage)
    fingers = _add_finger_material(stage)
    ros2 = _add_ros2_graphs(stage, rm75_path)
    return {"handle": handle, "fingers": fingers, "ros2": ros2}


def build_v002(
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
    result = build_scene(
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
        raise RuntimeError(f"cannot reopen generated scene: {output_path}")
    # Keep the graph reference relocatable.  Absolute paths would only work in
    # the build container's /workspace mount and would break when the USD is
    # opened from the server or from the local checkout.
    graph_rm75_path = Path(
        os.path.relpath(rm75_path, start=output_path.parent)
    )
    result["features"] = add_v002_features(stage, graph_rm75_path)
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
        "--rm75-forward-x",
        type=float,
        default=RM75_FORWARD_X_DEFAULT,
        help="RM75 mount translation along world +X in metres",
    )
    args = parser.parse_args()
    if args.stone_scale <= 0.0:
        raise SystemExit("--stone-scale must be positive")
    values = build_v002(
        rm75_path=args.rm75.resolve(),
        scout_path=args.scout.resolve(),
        curling_path=args.curling_stone.resolve(),
        output_path=args.output.resolve(),
        stone_x=args.stone_x,
        stone_y=args.stone_y,
        stone_scale=args.stone_scale,
        rm75_forward_x=args.rm75_forward_x,
    )
    for key, value in values.items():
        print(f"{key}={value}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
