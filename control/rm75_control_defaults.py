"""Shared RM75 control defaults for the simulation and ROS adapters."""

from __future__ import annotations

from .rm75_controller_core import JointLimit, Rm75ControllerConfig


JOINT_NAMES = (
    "joint1",
    "joint2",
    "joint3",
    "joint4",
    "joint5",
    "joint6",
    "joint7",
    "gripper_joint",
)
DEFAULT_LOWER = (-3.1, -2.268, -3.1, -2.355, -3.1, -2.233, -6.28, 0.0)
DEFAULT_UPPER = (3.1, 2.268, 3.1, 2.355, 3.1, 2.233, 6.28, 1.0)
DEFAULT_MAX_VELOCITY = (3.14, 3.14, 3.92, 3.92, 3.92, 3.92, 3.92, 3.141592654)
# These are conservative controller safety defaults, not RealMan torque/servo limits.
DEFAULT_MAX_ACCELERATION = (6.0, 6.0, 8.0, 8.0, 8.0, 8.0, 8.0, 12.0)


def default_controller_config(
    *,
    watchdog_timeout_s: float = 0.20,
    max_step_s: float = 0.05,
) -> Rm75ControllerConfig:
    """Build the common eight-DOF RM75 position-target configuration."""

    limits = {
        name: JointLimit(
            DEFAULT_LOWER[index],
            DEFAULT_UPPER[index],
            DEFAULT_MAX_VELOCITY[index],
            DEFAULT_MAX_ACCELERATION[index],
        )
        for index, name in enumerate(JOINT_NAMES)
    }
    return Rm75ControllerConfig(
        joint_names=JOINT_NAMES,
        limits=limits,
        watchdog_timeout_s=watchdog_timeout_s,
        max_step_s=max_step_s,
    )
