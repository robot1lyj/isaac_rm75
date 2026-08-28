"""Seven-dimensional relative EEF pose plus gripper action codec."""

from __future__ import annotations

import math

import torch


ACTION_DIM = 7


class IncrementalPoseServo:
    """Integrate controller pose deltas without chasing a distant raw target.

    A new Grip interval is anchored at the measured end-effector pose.  Later
    controller deltas are accumulated into a bounded servo target. Translation
    and rotation that would lead the measured EEF by more than their configured
    tracking horizons are deliberately discarded. No artificial Cartesian
    workspace shape is imposed here; joint and collision limits remain the
    robot model's responsibility.
    """

    def __init__(
        self,
        *,
        max_lead_m: float,
        max_rotation_lead_rad: float,
    ) -> None:
        if max_lead_m <= 0.0:
            raise ValueError("max_lead_m must be positive")
        if max_rotation_lead_rad <= 0.0:
            raise ValueError("max_rotation_lead_rad must be positive")
        self.max_lead_m = float(max_lead_m)
        self.max_rotation_lead_rad = float(max_rotation_lead_rad)
        self._last_input_pose: torch.Tensor | None = None
        self._target_pose: torch.Tensor | None = None
        self.lead_clamp_count = 0
        self.rotation_lead_clamp_count = 0
        self.dropped_translation_m = 0.0
        self.dropped_rotation_rad = 0.0

    @property
    def initialized(self) -> bool:
        return self._target_pose is not None

    @property
    def target_pose(self) -> torch.Tensor:
        if self._target_pose is None:
            raise RuntimeError("incremental pose servo has not been anchored")
        return self._target_pose

    def clear(self) -> None:
        self._last_input_pose = None
        self._target_pose = None

    def reanchor(
        self, input_pose: torch.Tensor, current_pose: torch.Tensor
    ) -> torch.Tensor:
        input_value = _check_pose(input_pose, "input_pose")
        current_value = _check_pose(current_pose, "current_pose")
        if input_value.shape != current_value.shape:
            raise ValueError("input_pose and current_pose must have the same shape")
        self._last_input_pose = input_value.detach().clone()
        self._target_pose = current_value.detach().clone()
        return self._target_pose

    def update(
        self, input_pose: torch.Tensor, current_pose: torch.Tensor
    ) -> torch.Tensor:
        input_value = _check_pose(input_pose, "input_pose")
        current_value = _check_pose(current_pose, "current_pose")
        if input_value.shape != current_value.shape:
            raise ValueError("input_pose and current_pose must have the same shape")
        if self._last_input_pose is None or self._target_pose is None:
            return self.reanchor(input_value, current_value)

        input_value = input_value.to(
            dtype=current_value.dtype, device=current_value.device
        )
        previous_input = self._last_input_pose.to(
            dtype=current_value.dtype, device=current_value.device
        )
        target = self._target_pose.to(
            dtype=current_value.dtype, device=current_value.device
        ).clone()
        target[..., :3, 3] += (
            input_value[..., :3, 3] - previous_input[..., :3, 3]
        )
        input_rotation_delta = (
            input_value[..., :3, :3]
            @ previous_input[..., :3, :3].transpose(-1, -2)
        )
        target[..., :3, :3] = input_rotation_delta @ target[..., :3, :3]

        rotation_lead = matrix_to_axis_angle(
            target[..., :3, :3]
            @ current_value[..., :3, :3].transpose(-1, -2)
        )
        rotation_lead_norm = torch.linalg.vector_norm(
            rotation_lead, dim=-1, keepdim=True
        )
        rotation_scale = torch.clamp(
            self.max_rotation_lead_rad
            / torch.clamp(rotation_lead_norm, min=1.0e-12),
            max=1.0,
        )
        bounded_rotation_lead = rotation_lead * rotation_scale
        rotation_drop = rotation_lead_norm - torch.linalg.vector_norm(
            bounded_rotation_lead, dim=-1, keepdim=True
        )
        if bool(torch.any(rotation_drop > 1.0e-9)):
            self.rotation_lead_clamp_count += 1
        self.dropped_rotation_rad += float(torch.sum(rotation_drop))
        target[..., :3, :3] = (
            axis_angle_to_matrix(bounded_rotation_lead)
            @ current_value[..., :3, :3]
        )

        lead = target[..., :3, 3] - current_value[..., :3, 3]
        lead_norm = torch.linalg.vector_norm(lead, dim=-1, keepdim=True)
        lead_scale = torch.clamp(
            self.max_lead_m / torch.clamp(lead_norm, min=1.0e-12), max=1.0
        )
        before_lead = target[..., :3, 3].clone()
        target[..., :3, 3] = current_value[..., :3, 3] + lead * lead_scale
        lead_drop = torch.linalg.vector_norm(
            before_lead - target[..., :3, 3], dim=-1
        )
        if bool(torch.any(lead_drop > 1.0e-9)):
            self.lead_clamp_count += 1
        self.dropped_translation_m += float(torch.sum(lead_drop))

        self._last_input_pose = input_value.detach().clone()
        self._target_pose = target.detach().clone()
        return self._target_pose


def rotate_pose_action(
    action: torch.Tensor, rotation: torch.Tensor
) -> torch.Tensor:
    """Rotate translation and axis-angle vectors while preserving gripper."""

    action = torch.as_tensor(action)
    rotation = torch.as_tensor(
        rotation, dtype=action.dtype, device=action.device
    )
    if action.shape[-1] != ACTION_DIM:
        raise ValueError(f"action must end in shape ({ACTION_DIM},)")
    if rotation.shape != action.shape[:-1] + (3, 3):
        raise ValueError("rotation must have shape action.shape[:-1] + (3, 3)")
    result = action.clone()
    result[..., :3] = (
        rotation @ action[..., :3].unsqueeze(-1)
    ).squeeze(-1)
    result[..., 3:6] = (
        rotation @ action[..., 3:6].unsqueeze(-1)
    ).squeeze(-1)
    return result


def _clamp_vector_norm(
    value: torch.Tensor, max_norm: float | torch.Tensor
) -> torch.Tensor:
    max_norm = torch.as_tensor(
        max_norm, dtype=value.dtype, device=value.device
    )
    # Keep per-step CUDA math asynchronous. Invalid tensor limits fail closed
    # to zero instead of forcing a GPU-to-CPU validation sync.
    max_norm = torch.nan_to_num(max_norm, nan=0.0, posinf=0.0, neginf=0.0)
    max_norm = torch.clamp(max_norm, min=0.0)
    norm = torch.linalg.vector_norm(value, dim=-1, keepdim=True)
    while max_norm.ndim < norm.ndim:
        max_norm = max_norm.unsqueeze(-1)
    scale = torch.clamp(max_norm / torch.clamp(norm, min=1.0e-12), max=1.0)
    return value * scale


def _damped_pseudo_inverse(jacobian: torch.Tensor, damping: float) -> torch.Tensor:
    if damping <= 0.0:
        raise ValueError("damping must be positive")
    task_dim = jacobian.shape[-2]
    identity = torch.eye(
        task_dim, dtype=jacobian.dtype, device=jacobian.device
    ).expand(jacobian.shape[0], -1, -1)
    jacobian_t = jacobian.transpose(-1, -2)
    return jacobian_t @ torch.linalg.solve(
        jacobian @ jacobian_t + damping * damping * identity,
        identity,
    )


def position_priority_ik_delta(
    jacobian: torch.Tensor,
    position_error: torch.Tensor,
    rotation_error: torch.Tensor,
    *,
    position_damping: float,
    rotation_damping: float,
    max_position_step_m: float,
    max_rotation_step_rad: float | torch.Tensor,
    rotation_weight: float | torch.Tensor = 1.0,
) -> torch.Tensor:
    """Solve translation first and orientation only in its remaining nullspace."""

    jacobian = torch.as_tensor(jacobian)
    position_error = torch.as_tensor(
        position_error, dtype=jacobian.dtype, device=jacobian.device
    )
    rotation_error = torch.as_tensor(
        rotation_error, dtype=jacobian.dtype, device=jacobian.device
    )
    if jacobian.ndim != 3 or jacobian.shape[-2] != 6:
        raise ValueError("jacobian must have shape (N, 6, J)")
    if position_error.shape != jacobian.shape[:1] + (3,):
        raise ValueError("position_error must have shape (N, 3)")
    if rotation_error.shape != position_error.shape:
        raise ValueError("rotation_error must have shape (N, 3)")

    position_error = _clamp_vector_norm(position_error, max_position_step_m)
    rotation_error = _clamp_vector_norm(rotation_error, max_rotation_step_rad)
    rotation_weight = torch.as_tensor(
        rotation_weight, dtype=jacobian.dtype, device=jacobian.device
    )
    if rotation_weight.ndim == 0:
        rotation_weight = rotation_weight.expand(jacobian.shape[0])
    if rotation_weight.shape != (jacobian.shape[0],):
        raise ValueError("rotation_weight must be scalar or have shape (N,)")
    rotation_weight = torch.nan_to_num(
        rotation_weight, nan=0.0, posinf=0.0, neginf=0.0
    ).clamp(0.0, 1.0)
    position_jacobian = jacobian[:, :3]
    rotation_jacobian = jacobian[:, 3:]
    position_inverse = _damped_pseudo_inverse(
        position_jacobian, position_damping
    )
    position_delta = (
        position_inverse @ position_error.unsqueeze(-1)
    ).squeeze(-1)

    joint_count = jacobian.shape[-1]
    identity = torch.eye(
        joint_count, dtype=jacobian.dtype, device=jacobian.device
    ).expand(jacobian.shape[0], -1, -1)
    position_nullspace = identity - position_inverse @ position_jacobian
    secondary_jacobian = (
        rotation_jacobian @ position_nullspace
    ) * rotation_weight[:, None, None]
    rotation_residual = (rotation_error - (
        rotation_jacobian @ position_delta.unsqueeze(-1)
    ).squeeze(-1)) * rotation_weight[:, None]
    rotation_delta = (
        _damped_pseudo_inverse(secondary_jacobian, rotation_damping)
        @ rotation_residual.unsqueeze(-1)
    ).squeeze(-1)
    return position_delta + (
        position_nullspace @ rotation_delta.unsqueeze(-1)
    ).squeeze(-1)


def task_space_velocity_command(
    position_error: torch.Tensor,
    rotation_error: torch.Tensor,
    target_position_delta: torch.Tensor,
    target_rotation_delta: torch.Tensor,
    *,
    control_dt_s: float,
    position_error_gain_s: float,
    rotation_error_gain_s: float,
    max_linear_velocity_mps: float,
    max_angular_velocity_radps: float,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Combine target feed-forward and pose feedback into a bounded twist."""

    if not math.isfinite(control_dt_s) or control_dt_s <= 0.0:
        raise ValueError("control_dt_s must be finite and positive")
    for name, value in (
        ("position_error_gain_s", position_error_gain_s),
        ("rotation_error_gain_s", rotation_error_gain_s),
        ("max_linear_velocity_mps", max_linear_velocity_mps),
        ("max_angular_velocity_radps", max_angular_velocity_radps),
    ):
        if not math.isfinite(value) or value < 0.0:
            raise ValueError(f"{name} must be finite and non-negative")
    position_error = torch.as_tensor(position_error)
    values = []
    for name, value in (
        ("rotation_error", rotation_error),
        ("target_position_delta", target_position_delta),
        ("target_rotation_delta", target_rotation_delta),
    ):
        tensor = torch.as_tensor(
            value, dtype=position_error.dtype, device=position_error.device
        )
        if tensor.shape != position_error.shape:
            raise ValueError(f"{name} must match position_error shape")
        values.append(tensor)
    if position_error.shape[-1] != 3:
        raise ValueError("task-space vectors must end in dimension 3")
    rotation_error, target_position_delta, target_rotation_delta = values
    linear = target_position_delta / control_dt_s
    linear += position_error_gain_s * position_error
    angular = target_rotation_delta / control_dt_s
    angular += rotation_error_gain_s * rotation_error
    linear = torch.nan_to_num(linear)
    angular = torch.nan_to_num(angular)
    return (
        _clamp_vector_norm(linear, max_linear_velocity_mps),
        _clamp_vector_norm(angular, max_angular_velocity_radps),
    )


def position_priority_ik_velocity(
    jacobian: torch.Tensor,
    linear_velocity: torch.Tensor,
    angular_velocity: torch.Tensor,
    *,
    position_damping: float,
    rotation_damping: float,
    rotation_weight: float | torch.Tensor = 1.0,
) -> torch.Tensor:
    """Solve translation velocity first and rotation in its nullspace."""

    jacobian = torch.as_tensor(jacobian)
    linear_velocity = torch.as_tensor(
        linear_velocity, dtype=jacobian.dtype, device=jacobian.device
    )
    angular_velocity = torch.as_tensor(
        angular_velocity, dtype=jacobian.dtype, device=jacobian.device
    )
    if jacobian.ndim != 3 or jacobian.shape[-2] != 6:
        raise ValueError("jacobian must have shape (N, 6, J)")
    if linear_velocity.shape != jacobian.shape[:1] + (3,):
        raise ValueError("linear_velocity must have shape (N, 3)")
    if angular_velocity.shape != linear_velocity.shape:
        raise ValueError("angular_velocity must have shape (N, 3)")
    weight = torch.as_tensor(
        rotation_weight, dtype=jacobian.dtype, device=jacobian.device
    )
    if weight.ndim == 0:
        weight = weight.expand(jacobian.shape[0])
    if weight.shape != (jacobian.shape[0],):
        raise ValueError("rotation_weight must be scalar or have shape (N,)")
    weight = torch.nan_to_num(weight, nan=0.0, posinf=0.0, neginf=0.0)
    weight = weight.clamp(0.0, 1.0)

    position_jacobian = jacobian[:, :3]
    rotation_jacobian = jacobian[:, 3:]
    position_inverse = _damped_pseudo_inverse(
        position_jacobian, position_damping
    )
    position_velocity = (
        position_inverse @ linear_velocity.unsqueeze(-1)
    ).squeeze(-1)
    # A damped projector is not a true nullspace projector: with practical
    # damping it lets the orientation task cancel a large part of translation.
    # The last J-3 right-singular vectors span an exact safe subspace for the
    # secondary task while retaining DLS for the primary translation solve.
    _, _, position_vh = torch.linalg.svd(
        position_jacobian, full_matrices=True
    )
    position_nullspace_basis = position_vh[:, 3:, :].transpose(-1, -2)
    secondary_jacobian = (
        rotation_jacobian @ position_nullspace_basis
    ) * weight[:, None, None]
    angular_residual = (
        angular_velocity
        - (rotation_jacobian @ position_velocity.unsqueeze(-1)).squeeze(-1)
    ) * weight[:, None]
    rotation_velocity_coordinates = (
        _damped_pseudo_inverse(secondary_jacobian, rotation_damping)
        @ angular_residual.unsqueeze(-1)
    ).squeeze(-1)
    result = position_velocity + (
        position_nullspace_basis
        @ rotation_velocity_coordinates.unsqueeze(-1)
    ).squeeze(-1)
    return torch.nan_to_num(result, nan=0.0, posinf=0.0, neginf=0.0)


def project_joint_velocity_to_nullspace(
    jacobian: torch.Tensor, joint_velocity: torch.Tensor
) -> torch.Tensor:
    """Project a secondary joint velocity into an exact task nullspace."""

    jacobian = torch.as_tensor(jacobian)
    joint_velocity = torch.as_tensor(
        joint_velocity, dtype=jacobian.dtype, device=jacobian.device
    )
    if jacobian.ndim != 3 or jacobian.shape[-2] > jacobian.shape[-1]:
        raise ValueError("jacobian must have shape (N, T, J), with T <= J")
    if joint_velocity.shape != jacobian.shape[:1] + jacobian.shape[-1:]:
        raise ValueError("joint_velocity shape must match jacobian joints")
    task_dim = jacobian.shape[-2]
    _, _, vh = torch.linalg.svd(jacobian, full_matrices=True)
    basis = vh[:, task_dim:, :].transpose(-1, -2)
    projected = basis @ (
        basis.transpose(-1, -2) @ joint_velocity.unsqueeze(-1)
    )
    return torch.nan_to_num(
        projected.squeeze(-1), nan=0.0, posinf=0.0, neginf=0.0
    )


def nullspace_posture_velocity(
    jacobian: torch.Tensor,
    joint_position: torch.Tensor,
    posture_target: torch.Tensor,
    *,
    gain_s: float,
    max_velocity_radps: float,
    damping: float,
) -> torch.Tensor:
    """Generate a bounded posture velocity outside the active EEF task."""

    if not math.isfinite(gain_s) or gain_s < 0.0:
        raise ValueError("gain_s must be finite and non-negative")
    if not math.isfinite(max_velocity_radps) or max_velocity_radps <= 0.0:
        raise ValueError("max_velocity_radps must be finite and positive")
    jacobian = torch.as_tensor(jacobian)
    joint_position = torch.as_tensor(
        joint_position, dtype=jacobian.dtype, device=jacobian.device
    )
    posture_target = torch.as_tensor(
        posture_target, dtype=jacobian.dtype, device=jacobian.device
    )
    if joint_position.shape != jacobian.shape[:1] + jacobian.shape[-1:]:
        raise ValueError("joint_position shape must match jacobian joints")
    if posture_target.shape != joint_position.shape:
        raise ValueError("posture_target shape must match joint_position")
    posture_velocity = torch.clamp(
        gain_s * (posture_target - joint_position),
        min=-max_velocity_radps,
        max=max_velocity_radps,
    )
    posture_velocity = torch.nan_to_num(posture_velocity)
    return project_joint_velocity_to_nullspace(jacobian, posture_velocity)


def joint_limit_avoidance_velocity(
    joint_position: torch.Tensor,
    soft_limits: torch.Tensor,
    *,
    limit_margin_rad: float,
    influence_distance_rad: float,
    max_velocity_radps: float,
) -> torch.Tensor:
    """Return a continuous inward velocity near either soft joint limit."""

    if limit_margin_rad < 0.0:
        raise ValueError("limit_margin_rad must be non-negative")
    if not math.isfinite(influence_distance_rad) or influence_distance_rad <= 0.0:
        raise ValueError("influence_distance_rad must be finite and positive")
    if not math.isfinite(max_velocity_radps) or max_velocity_radps < 0.0:
        raise ValueError("max_velocity_radps must be finite and non-negative")
    joint_position = torch.as_tensor(joint_position)
    soft_limits = torch.as_tensor(
        soft_limits, dtype=joint_position.dtype, device=joint_position.device
    )
    if soft_limits.shape != joint_position.shape + (2,):
        raise ValueError("soft_limits must have shape joint_position.shape + (2,)")
    lower = soft_limits[..., 0] + limit_margin_rad
    upper = soft_limits[..., 1] - limit_margin_rad
    lower_activation = torch.clamp(
        (influence_distance_rad - (joint_position - lower))
        / influence_distance_rad,
        min=0.0,
        max=1.0,
    )
    upper_activation = torch.clamp(
        (influence_distance_rad - (upper - joint_position))
        / influence_distance_rad,
        min=0.0,
        max=1.0,
    )
    velocity = max_velocity_radps * (
        lower_activation.square() - upper_activation.square()
    )
    return torch.nan_to_num(velocity)


def integrate_joint_velocity_reference(
    joint_position_reference: torch.Tensor,
    measured_joint_position: torch.Tensor,
    joint_velocity: torch.Tensor,
    soft_limits: torch.Tensor,
    *,
    control_dt_s: float,
    max_velocity_radps: float | tuple[float, ...] | torch.Tensor,
    max_tracking_error_rad: float | tuple[float, ...] | torch.Tensor,
    limit_margin_rad: float,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Uniformly limit and integrate velocity into a safe joint reference."""

    if not math.isfinite(control_dt_s) or control_dt_s <= 0.0:
        raise ValueError("control_dt_s must be finite and positive")
    if limit_margin_rad < 0.0:
        raise ValueError("limit_margin_rad must be non-negative")
    reference = torch.as_tensor(joint_position_reference)
    measured = torch.as_tensor(
        measured_joint_position, dtype=reference.dtype, device=reference.device
    )
    velocity = torch.as_tensor(
        joint_velocity, dtype=reference.dtype, device=reference.device
    )
    limits = torch.as_tensor(
        soft_limits, dtype=reference.dtype, device=reference.device
    )
    if reference.shape != measured.shape or reference.shape != velocity.shape:
        raise ValueError("reference, measured, and velocity must share shape")
    if limits.shape != reference.shape + (2,):
        raise ValueError("soft_limits must have shape reference.shape + (2,)")
    max_velocity = torch.as_tensor(
        max_velocity_radps, dtype=reference.dtype, device=reference.device
    )
    max_tracking = torch.as_tensor(
        max_tracking_error_rad, dtype=reference.dtype, device=reference.device
    )
    for name, value in (
        ("max_velocity_radps", max_velocity),
        ("max_tracking_error_rad", max_tracking),
    ):
        if value.ndim > 1 or (
            value.ndim == 1 and value.shape[0] != reference.shape[-1]
        ):
            raise ValueError(f"{name} must be scalar or match joint dimension")
    max_velocity = torch.nan_to_num(max_velocity, nan=0.0).clamp_min(0.0)
    max_tracking = torch.nan_to_num(max_tracking, nan=0.0).clamp_min(0.0)
    safe_lower = limits[..., 0] + limit_margin_rad
    safe_upper = limits[..., 1] - limit_margin_rad
    tracking_lower = torch.maximum(safe_lower, measured - max_tracking)
    tracking_upper = torch.minimum(safe_upper, measured + max_tracking)
    reference = torch.where(torch.isfinite(reference), reference, measured)
    reference = torch.maximum(torch.minimum(reference, tracking_upper), tracking_lower)
    velocity = torch.nan_to_num(
        velocity, nan=0.0, posinf=0.0, neginf=0.0
    )

    epsilon = torch.finfo(reference.dtype).eps
    speed_scale = max_velocity / torch.clamp(torch.abs(velocity), min=epsilon)
    positive_scale = (tracking_upper - reference) / torch.clamp(
        velocity * control_dt_s, min=epsilon
    )
    negative_scale = (reference - tracking_lower) / torch.clamp(
        -velocity * control_dt_s, min=epsilon
    )
    position_scale = torch.where(
        velocity > 0.0,
        positive_scale,
        torch.where(
            velocity < 0.0,
            negative_scale,
            torch.ones_like(velocity),
        ),
    )
    per_joint_scale = torch.minimum(speed_scale, position_scale)
    scale = torch.amin(per_joint_scale, dim=-1, keepdim=True)
    scale = torch.nan_to_num(scale, nan=0.0, posinf=1.0, neginf=0.0)
    scale = torch.clamp(scale, min=0.0, max=1.0)
    limited_velocity = velocity * scale
    next_reference = reference + limited_velocity * control_dt_s
    next_reference = torch.maximum(
        torch.minimum(next_reference, safe_upper), safe_lower
    )
    return next_reference, limited_velocity


def _check_pose(pose: torch.Tensor, name: str) -> torch.Tensor:
    value = torch.as_tensor(pose)
    if value.shape[-2:] != (4, 4):
        raise ValueError(f"{name} must end in shape (4, 4)")
    if not bool(torch.all(torch.isfinite(value))):
        raise ValueError(f"{name} must be finite")
    return value


def nullspace_posture_delta(
    jacobian: torch.Tensor,
    joint_position: torch.Tensor,
    posture_target: torch.Tensor,
    *,
    gain: float,
    max_step_rad: float,
    damping: float = 1.0e-6,
) -> torch.Tensor:
    """Return a joint-centering step projected outside the 6D EEF task."""

    jacobian = torch.as_tensor(jacobian)
    joint_position = torch.as_tensor(
        joint_position, dtype=jacobian.dtype, device=jacobian.device
    )
    posture_target = torch.as_tensor(
        posture_target, dtype=jacobian.dtype, device=jacobian.device
    )
    if jacobian.ndim != 3 or not 1 <= jacobian.shape[-2] <= 6:
        raise ValueError("jacobian must have shape (N, T, J), with 1 <= T <= 6")
    if joint_position.shape != jacobian.shape[:1] + jacobian.shape[-1:]:
        raise ValueError("joint_position shape must match jacobian joints")
    if posture_target.shape != joint_position.shape:
        raise ValueError("posture_target shape must match joint_position")
    if not 0.0 < gain <= 1.0:
        raise ValueError("gain must be in (0, 1]")
    if max_step_rad <= 0.0:
        raise ValueError("max_step_rad must be positive")
    if damping <= 0.0:
        raise ValueError("damping must be positive")

    jacobian_pinv = _damped_pseudo_inverse(jacobian, damping)
    identity = torch.eye(
        jacobian.shape[-1], dtype=jacobian.dtype, device=jacobian.device
    ).expand(jacobian.shape[0], -1, -1)
    nullspace = identity - jacobian_pinv @ jacobian
    posture_error = torch.clamp(
        gain * (posture_target - joint_position),
        min=-max_step_rad,
        max=max_step_rad,
    )
    return (nullspace @ posture_error.unsqueeze(-1)).squeeze(-1)


def limit_joint_position_target(
    candidate: torch.Tensor,
    current: torch.Tensor,
    soft_limits: torch.Tensor,
    *,
    max_step_rad: float | tuple[float, ...] | torch.Tensor,
    limit_margin_rad: float,
) -> torch.Tensor:
    """Bound an IK target to finite, joint-safe, per-control-step motion."""

    candidate = torch.as_tensor(candidate)
    current = torch.as_tensor(
        current, dtype=candidate.dtype, device=candidate.device
    )
    soft_limits = torch.as_tensor(
        soft_limits, dtype=candidate.dtype, device=candidate.device
    )
    if candidate.shape != current.shape:
        raise ValueError("candidate and current must have the same shape")
    if soft_limits.shape != candidate.shape + (2,):
        raise ValueError("soft_limits must have shape candidate.shape + (2,)")
    max_step = torch.as_tensor(
        max_step_rad, dtype=candidate.dtype, device=candidate.device
    )
    if max_step.ndim > 1 or (
        max_step.ndim == 1 and max_step.shape[0] != candidate.shape[-1]
    ):
        raise ValueError("max_step_rad must be scalar or match the joint dimension")
    if not bool(torch.all(torch.isfinite(max_step))) or bool(torch.any(max_step <= 0.0)):
        raise ValueError("max_step_rad must be finite and positive")
    if limit_margin_rad < 0.0:
        raise ValueError("limit_margin_rad must be non-negative")
    lower = soft_limits[..., 0] + limit_margin_rad
    upper = soft_limits[..., 1] - limit_margin_rad
    finite_candidate = torch.where(torch.isfinite(candidate), candidate, current)
    bounded_candidate = torch.maximum(torch.minimum(finite_candidate, upper), lower)
    delta = bounded_candidate - current
    ratios = max_step / torch.clamp(torch.abs(delta), min=1.0e-12)
    step_scale = torch.clamp(torch.amin(ratios, dim=-1, keepdim=True), max=1.0)
    return current + delta * step_scale


def joint_velocity_feedforward(
    position_target: torch.Tensor,
    current_position: torch.Tensor,
    *,
    control_dt_s: float,
    gain: float | tuple[float, ...] | torch.Tensor,
    max_velocity_radps: float | tuple[float, ...] | torch.Tensor,
) -> torch.Tensor:
    """Turn a bounded position step into a bounded PD velocity target.

    Isaac/PhysX implicit joint drives use both position and velocity targets.
    Supplying only a moving position target leaves the velocity target at zero,
    so the damping term opposes teleoperation motion. This feed-forward term
    follows the already joint-limited IK step and remains independently capped.
    """

    position_target = torch.as_tensor(position_target)
    current_position = torch.as_tensor(
        current_position,
        dtype=position_target.dtype,
        device=position_target.device,
    )
    if position_target.shape != current_position.shape:
        raise ValueError(
            "position_target and current_position must have the same shape"
        )
    if not math.isfinite(control_dt_s) or control_dt_s <= 0.0:
        raise ValueError("control_dt_s must be finite and positive")

    gain_value = torch.as_tensor(
        gain, dtype=position_target.dtype, device=position_target.device
    )
    max_velocity = torch.as_tensor(
        max_velocity_radps,
        dtype=position_target.dtype,
        device=position_target.device,
    )
    for name, value in (
        ("gain", gain_value),
        ("max_velocity_radps", max_velocity),
    ):
        if value.ndim > 1 or (
            value.ndim == 1 and value.shape[0] != position_target.shape[-1]
        ):
            raise ValueError(f"{name} must be scalar or match the joint dimension")
        if not bool(torch.all(torch.isfinite(value))):
            raise ValueError(f"{name} must be finite")
    if bool(torch.any(gain_value < 0.0)):
        raise ValueError("gain must be non-negative")
    if bool(torch.any(max_velocity <= 0.0)):
        raise ValueError("max_velocity_radps must be positive")

    velocity_target = (
        gain_value * (position_target - current_position) / control_dt_s
    )
    return torch.clamp(
        velocity_target,
        min=-max_velocity,
        max=max_velocity,
    )


def _skew(axis_angle: torch.Tensor) -> torch.Tensor:
    x, y, z = axis_angle.unbind(dim=-1)
    zero = torch.zeros_like(x)
    return torch.stack(
        (zero, -z, y, z, zero, -x, -y, x, zero), dim=-1
    ).reshape(axis_angle.shape[:-1] + (3, 3))


def axis_angle_to_matrix(axis_angle: torch.Tensor) -> torch.Tensor:
    vector = torch.as_tensor(axis_angle)
    if vector.shape[-1] != 3:
        raise ValueError("axis_angle must end in shape (3,)")
    theta2 = torch.sum(vector * vector, dim=-1, keepdim=True)
    theta = torch.sqrt(theta2)
    small = theta2 < 1.0e-8
    a = torch.where(
        small,
        1.0 - theta2 / 6.0 + theta2 * theta2 / 120.0,
        torch.sin(theta) / torch.clamp(theta, min=1.0e-12),
    )
    b = torch.where(
        small,
        0.5 - theta2 / 24.0 + theta2 * theta2 / 720.0,
        (1.0 - torch.cos(theta)) / torch.clamp(theta2, min=1.0e-12),
    )
    skew = _skew(vector)
    identity = torch.eye(3, dtype=vector.dtype, device=vector.device)
    identity = identity.expand(vector.shape[:-1] + (3, 3))
    return identity + a[..., None] * skew + b[..., None] * (skew @ skew)


def matrix_to_axis_angle(rotation: torch.Tensor) -> torch.Tensor:
    matrix = torch.as_tensor(rotation)
    if matrix.shape[-2:] != (3, 3):
        raise ValueError("rotation must end in shape (3, 3)")
    m00, m11, m22 = matrix[..., 0, 0], matrix[..., 1, 1], matrix[..., 2, 2]
    qw = 0.5 * torch.sqrt(torch.clamp(1.0 + m00 + m11 + m22, min=0.0))
    qx = 0.5 * torch.copysign(
        torch.sqrt(torch.clamp(1.0 + m00 - m11 - m22, min=0.0)),
        matrix[..., 2, 1] - matrix[..., 1, 2],
    )
    qy = 0.5 * torch.copysign(
        torch.sqrt(torch.clamp(1.0 - m00 + m11 - m22, min=0.0)),
        matrix[..., 0, 2] - matrix[..., 2, 0],
    )
    qz = 0.5 * torch.copysign(
        torch.sqrt(torch.clamp(1.0 - m00 - m11 + m22, min=0.0)),
        matrix[..., 1, 0] - matrix[..., 0, 1],
    )
    quaternion = torch.stack((qw, qx, qy, qz), dim=-1)
    quaternion = quaternion / torch.clamp(
        torch.linalg.vector_norm(quaternion, dim=-1, keepdim=True), min=1.0e-12
    )
    quaternion = torch.where(quaternion[..., :1] < 0.0, -quaternion, quaternion)
    xyz = quaternion[..., 1:]
    xyz_norm = torch.linalg.vector_norm(xyz, dim=-1, keepdim=True)
    angle = 2.0 * torch.atan2(xyz_norm, quaternion[..., :1])
    return torch.where(
        xyz_norm < 1.0e-8,
        2.0 * xyz,
        xyz * angle / torch.clamp(xyz_norm, min=1.0e-12),
    )


def target_pose_to_action(
    current_pose: torch.Tensor,
    target_pose: torch.Tensor,
    gripper_action: torch.Tensor | float,
    *,
    noise_scale: float | torch.Tensor | None = None,
) -> torch.Tensor:
    """Mirror the Isaac Lab 2.3.2 IK-relative Mimic target conversion."""

    current = _check_pose(current_pose, "current_pose")
    target = _check_pose(target_pose, "target_pose").to(
        dtype=current.dtype, device=current.device
    )
    if current.shape != target.shape:
        raise ValueError("current_pose and target_pose must have the same shape")
    delta_position = target[..., :3, 3] - current[..., :3, 3]
    delta_rotation = target[..., :3, :3] @ current[..., :3, :3].transpose(-1, -2)
    pose_action = torch.cat(
        (delta_position, matrix_to_axis_angle(delta_rotation)), dim=-1
    )
    if noise_scale is not None:
        scale = torch.as_tensor(
            noise_scale, dtype=pose_action.dtype, device=pose_action.device
        )
        pose_action = pose_action + scale * torch.randn_like(pose_action)
        pose_action = torch.clamp(pose_action, -1.0, 1.0)
    gripper = torch.as_tensor(
        gripper_action, dtype=pose_action.dtype, device=pose_action.device
    )
    expected = pose_action.shape[:-1] + (1,)
    if gripper.ndim == 0:
        gripper = gripper.expand(expected)
    elif gripper.shape == pose_action.shape[:-1]:
        gripper = gripper.unsqueeze(-1)
    elif gripper.shape != expected:
        raise ValueError(f"gripper_action must broadcast to {expected}")
    return torch.cat((pose_action, gripper), dim=-1)


def action_to_target_pose(current_pose: torch.Tensor, action: torch.Tensor) -> torch.Tensor:
    current = _check_pose(current_pose, "current_pose")
    command = torch.as_tensor(action, dtype=current.dtype, device=current.device)
    if command.shape[-1] != ACTION_DIM:
        raise ValueError(f"action must end in shape ({ACTION_DIM},)")
    if command.shape[:-1] != current.shape[:-2]:
        raise ValueError("action batch dimensions must match current_pose")
    target = current.clone()
    target[..., :3, 3] = current[..., :3, 3] + command[..., :3]
    target[..., :3, :3] = (
        axis_angle_to_matrix(command[..., 3:6]) @ current[..., :3, :3]
    )
    return target


def actions_to_gripper_actions(actions: torch.Tensor) -> torch.Tensor:
    command = torch.as_tensor(actions)
    if command.shape[-1] != ACTION_DIM:
        raise ValueError(f"actions must end in shape ({ACTION_DIM},)")
    return command[..., -1:]
