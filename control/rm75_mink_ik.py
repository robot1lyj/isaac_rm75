"""RM75 Mink differential-IK adapter, independent of Isaac Sim and hardware.

The runtime import of :mod:`mink` is intentionally lazy.  This keeps model and
pose-contract tests runnable in the current FASIM image, where the ROS bridge is
present but Mink is not installed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from .rm75_control_defaults import DEFAULT_MAX_VELOCITY, JOINT_NAMES


ARM_JOINT_NAMES = JOINT_NAMES[:7]
GRIPPER_JOINT_NAME = JOINT_NAMES[7]
DEFAULT_URDF = Path(__file__).resolve().parents[1] / "models/rm75_scout_planning/rm75_scout_planning.urdf"
DEFAULT_TOOL_OFFSET_XYZ = (0.0, 0.0, 0.0735)


def _finite_vector(values: Sequence[float], size: int, field: str) -> np.ndarray:
    vector = np.asarray(values, dtype=float).reshape(-1)
    if vector.size != size:
        raise ValueError(f"{field} must contain {size} values, got {vector.size}")
    if not np.all(np.isfinite(vector)):
        raise ValueError(f"{field} must contain only finite values")
    return vector


def pose_to_matrix(position_xyz: Sequence[float], quaternion_xyzw: Sequence[float]) -> np.ndarray:
    """Convert a ROS xyzw pose to a normalized homogeneous matrix."""

    position = _finite_vector(position_xyz, 3, "position_xyz")
    quaternion = _finite_vector(quaternion_xyzw, 4, "quaternion_xyzw")
    norm = float(np.linalg.norm(quaternion))
    if norm <= 1e-12:
        raise ValueError("quaternion_xyzw must have a non-zero norm")
    x, y, z, w = quaternion / norm
    matrix = np.eye(4, dtype=float)
    matrix[:3, :3] = np.array(
        [
            [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)],
            [2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
            [2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)],
        ]
    )
    matrix[:3, 3] = position
    return matrix


def matrix_to_pose(matrix: np.ndarray) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """Convert a finite homogeneous matrix to ROS position and xyzw quaternion."""

    transform = np.asarray(matrix, dtype=float)
    if transform.shape != (4, 4) or not np.all(np.isfinite(transform)):
        raise ValueError("matrix must be a finite 4x4 transform")
    rotation = transform[:3, :3]
    trace = float(np.trace(rotation))
    if trace > 0.0:
        scale = np.sqrt(trace + 1.0) * 2.0
        quaternion = np.array(
            [
                (rotation[2, 1] - rotation[1, 2]) / scale,
                (rotation[0, 2] - rotation[2, 0]) / scale,
                (rotation[1, 0] - rotation[0, 1]) / scale,
                0.25 * scale,
            ]
        )
    else:
        index = int(np.argmax(np.diag(rotation)))
        if index == 0:
            scale = np.sqrt(max(1e-12, 1.0 + rotation[0, 0] - rotation[1, 1] - rotation[2, 2])) * 2.0
            quaternion = np.array(
                [
                    0.25 * scale,
                    (rotation[0, 1] + rotation[1, 0]) / scale,
                    (rotation[0, 2] + rotation[2, 0]) / scale,
                    (rotation[2, 1] - rotation[1, 2]) / scale,
                ]
            )
        elif index == 1:
            scale = np.sqrt(max(1e-12, 1.0 + rotation[1, 1] - rotation[0, 0] - rotation[2, 2])) * 2.0
            quaternion = np.array(
                [
                    (rotation[0, 1] + rotation[1, 0]) / scale,
                    0.25 * scale,
                    (rotation[1, 2] + rotation[2, 1]) / scale,
                    (rotation[0, 2] - rotation[2, 0]) / scale,
                ]
            )
        else:
            scale = np.sqrt(max(1e-12, 1.0 + rotation[2, 2] - rotation[0, 0] - rotation[1, 1])) * 2.0
            quaternion = np.array(
                [
                    (rotation[0, 2] + rotation[2, 0]) / scale,
                    (rotation[1, 2] + rotation[2, 1]) / scale,
                    0.25 * scale,
                    (rotation[1, 0] - rotation[0, 1]) / scale,
                ]
            )
    quaternion /= np.linalg.norm(quaternion)
    return (
        tuple(float(value) for value in transform[:3, 3]),
        tuple(float(value) for value in quaternion),
    )


def tool_target_to_ee_target(
    tool_target_matrix: np.ndarray,
    tool_offset_xyz: Sequence[float] = DEFAULT_TOOL_OFFSET_XYZ,
) -> np.ndarray:
    """Convert a desired tool0 pose to the MuJoCo `link7` frame pose.

    The planning URDF has a fixed `link7_to_tool0` transform.  MuJoCo's URDF
    importer folds fixed links, so the task frame is `link7`; composing the
    inverse fixed transform here preserves the intended tool pose.
    """

    target = np.asarray(tool_target_matrix, dtype=float)
    if target.shape != (4, 4) or not np.all(np.isfinite(target)):
        raise ValueError("tool_target_matrix must be a finite 4x4 matrix")
    offset = np.eye(4, dtype=float)
    offset[:3, 3] = _finite_vector(tool_offset_xyz, 3, "tool_offset_xyz")
    return target @ np.linalg.inv(offset)


@dataclass(frozen=True)
class Rm75MinkConfig:
    """Mink model/task settings that do not depend on ROS or Isaac Sim."""

    urdf_path: Path = DEFAULT_URDF
    base_frame: str = "base_footprint"
    joint_names: tuple[str, ...] = ARM_JOINT_NAMES
    gripper_joint_name: str = GRIPPER_JOINT_NAME
    ee_frame: str = "link7"
    ee_frame_type: str = "body"
    tool_offset_xyz: tuple[float, float, float] = DEFAULT_TOOL_OFFSET_XYZ
    dt: float = 1.0 / 90.0
    solver: str = "daqp"
    damping: float = 1e-5
    position_cost: float = 1.0
    orientation_cost: float = 0.1
    posture_cost: float = 5e-3
    max_velocities: Mapping[str, float] = field(
        default_factory=lambda: {
            name: float(DEFAULT_MAX_VELOCITY[index])
            for index, name in enumerate(ARM_JOINT_NAMES)
        }
    )

    def __post_init__(self) -> None:
        if tuple(self.joint_names) != ARM_JOINT_NAMES:
            raise ValueError(f"joint_names must be {ARM_JOINT_NAMES!r}")
        if not self.base_frame:
            raise ValueError("base_frame must not be empty")
        if self.ee_frame_type not in {"body", "site"}:
            raise ValueError("ee_frame_type must be 'body' or 'site'")
        if self.dt <= 0.0 or self.damping < 0.0:
            raise ValueError("dt must be positive and damping must be non-negative")
        if self.position_cost <= 0.0 or self.orientation_cost < 0.0 or self.posture_cost < 0.0:
            raise ValueError("invalid Mink task cost")
        _finite_vector(self.tool_offset_xyz, 3, "tool_offset_xyz")
        if set(self.max_velocities) != set(ARM_JOINT_NAMES):
            raise ValueError("max_velocities must contain exactly the seven arm joints")
        if any(float(value) <= 0.0 or not np.isfinite(float(value)) for value in self.max_velocities.values()):
            raise ValueError("max_velocities must be finite and positive")


@dataclass(frozen=True)
class Rm75MinkSolution:
    joint_names: tuple[str, ...]
    positions: tuple[float, ...]
    velocities: tuple[float, ...]
    position_error_m: float
    orientation_error_rad: float


class Rm75MinkRuntime:
    """One-arm Mink differential IK runtime.

    Instantiate this only in a ROS process that has compatible ``mujoco`` and
    ``mink`` wheels.  Isaac Sim is deliberately not imported here.
    """

    def __init__(self, config: Rm75MinkConfig = Rm75MinkConfig()) -> None:
        try:
            import mujoco
        except ImportError as error:  # pragma: no cover - dependency gate
            raise RuntimeError("RM75 Mink requires the mujoco Python package") from error
        try:
            import mink
        except ImportError as error:  # pragma: no cover - dependency gate
            raise RuntimeError(
                "RM75 Mink requires the mink Python package; FASIM currently does not include it"
            ) from error

        self.config = config
        self.mujoco = mujoco
        self.mink = mink
        self.model = mujoco.MjModel.from_xml_path(str(config.urdf_path))
        self.configuration = mink.Configuration(self.model)
        self._joint_ids = np.asarray(
            [mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, name) for name in config.joint_names],
            dtype=int,
        )
        if np.any(self._joint_ids < 0):
            missing = [name for name, joint_id in zip(config.joint_names, self._joint_ids) if joint_id < 0]
            raise ValueError(f"Mink model is missing joints: {missing}")
        object_type = mujoco.mjtObj.mjOBJ_BODY if config.ee_frame_type == "body" else mujoco.mjtObj.mjOBJ_SITE
        if mujoco.mj_name2id(self.model, object_type, config.ee_frame) < 0:
            raise ValueError(f"Mink model is missing {config.ee_frame_type} frame {config.ee_frame!r}")
        self._ee_object_id = mujoco.mj_name2id(
            self.model, object_type, config.ee_frame
        )
        self._qpos_ids = np.asarray(self.model.jnt_qposadr[self._joint_ids], dtype=int)
        self._dof_ids = np.asarray(self.model.jnt_dofadr[self._joint_ids], dtype=int)
        self._gripper_joint_id = mujoco.mj_name2id(
            self.model, mujoco.mjtObj.mjOBJ_JOINT, config.gripper_joint_name
        )

        self.ee_task = mink.FrameTask(
            frame_name=config.ee_frame,
            frame_type=config.ee_frame_type,
            position_cost=config.position_cost,
            orientation_cost=config.orientation_cost,
        )
        self.posture_task = mink.PostureTask(self.model, cost=config.posture_cost)
        self.tasks = [self.ee_task, self.posture_task]
        self.limits = [
            mink.ConfigurationLimit(self.model),
            mink.VelocityLimit(self.model, dict(config.max_velocities)),
        ]
        self._last_solution = np.asarray(self.configuration.q, dtype=float).copy()
        self._last_measured = self._last_solution.copy()
        self._measured_data = mujoco.MjData(self.model)
        self._set_configuration(self._last_solution)
        self._update_measured_fk()

    def _update_measured_fk(self) -> None:
        self._measured_data.qpos[:] = self._last_measured
        self.mujoco.mj_forward(self.model, self._measured_data)

    def _set_configuration(self, q: Sequence[float]) -> None:
        q_array = _finite_vector(q, self.model.nq, "q")
        self.configuration.update(q_array)
        self.posture_task.set_target_from_configuration(self.configuration)
        self._last_solution = q_array.copy()

    def update_measured(self, measured: Mapping[str, float], *, reset_seed: bool = False) -> None:
        """Record hardware state; reset the IK seed only when the target stream is idle."""

        q = self._last_measured.copy()
        for name, value in measured.items():
            joint_id = self.mujoco.mj_name2id(self.model, self.mujoco.mjtObj.mjOBJ_JOINT, name)
            if joint_id >= 0:
                q[int(self.model.jnt_qposadr[joint_id])] = float(value)
        if not np.all(np.isfinite(q)):
            raise ValueError("measured joint state contains non-finite values")
        self._last_measured = q
        self._update_measured_fk()
        if reset_seed:
            self._set_configuration(q)

    def measured_tool_pose(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """Return the measured tool pose in ``base_frame`` from planning FK."""

        if self.config.ee_frame_type == "body":
            position = self._measured_data.xpos[self._ee_object_id]
            rotation = self._measured_data.xmat[self._ee_object_id].reshape(3, 3)
        else:
            position = self._measured_data.site_xpos[self._ee_object_id]
            rotation = self._measured_data.site_xmat[self._ee_object_id].reshape(3, 3)
        ee_transform = np.eye(4, dtype=float)
        ee_transform[:3, :3] = rotation
        ee_transform[:3, 3] = position
        tool_transform = np.eye(4, dtype=float)
        tool_transform[:3, 3] = np.asarray(self.config.tool_offset_xyz, dtype=float)
        return matrix_to_pose(ee_transform @ tool_transform)

    def solve(
        self,
        position_xyz: Sequence[float],
        quaternion_xyzw: Sequence[float],
        *,
        dt: float | None = None,
    ) -> Rm75MinkSolution:
        step_dt = self.config.dt if dt is None else float(dt)
        if step_dt <= 0.0 or not np.isfinite(step_dt):
            raise ValueError("dt must be finite and positive")
        target_tool = pose_to_matrix(position_xyz, quaternion_xyzw)
        target_ee = tool_target_to_ee_target(target_tool, self.config.tool_offset_xyz)
        self.ee_task.set_target(self.mink.SE3.from_matrix(target_ee))
        self.posture_task.set_target_from_configuration(self.configuration)
        velocity = np.asarray(
            self.mink.solve_ik(
                self.configuration,
                self.tasks,
                step_dt,
                self.config.solver,
                damping=self.config.damping,
                limits=self.limits,
            ),
            dtype=float,
        )
        # The gripper is a separate actuator; never let its null-space DOF move
        # as a side effect of arm pose IK.
        for dof in range(self.model.nv):
            if dof not in set(self._dof_ids.tolist()):
                velocity[dof] = 0.0
        self.configuration.integrate_inplace(velocity, step_dt)
        q = np.asarray(self.configuration.q, dtype=float)
        self._last_solution = q.copy()
        error = np.asarray(self.ee_task.compute_error(self.configuration), dtype=float)
        return Rm75MinkSolution(
            joint_names=tuple(self.config.joint_names),
            positions=tuple(float(q[index]) for index in self._qpos_ids),
            velocities=tuple(float(velocity[index]) for index in self._dof_ids),
            position_error_m=float(np.linalg.norm(error[:3])),
            orientation_error_rad=float(np.linalg.norm(error[3:])),
        )
