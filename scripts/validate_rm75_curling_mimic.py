#!/usr/bin/env python3
"""Static S3/S4-preflight gate for the RM75 Mimic environment shell."""

from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "source/rm75_curling_mimic/rm75_curling_mimic"


def parse(relative: str) -> ast.Module:
    path = PACKAGE / relative
    if not path.is_file():
        raise SystemExit(f"RM75_CURLING_MIMIC_INVALID missing={path.relative_to(ROOT)}")
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def class_methods(module: ast.Module, class_name: str) -> set[str]:
    for node in module.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return {
                item.name
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            }
    raise SystemExit(f"RM75_CURLING_MIMIC_INVALID missing class={class_name}")


def main() -> int:
    contract_path = PACKAGE / "contract.py"
    contract_text = contract_path.read_text(encoding="utf-8")
    for token in (
        "Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0",
        'object_ref: str = "curling_handle"',
        'subtask_name: str = "grasp_handle"',
        "action_dim: int = 7",
        "required_consecutive_steps: int = 10",
        "max_horizontal_displacement_m: float = 0.015",
        "max_height_change_m: float = 0.010",
    ):
        if token not in contract_text:
            raise SystemExit(f"RM75_CURLING_MIMIC_INVALID contract token={token!r}")

    action_codec = parse("action_codec.py")
    action_functions = {
        node.name for node in action_codec.body if isinstance(node, ast.FunctionDef)
    }
    for required_function in (
        "task_space_velocity_command",
        "position_priority_ik_velocity",
        "nullspace_posture_velocity",
        "joint_limit_avoidance_velocity",
        "integrate_joint_velocity_reference",
    ):
        if required_function not in action_functions:
            raise SystemExit(
                "RM75_CURLING_MIMIC_INVALID missing velocity IK function="
                f"{required_function}"
            )
    lifecycle = parse("lifecycle.py")
    lifecycle_classes = {
        node.name for node in lifecycle.body if isinstance(node, ast.ClassDef)
    }
    if "SynchronizedSingleEnvLifecycle" not in lifecycle_classes:
        raise SystemExit("RM75_CURLING_MIMIC_INVALID missing lifecycle core")
    collection = parse("collection.py")
    collection_classes = {
        node.name for node in collection.body if isinstance(node, ast.ClassDef)
    }
    for required_class in (
        "CollectionStateMachine",
        "OperatorEventLatch",
        "EpisodeDataSummary",
        "EpisodeHdf5Attributes",
    ):
        if required_class not in collection_classes:
            raise SystemExit(
                f"RM75_CURLING_MIMIC_INVALID missing collection class={required_class}"
            )
    collection_functions = {
        node.name for node in collection.body if isinstance(node, ast.FunctionDef)
    }
    for required_function in (
        "validate_episode_data",
        "validate_episode_hdf5_attributes",
    ):
        if required_function not in collection_functions:
            raise SystemExit(
                f"RM75_CURLING_MIMIC_INVALID missing function={required_function}"
            )
    collection_text = (PACKAGE / "collection.py").read_text(encoding="utf-8")
    for token in (
        'COMMIT_SUCCESS = "commit_success"',
        'ABORT = "abort"',
        'FINALIZING = "finalizing"',
        'SAVE_ERROR = "save_error"',
        "CollectionEvent.EXPORT_COMPLETE",
        "CollectionEvent.EXPORT_FAILED",
    ):
        if token not in collection_text:
            raise SystemExit(f"RM75_CURLING_MIMIC_INVALID collection token={token!r}")
    methods = class_methods(
        parse("tasks/curling_handle_grasp/mimic_env.py"),
        "Rm75CurlingHandleGraspMimicEnv",
    )
    required_methods = {
        "get_robot_eef_pose",
        "target_eef_pose_to_action",
        "action_to_target_eef_pose",
        "actions_to_gripper_actions",
        "get_object_poses",
        "get_subtask_term_signals",
    }
    if not required_methods <= methods:
        raise SystemExit(
            f"RM75_CURLING_MIMIC_INVALID missing methods={sorted(required_methods - methods)}"
        )

    manager_cfg = (
        PACKAGE / "tasks/curling_handle_grasp/env_cfg.py"
    ).read_text(encoding="utf-8")
    for token in (
        "class Rm75CurlingSceneCfg(InteractiveSceneCfg)",
        "class Rm75CurlingHandleGraspEnvCfg(ManagerBasedRLEnvCfg)",
        "class Rm75CurlingHandleGraspMimicEnvCfg(",
        "DifferentialInverseKinematicsActionCfg(",
        "PostureDifferentialInverseKinematicsActionCfg(",
        "BinaryJointPositionActionCfg(",
        "replicate_physics=False",
        "ARM_SHOULDER_STIFFNESS = 3000.0",
        "ARM_ELBOW_STIFFNESS = 2000.0",
        "ARM_WRIST_STIFFNESS = 1200.0",
        'prim_path="{ENV_REGEX_NS}/Task/RM75Mount/RM75/link[1-7]"',
        "reset_scene_to_default",
        "gripper_joint\": 0.85",
    ):
        if token not in manager_cfg:
            raise SystemExit(
                f"RM75_CURLING_MIMIC_INVALID manager config token={token!r}"
            )
    posture_action = (
        PACKAGE / "tasks/curling_handle_grasp/posture_ik_action.py"
    ).read_text(encoding="utf-8")
    for token in (
        "class PostureDifferentialInverseKinematicsAction(",
        "task_space_velocity_command(",
        "position_priority_ik_velocity(",
        "integrate_joint_velocity_reference(",
        "position_error_gain_s: float = 6.0",
        "joint_reference_max_tracking_error_rad:",
    ):
        if token not in posture_action:
            raise SystemExit(
                f"RM75_CURLING_MIMIC_INVALID posture action token={token!r}"
            )
    manager_mdp = (
        PACKAGE / "tasks/curling_handle_grasp/mdp.py"
    ).read_text(encoding="utf-8")
    for token in (
        "eef_pos_in_base_footprint",
        "curling_handle_pose_in_base_footprint",
        "class GraspHandleQualityTerm(ManagerTermBase)",
        "force_matrix_w",
        "HANDLE_POS_IN_STONE = (0.028, 0.0, 0.123)",
    ):
        if token not in manager_mdp:
            raise SystemExit(
                f"RM75_CURLING_MIMIC_INVALID manager MDP token={token!r}"
            )
    registration = (
        PACKAGE / "tasks/curling_handle_grasp/__init__.py"
    ).read_text(encoding="utf-8")
    for token in ("gym.register(", "env_cfg_entry_point", "CONTRACT.env_id"):
        if token not in registration:
            raise SystemExit(
                f"RM75_CURLING_MIMIC_INVALID registration token={token!r}"
            )
    runtime_gate = ROOT / "scripts/test_rm75_curling_manager_env.py"
    if not runtime_gate.is_file():
        raise SystemExit(
            "RM75_CURLING_MIMIC_INVALID missing runtime manager environment gate"
        )

    config = (PACKAGE / "tasks/curling_handle_grasp/mimic_config.py").read_text(
        encoding="utf-8"
    )
    for token in (
        "SubTaskConfig(",
        "object_ref=CONTRACT.object_ref",
        "subtask_term_signal=None",
        "subtask_term_offset_range=(0, 0)",
        "generation_keep_failed = False",
    ):
        if token not in config:
            raise SystemExit(f"RM75_CURLING_MIMIC_INVALID config token={token!r}")

    all_python = "\n".join(
        path.read_text(encoding="utf-8") for path in PACKAGE.rglob("*.py")
    )
    for forbidden in ("import rclpy", "rm75_vr_teleop", "fruit"):
        if forbidden in all_python:
            raise SystemExit(f"RM75_CURLING_MIMIC_INVALID forbidden={forbidden!r}")
    print(
        "RM75_CURLING_MIMIC_S4_BOOTSTRAP_OK "
        "action_dim=7 object=curling_handle subtask=grasp_handle quality_hold_steps=10 "
        "lifecycle=reset+1xphysics+observation "
        "collection=manual-a-commit+b-abort+hdf5-contract "
        "manager=registered+runtime-gate contact=finger-filtered+10-step"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
