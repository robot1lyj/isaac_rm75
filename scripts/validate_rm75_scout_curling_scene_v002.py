#!/usr/bin/env python3
"""Static audit for the v002 fixed-base RM75/OmniPicker curling scene.

This validator intentionally checks the authored USD contracts that are easy to
lose when a source asset is referenced: handle colliders/materials, finger
contact material, the single assembled articulation, and both ROS 2 graphs.
It complements (rather than replaces) the live ROS 2 smoke test.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pxr import Sdf, Usd, UsdPhysics, UsdShade


ARM_ROOT = "/World/RM75Mount/RM75/root_joint"
HANDLE_MATERIAL = "/World/CurlingStonePlacement/Stone/Physics/HandleContact"
FINGER_MATERIAL = "/World/RM75Mount/RM75/OmniPickerFingerContact"
GRIPPER_SOURCE_ROOT = "/World/RM75Mount/RM75/OmniPicker_physics_ready/root_joint"


def _prim(stage: Usd.Stage, path: str) -> Usd.Prim:
    prim = stage.GetPrimAtPath(path)
    if not prim or not prim.IsValid():
        raise RuntimeError(f"missing or invalid prim: {path}")
    return prim


def _scalar(stage: Usd.Stage, path: str, attr: str, expected: float) -> None:
    value = _prim(stage, path).GetAttribute(attr).Get()
    if value is None or abs(float(value) - expected) > 1e-6:
        raise RuntimeError(f"{path} {attr}={value!r}, expected {expected}")


def _material_binding(stage: Usd.Stage, prim_path: str, material_path: str) -> None:
    prim = _prim(stage, prim_path)
    targets = prim.GetRelationship("material:binding:physics").GetTargets()
    if targets != [Sdf.Path(material_path)]:
        # MaterialBindingAPI can resolve an inherited/direct binding even when
        # the relationship was authored by a referenced layer.
        resolved = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial(
            "physics"
        )[0]
        resolved_path = resolved.GetPath() if resolved else Sdf.Path()
        if resolved_path != Sdf.Path(material_path):
            raise RuntimeError(
                f"{prim_path} physics material={targets or resolved_path}, "
                f"expected {material_path}"
            )


def _check_material(
    stage: Usd.Stage,
    path: str,
    *,
    static_friction: float,
    dynamic_friction: float,
    restitution: float,
) -> None:
    prim = _prim(stage, path)
    if "PhysicsMaterialAPI" not in prim.GetAppliedSchemas():
        raise RuntimeError(f"{path} has no PhysicsMaterialAPI")
    _scalar(stage, path, "physics:staticFriction", static_friction)
    _scalar(stage, path, "physics:dynamicFriction", dynamic_friction)
    _scalar(stage, path, "physics:restitution", restitution)


def _check_graph(
    stage: Usd.Stage,
    graph_path: str,
    *,
    state_topic: str,
    command_topic: str,
    clock_active: bool,
) -> None:
    node_root = f"{graph_path}/ROS_JointStates"
    required = (
        graph_path,
        node_root,
        f"{node_root}/PublisherJointState",
        f"{node_root}/SubscriberJointState",
        f"{node_root}/ArticulationController",
        f"{node_root}/OnPlaybackTick",
        f"{node_root}/Context",
        f"{node_root}/ReadSimTime",
        f"{node_root}/ros2_publish_clock",
        f"{node_root}/ros2_service_prim",
    )
    for path in required:
        _prim(stage, path)

    publisher = _prim(stage, f"{node_root}/PublisherJointState")
    subscriber = _prim(stage, f"{node_root}/SubscriberJointState")
    controller = _prim(stage, f"{node_root}/ArticulationController")
    # The publisher and articulation controller target the assembled root.
    # The ROS 2 subscriber is a message source and intentionally has no
    # targetPrim relationship.
    for node in (publisher, controller):
        targets = node.GetRelationship("inputs:targetPrim").GetTargets()
        if targets != [Sdf.Path(ARM_ROOT)]:
            raise RuntimeError(
                f"{node.GetPath()} targetPrim={targets}, expected {ARM_ROOT}"
            )
    if publisher.GetAttribute("inputs:topicName").Get() != state_topic:
        raise RuntimeError(f"{publisher.GetPath()} has the wrong state topic")
    if subscriber.GetAttribute("inputs:topicName").Get() != command_topic:
        raise RuntimeError(f"{subscriber.GetPath()} has the wrong command topic")
    for name in (
        "PublisherJointState",
        "SubscriberJointState",
        "ros2_publish_clock",
        "ros2_service_prim",
    ):
        namespace = _prim(stage, f"{node_root}/{name}").GetAttribute(
            "inputs:nodeNamespace"
        ).Get()
        if namespace != "":
            raise RuntimeError(
                f"{graph_path}/{name} nodeNamespace={namespace!r}, expected root"
            )
    for prim in Usd.PrimRange(_prim(stage, node_root)):
        for attr in prim.GetAttributes():
            for connection in attr.GetConnections():
                if connection.pathString.startswith("/Graph/") and not connection.pathString.startswith(
                    f"{graph_path}/"
                ):
                    raise RuntimeError(
                        f"stale absolute graph connection: {prim.GetPath()} "
                        f"->{connection}"
                    )
    clock = _prim(stage, f"{node_root}/ros2_publish_clock")
    service = _prim(stage, f"{node_root}/ros2_service_prim")
    if clock.IsActive() != clock_active or service.IsActive() != clock_active:
        raise RuntimeError(
            f"{graph_path} clock/service active state is "
            f"{clock.IsActive()}/{service.IsActive()}, expected {clock_active}"
        )


def validate(path: Path) -> None:
    # Import the v001 checks without duplicating placement/ground invariants.
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from validate_rm75_scout_curling_scene import validate as validate_core

    validate_core(path)
    stage = Usd.Stage.Open(str(path), load=Usd.Stage.LoadAll)
    if not stage:
        raise RuntimeError(f"cannot open {path}")

    bar = _prim(
        stage, "/World/CurlingStonePlacement/Stone/Collisions/HandleBar"
    )
    hub = _prim(
        stage, "/World/CurlingStonePlacement/Stone/Collisions/HandleHub"
    )
    for collider in (bar, hub):
        if "PhysicsCollisionAPI" not in collider.GetAppliedSchemas():
            raise RuntimeError(f"{collider.GetPath()} has no PhysicsCollisionAPI")
    if bar.GetTypeName() != "Capsule" or hub.GetTypeName() != "Cylinder":
        raise RuntimeError(
            f"unexpected handle collider types: {bar.GetTypeName()}, {hub.GetTypeName()}"
        )
    _material_binding(stage, str(bar.GetPath()), HANDLE_MATERIAL)
    _material_binding(stage, str(hub.GetPath()), HANDLE_MATERIAL)
    _check_material(
        stage,
        HANDLE_MATERIAL,
        static_friction=0.60,
        dynamic_friction=0.45,
        restitution=0.0,
    )

    finger_paths = (
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/narrow2_Link",
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/narrow3_Link",
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/wide2_Link",
        "/World/RM75Mount/RM75/OmniPicker_physics_ready/wide3_Link",
    )
    for path_string in finger_paths:
        _material_binding(stage, path_string, FINGER_MATERIAL)
    _check_material(
        stage,
        FINGER_MATERIAL,
        static_friction=0.80,
        dynamic_friction=0.60,
        restitution=0.0,
    )

    root = _prim(stage, ARM_ROOT)
    if "PhysicsArticulationRootAPI" not in root.GetAppliedSchemas():
        raise RuntimeError(f"assembled articulation root missing: {ARM_ROOT}")
    source_root = _prim(stage, GRIPPER_SOURCE_ROOT)
    if source_root.IsActive():
        raise RuntimeError(
            "OmniPicker source root_joint is active; it would create a second articulation"
        )

    _check_graph(
        stage,
        "/Graph",
        state_topic="/joint_states",
        command_topic="/joint_command",
        clock_active=True,
    )
    _check_graph(
        stage,
        "/GraphGripper",
        state_topic="/gripper/joint_states",
        command_topic="/gripper/joint_command",
        clock_active=False,
    )

    print(f"V002_SCENE_OK path={path}")
    print(f"V002_HANDLE_COLLIDERS bar={bar.GetPath()} hub={hub.GetPath()}")
    print(f"V002_HANDLE_MATERIAL path={HANDLE_MATERIAL} static=0.60 dynamic=0.45")
    print(f"V002_FINGER_MATERIAL path={FINGER_MATERIAL} static=0.80 dynamic=0.60")
    print(f"V002_ASSEMBLED_ROOT path={ARM_ROOT} source_gripper_root_active=False")
    print("V002_ROS2_TOPICS arm=/joint_states,/joint_command gripper=/gripper/joint_states,/gripper/joint_command")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("scene", type=Path)
    args = parser.parse_args()
    validate(args.scene.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
