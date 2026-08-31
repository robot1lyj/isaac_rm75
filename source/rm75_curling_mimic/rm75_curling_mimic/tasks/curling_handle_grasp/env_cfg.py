"""Concrete Isaac Lab 2.3.2 manager configuration for the v003 scene."""

from __future__ import annotations

import math
import os

from isaaclab.actuators import ImplicitActuatorCfg
from isaaclab.assets import ArticulationCfg, AssetBaseCfg, RigidObjectCfg
from isaaclab.controllers import DifferentialIKControllerCfg
from isaaclab.envs import ManagerBasedRLEnvCfg
from isaaclab.envs.mdp.actions.actions_cfg import (
    BinaryJointPositionActionCfg,
)
from isaaclab.envs.mimic_env_cfg import MimicEnvCfg
from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import ObservationGroupCfg as ObsGroup
from isaaclab.managers import ObservationTermCfg as ObsTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.managers import TerminationTermCfg as DoneTerm
from isaaclab.scene import InteractiveSceneCfg
from isaaclab.sensors import ContactSensorCfg
from isaaclab.sim.spawners.from_files.from_files_cfg import UsdFileCfg
from isaaclab.utils import configclass

from isaaclab.envs import mdp as standard_mdp

from ...contract import CONTRACT
from . import mdp
from .mimic_config import apply_mimic_config
from .posture_ik_action import PostureDifferentialInverseKinematicsActionCfg


DEFAULT_SCENE_USD = (
    "/workspace/FaSim-Isaac/scenes/rm75_curling_runtime.usda"
)


def scene_usd_path() -> str:
    """Resolve the generated v003 asset without embedding it in the image."""

    return os.environ.get("RM75_CURLING_SCENE_USD", DEFAULT_SCENE_USD)


WORK_READY_RAD = {
    "joint1": math.radians(-3.0),
    "joint2": math.radians(20.0),
    "joint3": math.radians(10.0),
    "joint4": math.radians(50.0),
    "joint5": math.radians(-10.0),
    "joint6": math.radians(80.0),
    "joint7": 0.0,
    "gripper_joint": 0.85,
    "narrow_loop_joint": 0.0,
    "wide1_joint": 0.0,
    "wide_loop_joint": 0.0,
    "narrow2_joint": 0.0,
    "wide2_joint": 0.0,
    "narrow3_joint": 0.0,
    "wide3_joint": 0.0,
}


# ContactSensor filtering is one-to-many in Isaac Lab 2.3.2: every sensor
# below therefore names exactly one rigid body.  The split ground/Scout
# sensors also keeps the two physical failure causes distinguishable in the
# success diagnostics.
FORBIDDEN_CONTACT_BODY_NAMES = (
    "link1",
    "link2",
    "link3",
    "link4",
    "link5",
    "link6",
    "link7",
    "narrow1_Link",
    "narrow_loop_Link",
    "wide1_Link",
    "wide_loop_Link",
    "narrow2_Link",
    "wide2_Link",
    "narrow3_Link",
    "wide3_Link",
)


def _forbidden_contact_sensor(
    body_name: str,
    target_path: str,
) -> ContactSensorCfg:
    return ContactSensorCfg(
        prim_path=(
            "{ENV_REGEX_NS}/Task/RM75Mount/RM75/OmniPicker_physics_ready/"
            f"{body_name}"
            if body_name.endswith("_Link") or body_name.endswith("_loop_Link")
            else f"{{ENV_REGEX_NS}}/Task/RM75Mount/RM75/{body_name}"
        ),
        update_period=0.0,
        history_length=1,
        force_threshold=0.1,
        filter_prim_paths_expr=[target_path],
    )


def _grasp_quality_params() -> dict[str, object]:
    """Build independent manager-term configs for observation and termination."""

    return {
        "robot_cfg": SceneEntityCfg(
            "robot", joint_names="gripper_joint", body_names="gripper_base"
        ),
        "stone_cfg": SceneEntityCfg("stone"),
        "left_sensor_cfg": SceneEntityCfg("left_finger_contact"),
        "right_sensor_cfg": SceneEntityCfg("right_finger_contact"),
        "contact_force_threshold_n": mdp.GRASP_CONTACT_FORCE_THRESHOLD_N,
        "grasp_region_radius_m": 0.06,
        "ground_sensor_cfgs": tuple(
            SceneEntityCfg(name) for name in mdp.FORBIDDEN_GROUND_SENSOR_NAMES
        ),
        "scout_sensor_cfgs": tuple(
            SceneEntityCfg(name) for name in mdp.FORBIDDEN_SCOUT_SENSOR_NAMES
        ),
        "forbidden_collision_force_threshold_n": (
            mdp.FORBIDDEN_COLLISION_FORCE_THRESHOLD_N
        ),
    }


def apply_vr_velocity_ik_profile(cfg, *, control_dt_s: float) -> None:
    """Apply frozen VR velocity-IK gains with the caller's physics timestep."""

    arm = cfg.actions.arm_action
    arm.controller.ik_params = {"lambda_val": 0.05}
    arm.posture_velocity_gain_s = 0.4
    arm.posture_max_velocity_radps = 0.36
    arm.posture_damping = 0.05
    arm.position_damping = 0.02
    arm.rotation_damping = 0.08
    arm.position_error_gain_s = 6.0
    arm.rotation_error_gain_s = 4.0
    arm.max_linear_velocity_mps = 0.50
    arm.max_angular_velocity_radps = 1.6
    arm.rotation_priority_position_error_m = 0.08
    arm.minimum_rotation_priority = 0.35
    arm.joint_reference_max_tracking_error_rad = (
        0.018,
        0.018,
        0.014,
        0.014,
        0.0055,
        0.0055,
        0.0055,
    )
    arm.control_dt_s = control_dt_s
    arm.joint_velocity_target_max_radps = (1.5,) * 7
    arm.joint_limit_margin_rad = 0.15
    arm.joint_limit_avoidance_influence_rad = 0.20
    arm.joint_limit_avoidance_max_velocity_radps = 0.12

# Per-chain gains keep one target increment below each joint group's physical
# effort range. A single 4000/40 pair saturated the 10 Nm wrist drives during
# recorded VR descent even after joint-step limiting.
ARM_SHOULDER_STIFFNESS = 3000.0
ARM_SHOULDER_DAMPING = 50.0
ARM_ELBOW_STIFFNESS = 2000.0
ARM_ELBOW_DAMPING = 35.0
ARM_WRIST_STIFFNESS = 1200.0
ARM_WRIST_DAMPING = 12.0

# Scripted source generation keeps the validated velocity-IK gains and only
# widens the integrated-reference lead enough to overcome the measured
# gravity lag in the accepted v003 work posture.  Joint soft limits,
# velocity limits, and the physical collision/success gates remain active.
SCRIPTED_JOINT_REFERENCE_MAX_TRACKING_ERROR_RAD = (2.0,) * 7


def apply_scripted_source_ik_profile(cfg, *, control_dt_s: float) -> None:
    """Apply the frozen source-generation IK profile without changing drives."""

    apply_vr_velocity_ik_profile(cfg, control_dt_s=control_dt_s)
    cfg.actions.arm_action.joint_reference_max_tracking_error_rad = (
        SCRIPTED_JOINT_REFERENCE_MAX_TRACKING_ERROR_RAD
    )


@configclass
class Rm75CurlingSceneCfg(InteractiveSceneCfg):
    """One fixed Scout/RM75/stone scene loaded from the accepted v003 USD."""

    task = AssetBaseCfg(
        prim_path="{ENV_REGEX_NS}/Task",
        spawn=UsdFileCfg(
            usd_path=scene_usd_path(),
            activate_contact_sensors=True,
        ),
    )

    robot = ArticulationCfg(
        prim_path="{ENV_REGEX_NS}/Task/RM75Mount/RM75",
        spawn=None,
        init_state=ArticulationCfg.InitialStateCfg(
            pos=(0.05, 0.0, 0.2502387140815876),
            rot=(1.0, 0.0, 0.0, 0.0),
            joint_pos=WORK_READY_RAD,
            joint_vel={".*": 0.0},
        ),
        actuators={
            "arm_shoulder": ImplicitActuatorCfg(
                joint_names_expr=["joint[1-2]"],
                stiffness=ARM_SHOULDER_STIFFNESS,
                damping=ARM_SHOULDER_DAMPING,
                velocity_limit_sim=2.0,
            ),
            "arm_elbow": ImplicitActuatorCfg(
                joint_names_expr=["joint[3-4]"],
                stiffness=ARM_ELBOW_STIFFNESS,
                damping=ARM_ELBOW_DAMPING,
                velocity_limit_sim=2.0,
            ),
            "arm_wrist": ImplicitActuatorCfg(
                joint_names_expr=["joint[5-7]"],
                stiffness=ARM_WRIST_STIFFNESS,
                damping=ARM_WRIST_DAMPING,
                velocity_limit_sim=2.5,
            ),
            "gripper_drive": ImplicitActuatorCfg(
                joint_names_expr=["gripper_joint"],
                stiffness=None,
                damping=None,
            ),
            "gripper_mimic": ImplicitActuatorCfg(
                joint_names_expr=[
                    "narrow_loop_joint",
                    "wide1_joint",
                    "wide_loop_joint",
                    "narrow2_joint",
                    "wide2_joint",
                    "narrow3_joint",
                    "wide3_joint",
                ],
                stiffness=None,
                damping=None,
            ),
        },
    )

    stone = RigidObjectCfg(
        prim_path="{ENV_REGEX_NS}/Task/CurlingStonePlacement/Stone",
        spawn=None,
        init_state=RigidObjectCfg.InitialStateCfg(
            pos=(0.55, 0.0, 0.057500001043081284),
            rot=(1.0, 0.0, 0.0, 0.0),
        ),
    )

    left_finger_contact = ContactSensorCfg(
        prim_path=(
            "{ENV_REGEX_NS}/Task/RM75Mount/RM75/"
            "OmniPicker_physics_ready/narrow3_Link"
        ),
        update_period=0.0,
        history_length=1,
        filter_prim_paths_expr=[
            "{ENV_REGEX_NS}/Task/CurlingStonePlacement/Stone"
        ],
    )
    right_finger_contact = ContactSensorCfg(
        prim_path=(
            "{ENV_REGEX_NS}/Task/RM75Mount/RM75/"
            "OmniPicker_physics_ready/wide3_Link"
        ),
        update_period=0.0,
        history_length=1,
        filter_prim_paths_expr=[
            "{ENV_REGEX_NS}/Task/CurlingStonePlacement/Stone"
        ],
    )
    arm_contact = ContactSensorCfg(
        prim_path="{ENV_REGEX_NS}/Task/RM75Mount/RM75/link[1-7]",
        update_period=0.0,
        history_length=1,
    )

    link1_ground_contact = _forbidden_contact_sensor(
        "link1", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    link1_scout_contact = _forbidden_contact_sensor(
        "link1", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    link2_ground_contact = _forbidden_contact_sensor(
        "link2", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    link2_scout_contact = _forbidden_contact_sensor(
        "link2", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    link3_ground_contact = _forbidden_contact_sensor(
        "link3", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    link3_scout_contact = _forbidden_contact_sensor(
        "link3", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    link4_ground_contact = _forbidden_contact_sensor(
        "link4", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    link4_scout_contact = _forbidden_contact_sensor(
        "link4", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    link5_ground_contact = _forbidden_contact_sensor(
        "link5", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    link5_scout_contact = _forbidden_contact_sensor(
        "link5", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    link6_ground_contact = _forbidden_contact_sensor(
        "link6", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    link6_scout_contact = _forbidden_contact_sensor(
        "link6", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    link7_ground_contact = _forbidden_contact_sensor(
        "link7", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    link7_scout_contact = _forbidden_contact_sensor(
        "link7", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    narrow1_Link_ground_contact = _forbidden_contact_sensor(
        "narrow1_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    narrow1_Link_scout_contact = _forbidden_contact_sensor(
        "narrow1_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    narrow_loop_Link_ground_contact = _forbidden_contact_sensor(
        "narrow_loop_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    narrow_loop_Link_scout_contact = _forbidden_contact_sensor(
        "narrow_loop_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    wide1_Link_ground_contact = _forbidden_contact_sensor(
        "wide1_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    wide1_Link_scout_contact = _forbidden_contact_sensor(
        "wide1_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    wide_loop_Link_ground_contact = _forbidden_contact_sensor(
        "wide_loop_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    wide_loop_Link_scout_contact = _forbidden_contact_sensor(
        "wide_loop_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    narrow2_Link_ground_contact = _forbidden_contact_sensor(
        "narrow2_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    narrow2_Link_scout_contact = _forbidden_contact_sensor(
        "narrow2_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    wide2_Link_ground_contact = _forbidden_contact_sensor(
        "wide2_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    wide2_Link_scout_contact = _forbidden_contact_sensor(
        "wide2_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    narrow3_Link_ground_contact = _forbidden_contact_sensor(
        "narrow3_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    narrow3_Link_scout_contact = _forbidden_contact_sensor(
        "narrow3_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )
    wide3_Link_ground_contact = _forbidden_contact_sensor(
        "wide3_Link", "{ENV_REGEX_NS}/Task/GroundPlane"
    )
    wide3_Link_scout_contact = _forbidden_contact_sensor(
        "wide3_Link", "{ENV_REGEX_NS}/Task/ScoutMiniMount/ScoutMini/base_link"
    )


@configclass
class ActionsCfg:
    """Seven-dimensional relative EEF + binary gripper action."""

    arm_action = PostureDifferentialInverseKinematicsActionCfg(
        asset_name="robot",
        joint_names=["joint[1-7]"],
        body_name="gripper_base",
        controller=DifferentialIKControllerCfg(
            command_type="pose",
            use_relative_mode=True,
            ik_method="dls",
            ik_params={"lambda_val": 0.05},
        ),
        scale=1.0,
    )
    gripper_action = BinaryJointPositionActionCfg(
        asset_name="robot",
        joint_names=["gripper_joint"],
        open_command_expr={"gripper_joint": 0.85},
        close_command_expr={"gripper_joint": 0.0},
    )


@configclass
class ObservationsCfg:
    """State-only observation groups required by Isaac Lab Mimic."""

    @configclass
    class PolicyCfg(ObsGroup):
        eef_pos = ObsTerm(
            func=mdp.eef_pos_in_base_footprint,
            params={"robot_cfg": SceneEntityCfg("robot", body_names="gripper_base")},
        )
        eef_quat = ObsTerm(
            func=mdp.eef_quat_in_base_footprint,
            params={"robot_cfg": SceneEntityCfg("robot", body_names="gripper_base")},
        )

        def __post_init__(self):
            self.enable_corruption = False
            self.concatenate_terms = False

    @configclass
    class DatagenInfoCfg(ObsGroup):
        curling_handle_pose = ObsTerm(
            func=mdp.curling_handle_pose_in_base_footprint,
            params={"stone_cfg": SceneEntityCfg("stone")},
        )

        def __post_init__(self):
            self.enable_corruption = False
            self.concatenate_terms = False

    @configclass
    class SubtaskTermsCfg(ObsGroup):
        grasp_handle = ObsTerm(
            func=mdp.GraspHandleQualityTerm,
            params=_grasp_quality_params(),
        )

        def __post_init__(self):
            self.enable_corruption = False
            self.concatenate_terms = False

    policy: PolicyCfg = PolicyCfg()
    datagen_info: DatagenInfoCfg = DatagenInfoCfg()
    subtask_terms: SubtaskTermsCfg = SubtaskTermsCfg()


@configclass
class EventCfg:
    """环境 reset 事件及冰壶位置随机化配置。"""

    reset_all = EventTerm(func=standard_mdp.reset_scene_to_default, mode="reset")
    reset_scripted_stone_pose = EventTerm(
        func=mdp.reset_curling_stone_pose,
        mode="reset",
    )


@configclass
class TerminationsCfg:
    """超时、冰壶掉落和抓持成功终止条件。"""

    time_out = DoneTerm(func=standard_mdp.time_out, time_out=True)
    stone_below_ground = DoneTerm(
        func=mdp.stone_below_ground,
        params={"stone_cfg": SceneEntityCfg("stone"), "minimum_height": -0.01},
    )
    success = DoneTerm(
        func=mdp.grasp_handle_success,
        params=_grasp_quality_params(),
    )


@configclass
class Rm75CurlingHandleGraspEnvCfg(ManagerBasedRLEnvCfg):
    """单环境 RM75 冰壶手柄抓取任务的完整管理器配置。"""

    scene: Rm75CurlingSceneCfg = Rm75CurlingSceneCfg(
        num_envs=1,
        env_spacing=2.0,
        replicate_physics=False,
    )
    actions: ActionsCfg = ActionsCfg()
    observations: ObservationsCfg = ObservationsCfg()
    events: EventCfg = EventCfg()
    terminations: TerminationsCfg = TerminationsCfg()

    commands = None
    rewards = None
    curriculum = None

    def __post_init__(self):
        self.decimation = CONTRACT.decimation
        self.episode_length_s = 30.0
        # RecorderManager reads this metadata from the config.  Gym's spec id
        # is the same contract value, but it is not copied into ``env.cfg``
        # automatically by Isaac Lab 2.3.2.
        self.env_name = CONTRACT.env_id
        self.sim.dt = 1.0 / CONTRACT.physics_hz
        self.sim.render_interval = CONTRACT.decimation
        self.sim.physx.bounce_threshold_velocity = 0.2
        self.sim.physx.friction_correlation_distance = 0.00625
        # Isaac Sim 5.1 added this solve order specifically to reduce
        # articulation/gripper penetration into dynamic rigid objects.
        self.sim.physx.solve_articulation_contact_last = True
        self.seed = 20260826


@configclass
class Rm75CurlingHandleGraspMimicEnvCfg(
    Rm75CurlingHandleGraspEnvCfg,
    MimicEnvCfg,
):
    """Concrete config consumed by the registered Mimic environment."""

    def __post_init__(self):
        super().__post_init__()
        apply_mimic_config(self)
