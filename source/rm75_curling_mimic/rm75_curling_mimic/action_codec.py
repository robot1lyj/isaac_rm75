"""Seven-dimensional relative EEF pose plus gripper action codec."""

from __future__ import annotations

import torch


ACTION_DIM = 7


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
) -> torch.Tensor:
    """Return a joint-centering step projected outside the 6D EEF task."""

    jacobian = torch.as_tensor(jacobian)
    joint_position = torch.as_tensor(
        joint_position, dtype=jacobian.dtype, device=jacobian.device
    )
    posture_target = torch.as_tensor(
        posture_target, dtype=jacobian.dtype, device=jacobian.device
    )
    if jacobian.ndim != 3 or jacobian.shape[-2] != 6:
        raise ValueError("jacobian must have shape (N, 6, J)")
    if joint_position.shape != jacobian.shape[:1] + jacobian.shape[-1:]:
        raise ValueError("joint_position shape must match jacobian joints")
    if posture_target.shape != joint_position.shape:
        raise ValueError("posture_target shape must match joint_position")
    if not 0.0 < gain <= 1.0:
        raise ValueError("gain must be in (0, 1]")
    if max_step_rad <= 0.0:
        raise ValueError("max_step_rad must be positive")

    jacobian_pinv = torch.linalg.pinv(jacobian)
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
    max_step_rad: float,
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
    if max_step_rad <= 0.0:
        raise ValueError("max_step_rad must be positive")
    if limit_margin_rad < 0.0:
        raise ValueError("limit_margin_rad must be non-negative")
    lower = soft_limits[..., 0] + limit_margin_rad
    upper = soft_limits[..., 1] - limit_margin_rad
    finite_candidate = torch.where(torch.isfinite(candidate), candidate, current)
    bounded_candidate = torch.maximum(torch.minimum(finite_candidate, upper), lower)
    return current + torch.clamp(
        bounded_candidate - current,
        min=-max_step_rad,
        max=max_step_rad,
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
