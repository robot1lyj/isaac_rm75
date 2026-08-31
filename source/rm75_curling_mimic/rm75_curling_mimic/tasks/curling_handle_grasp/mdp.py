"""Manager terms for the RM75 curling-handle grasp environment."""

from __future__ import annotations

from typing import TYPE_CHECKING

import torch

import isaaclab.utils.math as math_utils
from isaaclab.assets import Articulation, RigidObject
from isaaclab.managers import ManagerTermBase, SceneEntityCfg
from isaaclab.sensors import ContactSensor

from ...contract import GraspSuccessTracker
from ...reset_profile import ResetSample, quaternion_wxyz_from_yaw

if TYPE_CHECKING:
    from isaaclab.envs import ManagerBasedRLEnv


BASE_FOOTPRINT_POS_IN_ENV = (0.0, 0.0, 0.1810304715818296)
HANDLE_POS_IN_STONE = (0.028, 0.0, 0.123)
GRASP_FINGER_BODY_NAMES = ("narrow3_Link", "wide3_Link")
FORBIDDEN_CONTACT_SENSOR_BODY_NAMES = (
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
FORBIDDEN_GROUND_SENSOR_NAMES = tuple(
    f"{name}_ground_contact" for name in FORBIDDEN_CONTACT_SENSOR_BODY_NAMES
)
FORBIDDEN_SCOUT_SENSOR_NAMES = tuple(
    f"{name}_scout_contact" for name in FORBIDDEN_CONTACT_SENSOR_BODY_NAMES
)
GRASP_CONTACT_FORCE_THRESHOLD_N = 0.5
FORBIDDEN_COLLISION_FORCE_THRESHOLD_N = 0.1
_QUALITY_TERM_ATTR = "_rm75_grasp_quality_term"


def _base_footprint_pose(env: ManagerBasedRLEnv) -> tuple[torch.Tensor, torch.Tensor]:
    offset = torch.tensor(
        BASE_FOOTPRINT_POS_IN_ENV, dtype=torch.float32, device=env.device
    ).repeat(env.num_envs, 1)
    position = env.scene.env_origins + offset
    quaternion = torch.zeros((env.num_envs, 4), dtype=torch.float32, device=env.device)
    quaternion[:, 0] = 1.0
    return position, quaternion


def _eef_pose_in_base_footprint(
    env: ManagerBasedRLEnv,
    robot_cfg: SceneEntityCfg,
) -> tuple[torch.Tensor, torch.Tensor]:
    robot: Articulation = env.scene[robot_cfg.name]
    if not isinstance(robot_cfg.body_ids, list) or len(robot_cfg.body_ids) != 1:
        raise RuntimeError("EEF observation requires exactly one resolved robot body")
    body_id = robot_cfg.body_ids[0]
    base_pos_w, base_quat_w = _base_footprint_pose(env)
    return math_utils.subtract_frame_transforms(
        base_pos_w,
        base_quat_w,
        robot.data.body_pos_w[:, body_id],
        robot.data.body_quat_w[:, body_id],
    )


def eef_pos_in_base_footprint(
    env: ManagerBasedRLEnv,
    robot_cfg: SceneEntityCfg = SceneEntityCfg("robot", body_names="gripper_base"),
) -> torch.Tensor:
    """End-effector position in the fixed Scout ``base_footprint`` frame."""

    position, _ = _eef_pose_in_base_footprint(env, robot_cfg)
    return position


def eef_quat_in_base_footprint(
    env: ManagerBasedRLEnv,
    robot_cfg: SceneEntityCfg = SceneEntityCfg("robot", body_names="gripper_base"),
) -> torch.Tensor:
    """End-effector quaternion (wxyz) in ``base_footprint``."""

    _, quaternion = _eef_pose_in_base_footprint(env, robot_cfg)
    return quaternion


def curling_handle_pose_in_base_footprint(
    env: ManagerBasedRLEnv,
    stone_cfg: SceneEntityCfg = SceneEntityCfg("stone"),
) -> torch.Tensor:
    """Return handle collision-frame pose as xyz+wxyz in ``base_footprint``."""

    stone: RigidObject = env.scene[stone_cfg.name]
    offset = torch.tensor(
        HANDLE_POS_IN_STONE, dtype=torch.float32, device=env.device
    ).repeat(env.num_envs, 1)
    handle_pos_w = stone.data.root_pos_w + math_utils.quat_apply(
        stone.data.root_quat_w, offset
    )
    base_pos_w, base_quat_w = _base_footprint_pose(env)
    handle_pos_b, handle_quat_b = math_utils.subtract_frame_transforms(
        base_pos_w,
        base_quat_w,
        handle_pos_w,
        stone.data.root_quat_w,
    )
    return torch.cat((handle_pos_b, handle_quat_b), dim=-1)


class GraspHandleQualityTerm(ManagerTermBase):
    """Contact-aware ten-step grasp quality signal and formal success source.

    ``ManagerBasedRLEnv.step`` evaluates terminations before observations.  The
    result is therefore cached by Isaac Lab's common step counter so the
    observation and the formal ``terminations.success`` term advance exactly
    one shared tracker state per physics action.
    """

    def __init__(self, cfg, env: ManagerBasedRLEnv):
        super().__init__(cfg, env)
        self.robot_cfg: SceneEntityCfg = cfg.params["robot_cfg"]
        self.stone_cfg: SceneEntityCfg = cfg.params["stone_cfg"]
        self.left_sensor_cfg: SceneEntityCfg = cfg.params["left_sensor_cfg"]
        self.right_sensor_cfg: SceneEntityCfg = cfg.params["right_sensor_cfg"]
        self.contact_force_threshold_n = float(
            cfg.params["contact_force_threshold_n"]
        )
        self.grasp_region_radius_m = float(cfg.params["grasp_region_radius_m"])
        self.forbidden_collision_force_threshold_n = float(
            cfg.params.get(
                "forbidden_collision_force_threshold_n",
                FORBIDDEN_COLLISION_FORCE_THRESHOLD_N,
            )
        )
        self.ground_sensor_cfgs: tuple[SceneEntityCfg, ...] = tuple(
            cfg.params.get("ground_sensor_cfgs", ())
        )
        self.scout_sensor_cfgs: tuple[SceneEntityCfg, ...] = tuple(
            cfg.params.get("scout_sensor_cfgs", ())
        )
        if len(self.ground_sensor_cfgs) != len(FORBIDDEN_GROUND_SENSOR_NAMES):
            raise RuntimeError(
                "formal success requires one ground contact sensor per RM75 "
                f"body, got {len(self.ground_sensor_cfgs)}"
            )
        if len(self.scout_sensor_cfgs) != len(FORBIDDEN_SCOUT_SENSOR_NAMES):
            raise RuntimeError(
                "formal success requires one Scout contact sensor per RM75 "
                f"body, got {len(self.scout_sensor_cfgs)}"
            )
        self.robot: Articulation = env.scene[self.robot_cfg.name]
        self.stone: RigidObject = env.scene[self.stone_cfg.name]
        self.finger_body_ids, _ = self.robot.find_bodies(GRASP_FINGER_BODY_NAMES)
        if len(self.finger_body_ids) != len(GRASP_FINGER_BODY_NAMES):
            raise RuntimeError(
                "formal success requires both distal picker finger bodies"
            )
        self.left_sensor: ContactSensor = env.scene[self.left_sensor_cfg.name]
        self.right_sensor: ContactSensor = env.scene[self.right_sensor_cfg.name]
        self.ground_sensors = tuple(
            env.scene[sensor_cfg.name] for sensor_cfg in self.ground_sensor_cfgs
        )
        self.scout_sensors = tuple(
            env.scene[sensor_cfg.name] for sensor_cfg in self.scout_sensor_cfgs
        )
        self.arm_joint_ids, _ = self.robot.find_joints(["joint[1-7]"])
        self.tracker = GraspSuccessTracker(env.num_envs, device=env.device)
        self.tracker.reset(self.stone.data.root_pos_w)
        self._last_step_key: int | None = None
        self._cached_instantaneous = torch.zeros(
            env.num_envs, dtype=torch.bool, device=env.device
        )
        self._cached_success = torch.zeros(
            env.num_envs, dtype=torch.bool, device=env.device
        )
        self._cached_metrics: dict[str, torch.Tensor] = {}
        setattr(env, _QUALITY_TERM_ATTR, self)

    def reset(self, env_ids=None) -> None:
        self._last_step_key = None
        self._cached_metrics = {}
        if env_ids is None:
            self.tracker.reset(self.stone.data.root_pos_w)
            return
        self.tracker.reset(self.stone.data.root_pos_w[env_ids], env_ids=env_ids)

    @staticmethod
    def _has_filtered_contact(
        sensor: ContactSensor,
        *,
        threshold_n: float,
        num_envs: int,
        device: str,
    ) -> torch.Tensor:
        forces = sensor.data.force_matrix_w
        if forces is None:
            return torch.zeros(num_envs, dtype=torch.bool, device=device)
        return torch.linalg.vector_norm(forces, dim=-1).reshape(num_envs, -1).amax(
            dim=-1
        ) >= threshold_n

    @staticmethod
    def _contact_force_max(
        sensors: tuple[ContactSensor, ...],
        *,
        num_envs: int,
        device: str,
    ) -> torch.Tensor:
        result = torch.zeros(num_envs, dtype=torch.float32, device=device)
        for sensor in sensors:
            forces = sensor.data.force_matrix_w
            if forces is None:
                continue
            result = torch.maximum(
                result,
                torch.linalg.vector_norm(forces, dim=-1)
                .reshape(num_envs, -1)
                .amax(dim=-1),
            )
        return result

    def _evaluate(self, env: ManagerBasedRLEnv) -> torch.Tensor:
        step_key = int(getattr(env, "common_step_counter", -1))
        if self._last_step_key == step_key:
            return self._cached_success.clone()

        gripper_id = self.robot_cfg.joint_ids[0]
        gripper_position = self.robot.data.joint_pos[:, gripper_id]
        eef_position, _ = _eef_pose_in_base_footprint(env, self.robot_cfg)
        handle_pose = curling_handle_pose_in_base_footprint(env, self.stone_cfg)
        eef_handle_distance = torch.linalg.vector_norm(
            handle_pose[:, :3] - eef_position, dim=-1
        )
        base_position, _ = _base_footprint_pose(env)
        finger_midpoint = (
            self.robot.data.body_pos_w[:, self.finger_body_ids].mean(dim=1)
            - base_position
        )
        # The picker fingers, rather than the gripper base, are the physical
        # grasp point.  This accepts a valid clamp whose wrist/EEF origin is
        # offset from the handle by the calibrated tool geometry.
        handle_distance = torch.linalg.vector_norm(
            handle_pose[:, :3] - finger_midpoint, dim=-1
        )
        handle_in_region = handle_distance <= self.grasp_region_radius_m
        left_force = self._contact_force_max(
            (self.left_sensor,),
            num_envs=env.num_envs,
            device=env.device,
        )
        right_force = self._contact_force_max(
            (self.right_sensor,),
            num_envs=env.num_envs,
            device=env.device,
        )
        left_contact = left_force >= self.contact_force_threshold_n
        right_contact = right_force >= self.contact_force_threshold_n
        ground_force = self._contact_force_max(
            self.ground_sensors,
            num_envs=env.num_envs,
            device=env.device,
        )
        scout_force = self._contact_force_max(
            self.scout_sensors,
            num_envs=env.num_envs,
            device=env.device,
        )
        local_up = torch.zeros((env.num_envs, 3), device=env.device)
        local_up[:, 2] = 1.0
        stone_up_w = math_utils.quat_apply(self.stone.data.root_quat_w, local_up)
        stone_tilt = torch.acos(torch.clamp(stone_up_w[:, 2], -1.0, 1.0))
        joint_position = self.robot.data.joint_pos[:, self.arm_joint_ids]
        limits = self.robot.data.soft_joint_pos_limits[:, self.arm_joint_ids]
        joint_limits_ok = torch.all(
            (joint_position >= limits[..., 0]) & (joint_position <= limits[..., 1]),
            dim=-1,
        )
        instantaneous, success = self.tracker.update(
            gripper_position=gripper_position,
            handle_in_grasp_region=handle_in_region,
            left_finger_contact=left_contact,
            right_finger_contact=right_contact,
            stone_position=self.stone.data.root_pos_w,
            stone_tilt_rad=stone_tilt,
            joint_limits_ok=joint_limits_ok,
            base_collision=scout_force >= self.forbidden_collision_force_threshold_n,
            ground_collision=ground_force
            >= self.forbidden_collision_force_threshold_n,
        )
        displacement = self.stone.data.root_pos_w - self.tracker.initial_stone_position
        self._cached_instantaneous = instantaneous.clone()
        self._cached_success = success.clone()
        self._cached_metrics = {
            "gripper_position": gripper_position.detach().clone(),
            "handle_distance_m": handle_distance.detach().clone(),
            "eef_handle_distance_m": eef_handle_distance.detach().clone(),
            "left_contact_force_n": left_force.detach().clone(),
            "right_contact_force_n": right_force.detach().clone(),
            "ground_contact_force_n": ground_force.detach().clone(),
            "scout_contact_force_n": scout_force.detach().clone(),
            "stone_horizontal_displacement_m": torch.linalg.vector_norm(
                displacement[:, :2], dim=-1
            ).detach().clone(),
            "stone_height_change_m": displacement[:, 2].abs().detach().clone(),
            "stone_tilt_rad": stone_tilt.detach().clone(),
            "handle_in_region": handle_in_region.detach().clone(),
            "left_finger_contact": left_contact.detach().clone(),
            "right_finger_contact": right_contact.detach().clone(),
            "ground_collision": (
                ground_force >= self.forbidden_collision_force_threshold_n
            ).detach().clone(),
            "scout_collision": (
                scout_force >= self.forbidden_collision_force_threshold_n
            ).detach().clone(),
            "joint_limits_ok": joint_limits_ok.detach().clone(),
            "instantaneous": instantaneous.detach().clone(),
            "success": success.detach().clone(),
            "consecutive_steps": self.tracker.consecutive_steps.detach().clone(),
        }
        self._last_step_key = step_key
        return success.clone()

    def metrics(self) -> dict[str, torch.Tensor]:
        return {key: value.clone() for key, value in self._cached_metrics.items()}

    def __call__(
        self,
        env: ManagerBasedRLEnv,
        robot_cfg: SceneEntityCfg,
        stone_cfg: SceneEntityCfg,
        left_sensor_cfg: SceneEntityCfg,
        right_sensor_cfg: SceneEntityCfg,
        contact_force_threshold_n: float,
        grasp_region_radius_m: float,
        ground_sensor_cfgs: tuple[SceneEntityCfg, ...],
        scout_sensor_cfgs: tuple[SceneEntityCfg, ...],
        forbidden_collision_force_threshold_n: float,
    ) -> torch.Tensor:
        del (
            robot_cfg,
            stone_cfg,
            left_sensor_cfg,
            right_sensor_cfg,
            contact_force_threshold_n,
            grasp_region_radius_m,
            ground_sensor_cfgs,
            scout_sensor_cfgs,
            forbidden_collision_force_threshold_n,
        )
        return self._evaluate(env)


def grasp_handle_success(
    env: ManagerBasedRLEnv,
    robot_cfg: SceneEntityCfg,
    stone_cfg: SceneEntityCfg,
    left_sensor_cfg: SceneEntityCfg,
    right_sensor_cfg: SceneEntityCfg,
    contact_force_threshold_n: float,
    grasp_region_radius_m: float,
    ground_sensor_cfgs: tuple[SceneEntityCfg, ...],
    scout_sensor_cfgs: tuple[SceneEntityCfg, ...],
    forbidden_collision_force_threshold_n: float,
) -> torch.Tensor:
    """Return the same tracker-backed signal exposed in ``subtask_terms``."""

    del (
        robot_cfg,
        stone_cfg,
        left_sensor_cfg,
        right_sensor_cfg,
        contact_force_threshold_n,
        grasp_region_radius_m,
        ground_sensor_cfgs,
        scout_sensor_cfgs,
        forbidden_collision_force_threshold_n,
    )
    term = getattr(env, _QUALITY_TERM_ATTR, None)
    if not isinstance(term, GraspHandleQualityTerm):
        raise RuntimeError(
            "formal grasp success requires the GraspHandleQualityTerm "
            "observation term to be initialized"
        )
    return term._evaluate(env)


def stone_below_ground(
    env: ManagerBasedRLEnv,
    minimum_height: float = -0.01,
    stone_cfg: SceneEntityCfg = SceneEntityCfg("stone"),
) -> torch.Tensor:
    """Terminate a corrupted episode if the stone root falls below the floor."""

    stone: RigidObject = env.scene[stone_cfg.name]
    return stone.data.root_pos_w[:, 2] < minimum_height


def reset_curling_stone_pose(env: ManagerBasedRLEnv, env_ids: torch.Tensor) -> None:
    """Apply one reset-only XY/yaw sample supplied by a pipeline runner.

    The default task remains deterministic because the hook is a no-op unless
    a runner installs ``_rm75_pending_reset_sample`` before ``env.reset``.  The
    legacy sequence attribute remains accepted for already-produced scripted
    smoke data, but new runners must use the shared reset profile.  The event
    is intentionally reset-only; it is never called from a scripted trajectory
    step.
    """

    pending = getattr(env, "_rm75_pending_reset_sample", None)
    if pending is not None:
        if not isinstance(pending, ResetSample):
            raise TypeError("_rm75_pending_reset_sample must be a ResetSample")
        entry = pending.offset
        setattr(env, "_rm75_last_reset_sample", pending)
        setattr(env, "_rm75_pending_reset_sample", None)
    else:
        sequence = getattr(env, "_rm75_reset_pose_sequence", None)
        if not sequence:
            return
        if not isinstance(sequence, (list, tuple)):
            raise TypeError("_rm75_reset_pose_sequence must be a list or tuple")
        index = int(getattr(env, "_rm75_reset_pose_index", 0))
        entry = sequence[index % len(sequence)]
        setattr(env, "_rm75_reset_pose_index", index + 1)
        if len(entry) != 3:
            raise ValueError(
                "reset stone pose entries must be (x_offset_m, y_offset_m, yaw_rad)"
            )
    offsets = torch.as_tensor(entry, dtype=torch.float32, device=env.device)
    if offsets.shape != (3,) or not bool(torch.all(torch.isfinite(offsets))):
        raise ValueError("reset stone pose offsets must be finite")
    ids = torch.as_tensor(env_ids, dtype=torch.long, device=env.device).reshape(-1)
    stone: RigidObject = env.scene["stone"]
    default_pose = stone.data.default_root_state[ids, :7].clone()
    default_pose[:, :3] = default_pose[:, :3] + torch.stack(
        (
            offsets[0].expand(ids.numel()),
            offsets[1].expand(ids.numel()),
            torch.zeros(ids.numel(), device=env.device),
        ),
        dim=-1,
    )
    yaw = offsets[2]
    default_quaternion = quaternion_wxyz_from_yaw(float(yaw))
    default_pose[:, 3:] = torch.as_tensor(
        default_quaternion, dtype=torch.float32, device=env.device
    )
    stone.write_root_pose_to_sim(default_pose, env_ids=ids)
    stone.write_root_velocity_to_sim(
        torch.zeros((ids.numel(), 6), dtype=torch.float32, device=env.device),
        env_ids=ids,
    )
