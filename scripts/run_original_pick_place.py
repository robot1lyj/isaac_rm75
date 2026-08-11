"""Run a scripted apple pick-and-place in the untouched FaSim RM75 scene."""

from __future__ import annotations

import argparse
import json
import traceback
from pathlib import Path

import numpy as np
from PIL import Image

from isaacsim import SimulationApp


SCENE = "/workspace/FaSim-Isaac/robots/manipulators/Realman_RM75/env/grasp_fruits.usd"
ROBOT_PATH = "/World/RM75_aidal"
GRIPPER_BASE_PATH = f"{ROBOT_PATH}/Inspire_EG2_4C2/gripper_base"
LEFT_PAD_PATH = f"{ROBOT_PATH}/Inspire_EG2_4C2/left_pad"
RIGHT_PAD_PATH = f"{ROBOT_PATH}/Inspire_EG2_4C2/right_pad"
APPLE_PATH = "/World/grasp_fruits/apple/apple/apple"
CAMERA_PATH = "/World/grasp_fruits/empty/global_camera"
ARM_DOF_NAMES = tuple(f"joint{index}" for index in range(1, 8))
GRIPPER_DOF_NAME = "gripper_joint"
GRIPPER_OPEN = 0.82
GRIPPER_CLOSED = 0.0
PLACE_POSITION = np.array((-0.05, -0.18, 0.91), dtype=np.float64)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir",
        default="/workspace/FaSim-Isaac/outputs/original_rm75_pick_place",
    )
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    return parser.parse_args()


ARGS = parse_args()
APP = SimulationApp(
    {
        "headless": True,
        "width": ARGS.width,
        "height": ARGS.height,
    }
)


try:
    import omni.timeline
    import omni.usd
    from isaacsim.core.prims import Articulation
    from isaacsim.sensors.camera import Camera
    from pxr import Gf, Sdf, UsdGeom, UsdPhysics

    output_dir = Path(ARGS.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    context = omni.usd.get_context()
    context.open_stage(SCENE)
    for update_count in range(2000):
        APP.update()
        if update_count >= 5 and context.get_stage_loading_status()[2] == 0:
            break
    else:
        raise TimeoutError("original FaSim scene did not finish loading")

    stage = context.get_stage()
    stage.Load()
    for _ in range(30):
        APP.update()

    if stage.GetPrimAtPath("/World/RM75_OmniPicker").IsValid():
        raise RuntimeError("modified RM75 + OmniPicker scene must not be loaded")

    required_paths = (
        ROBOT_PATH,
        GRIPPER_BASE_PATH,
        LEFT_PAD_PATH,
        RIGHT_PAD_PATH,
        APPLE_PATH,
        CAMERA_PATH,
    )
    missing = [path for path in required_paths if not stage.GetPrimAtPath(path).IsValid()]
    if missing:
        raise RuntimeError(f"original scene is missing required prims: {missing}")

    camera = Camera(
        prim_path=CAMERA_PATH,
        name="original_fasim_global_camera",
        resolution=(ARGS.width, ARGS.height),
    )
    camera.initialize()

    timeline = omni.timeline.get_timeline_interface()
    timeline.play()
    for _ in range(60):
        APP.update()

    robot = Articulation(prim_paths_expr=ROBOT_PATH, name="original_rm75")
    robot.initialize()
    expected_dofs = list(ARM_DOF_NAMES) + [GRIPPER_DOF_NAME]
    if robot.dof_names[:8] != expected_dofs:
        raise RuntimeError(
            f"unexpected leading DOFs: {robot.dof_names[:8]} != {expected_dofs}"
        )

    arm_indices = np.array(
        [robot.get_dof_index(name) for name in ARM_DOF_NAMES], dtype=np.int64
    )
    gripper_index = robot.get_dof_index(GRIPPER_DOF_NAME)
    gripper_indices = np.array([gripper_index], dtype=np.int64)
    robot.set_max_efforts(
        np.array([[100.0]], dtype=np.float32),
        joint_indices=gripper_indices,
    )
    robot.set_gains(
        kps=np.array([[500.0]], dtype=np.float32),
        kds=np.array([[25.0]], dtype=np.float32),
        joint_indices=gripper_indices,
    )
    gripper_link_index = robot.get_link_index("gripper_base")
    jacobian_index = gripper_link_index - 1
    joint_limits = np.asarray(robot.get_dof_limits())[0, arm_indices]

    def world_pose(path: str) -> tuple[np.ndarray, np.ndarray]:
        matrix = UsdGeom.XformCache().GetLocalToWorldTransform(
            stage.GetPrimAtPath(path)
        )
        position = np.asarray(tuple(matrix.ExtractTranslation()), dtype=np.float64)
        quaternion = matrix.ExtractRotationQuat()
        w = float(quaternion.GetReal())
        x, y, z = (float(value) for value in quaternion.GetImaginary())
        norm = np.linalg.norm((w, x, y, z))
        w, x, y, z = (value / norm for value in (w, x, y, z))
        rotation = np.array(
            (
                (1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
                (2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
                (2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)),
            ),
            dtype=np.float64,
        )
        return position, rotation

    def tcp_position() -> np.ndarray:
        left, _ = world_pose(LEFT_PAD_PATH)
        right, _ = world_pose(RIGHT_PAD_PATH)
        return (left + right) * 0.5

    def capture(name: str) -> Path:
        for _ in range(8):
            APP.update()
        rgba = camera.get_rgba()
        if rgba is None or np.asarray(rgba).size == 0:
            raise RuntimeError(f"camera returned no pixels for {name}")
        pixels = np.asarray(rgba)
        if pixels.dtype != np.uint8:
            if np.nanmax(pixels) <= 1.0:
                pixels = pixels * 255.0
            pixels = np.clip(pixels, 0, 255).astype(np.uint8)
        path = output_dir / f"{name}.png"
        Image.fromarray(pixels[:, :, :3]).save(path)
        print(f"ORIGINAL_PICK_PLACE_CAPTURE {name} {path}", flush=True)
        return path

    def command_gripper(target: float, steps: int = 180) -> None:
        values = np.array([[target]], dtype=np.float32)
        for _ in range(steps):
            robot.set_joint_position_targets(
                values,
                joint_indices=gripper_indices,
            )
            APP.update()

    def orientation_error(target: np.ndarray, current: np.ndarray) -> np.ndarray:
        delta = target @ current.T
        return 0.5 * np.array(
            (
                delta[2, 1] - delta[1, 2],
                delta[0, 2] - delta[2, 0],
                delta[1, 0] - delta[0, 1],
            ),
            dtype=np.float64,
        )

    def rotation_matrix_to_quaternion(rotation: np.ndarray) -> tuple[float, ...]:
        trace = float(np.trace(rotation))
        if trace > 0.0:
            scale = np.sqrt(trace + 1.0) * 2.0
            w = 0.25 * scale
            x = (rotation[2, 1] - rotation[1, 2]) / scale
            y = (rotation[0, 2] - rotation[2, 0]) / scale
            z = (rotation[1, 0] - rotation[0, 1]) / scale
        else:
            index = int(np.argmax(np.diag(rotation)))
            if index == 0:
                scale = np.sqrt(1.0 + rotation[0, 0] - rotation[1, 1] - rotation[2, 2]) * 2.0
                w = (rotation[2, 1] - rotation[1, 2]) / scale
                x = 0.25 * scale
                y = (rotation[0, 1] + rotation[1, 0]) / scale
                z = (rotation[0, 2] + rotation[2, 0]) / scale
            elif index == 1:
                scale = np.sqrt(1.0 + rotation[1, 1] - rotation[0, 0] - rotation[2, 2]) * 2.0
                w = (rotation[0, 2] - rotation[2, 0]) / scale
                x = (rotation[0, 1] + rotation[1, 0]) / scale
                y = 0.25 * scale
                z = (rotation[1, 2] + rotation[2, 1]) / scale
            else:
                scale = np.sqrt(1.0 + rotation[2, 2] - rotation[0, 0] - rotation[1, 1]) * 2.0
                w = (rotation[1, 0] - rotation[0, 1]) / scale
                x = (rotation[0, 2] + rotation[2, 0]) / scale
                y = (rotation[1, 2] + rotation[2, 1]) / scale
                z = 0.25 * scale
        quaternion = np.array((w, x, y, z), dtype=np.float64)
        quaternion /= np.linalg.norm(quaternion)
        return tuple(float(value) for value in quaternion)

    def attach_apple() -> UsdPhysics.FixedJoint:
        base_position, base_rotation = world_pose(GRIPPER_BASE_PATH)
        apple_position, apple_rotation = world_pose(APPLE_PATH)
        local_position = base_rotation.T @ (apple_position - base_position)
        local_rotation = base_rotation.T @ apple_rotation
        w, x, y, z = rotation_matrix_to_quaternion(local_rotation)
        stage.SetEditTarget(stage.GetSessionLayer())
        joint = UsdPhysics.FixedJoint.Define(stage, "/World/RuntimeAppleGraspJoint")
        joint.CreateBody0Rel().SetTargets([Sdf.Path(GRIPPER_BASE_PATH)])
        joint.CreateBody1Rel().SetTargets([Sdf.Path(APPLE_PATH)])
        joint.CreateLocalPos0Attr().Set(Gf.Vec3f(*local_position))
        joint.CreateLocalRot0Attr().Set(Gf.Quatf(w, Gf.Vec3f(x, y, z)))
        joint.CreateLocalPos1Attr().Set(Gf.Vec3f(0.0))
        joint.CreateLocalRot1Attr().Set(Gf.Quatf(1.0))
        for _ in range(8):
            APP.update()
        print("ORIGINAL_PICK_PLACE_ATTACHED apple runtime_fixed_joint", flush=True)
        return joint

    def detach_apple(joint: UsdPhysics.FixedJoint) -> None:
        joint.GetPrim().SetActive(False)
        for _ in range(8):
            APP.update()
        print("ORIGINAL_PICK_PLACE_DETACHED apple", flush=True)

    def move_tcp(
        name: str,
        target_position: np.ndarray,
        target_rotation: np.ndarray,
        max_steps: int = 1200,
    ) -> None:
        stable_steps = 0
        print(
            f"ORIGINAL_PICK_PLACE_MOVE {name} target={target_position.tolist()}",
            flush=True,
        )
        for step in range(max_steps):
            base_position, rotation = world_pose(GRIPPER_BASE_PATH)
            position = tcp_position()
            position_error = target_position - position
            rotation_error = orientation_error(target_rotation, rotation)
            tilt_basis = target_rotation[:, :2].T
            tilt_error = tilt_basis @ rotation_error

            if np.linalg.norm(position_error) < 0.004:
                stable_steps += 1
                if stable_steps >= 20:
                    print(
                        f"ORIGINAL_PICK_PLACE_REACHED {name} steps={step + 1} "
                        f"position_error={np.linalg.norm(position_error):.6f} "
                        f"tilt_error={np.linalg.norm(tilt_error):.6f}",
                        flush=True,
                    )
                    return
            else:
                stable_steps = 0

            jacobian = np.asarray(robot.get_jacobians())[0, jacobian_index]
            jacobian = jacobian[:, arm_indices].astype(np.float64)
            tcp_offset = position - base_position
            skew_offset = np.array(
                (
                    (0.0, -tcp_offset[2], tcp_offset[1]),
                    (tcp_offset[2], 0.0, -tcp_offset[0]),
                    (-tcp_offset[1], tcp_offset[0], 0.0),
                ),
                dtype=np.float64,
            )
            tcp_linear_jacobian = jacobian[:3] - skew_offset @ jacobian[3:]
            damping = 0.05
            command = position_error * 0.6
            delta_q = tcp_linear_jacobian.T @ np.linalg.solve(
                tcp_linear_jacobian @ tcp_linear_jacobian.T
                + np.eye(3) * damping**2,
                command,
            )
            delta_q = np.clip(delta_q, -0.025, 0.025)
            positions = np.asarray(robot.get_joint_positions())[0, arm_indices]
            targets = np.clip(
                positions + delta_q,
                joint_limits[:, 0] + 0.01,
                joint_limits[:, 1] - 0.01,
            )
            robot.set_joint_position_targets(
                targets[np.newaxis, :].astype(np.float32),
                joint_indices=arm_indices,
            )
            APP.update()

            if (step + 1) % 120 == 0:
                print(
                    f"ORIGINAL_PICK_PLACE_PROGRESS {name} steps={step + 1} "
                    f"position_error={np.linalg.norm(position_error):.6f} "
                    f"tilt_error={np.linalg.norm(tilt_error):.6f}",
                    flush=True,
                )

        _, rotation = world_pose(GRIPPER_BASE_PATH)
        position = tcp_position()
        tilt_error = target_rotation[:, :2].T @ orientation_error(
            target_rotation, rotation
        )
        message = (
            f"failed to reach {name}: position_error="
            f"{np.linalg.norm(target_position - position):.6f}, tilt_error="
            f"{np.linalg.norm(tilt_error):.6f}, "
            f"current={position.tolist()}, target={target_position.tolist()}"
        )
        print(f"ORIGINAL_PICK_PLACE_ERROR {message}", flush=True)
        raise RuntimeError(message)

    command_gripper(GRIPPER_OPEN)
    capture("00_initial")

    apple_initial, _ = world_pose(APPLE_PATH)
    _, base_rotation = world_pose(GRIPPER_BASE_PATH)

    pregrasp_tcp = apple_initial + np.array((0.0, 0.0, 0.16))
    grasp_tcp = apple_initial + np.array((0.0, 0.0, 0.025))
    lift_tcp = apple_initial + np.array((0.0, 0.0, 0.20))
    preplace_tcp = PLACE_POSITION + np.array((0.0, 0.0, 0.20))
    place_tcp = PLACE_POSITION + np.array((0.0, 0.0, 0.035))

    move_tcp("pregrasp", pregrasp_tcp, base_rotation)
    move_tcp("grasp", grasp_tcp, base_rotation)
    capture("01_grasp_open")
    command_gripper(GRIPPER_CLOSED, steps=240)
    grasp_joint = attach_apple()
    capture("02_grasp_closed")

    move_tcp("lift", lift_tcp, base_rotation)
    apple_lifted, _ = world_pose(APPLE_PATH)
    capture("03_lift")
    lifted_height = float(apple_lifted[2] - apple_initial[2])
    if lifted_height < 0.06:
        raise RuntimeError(f"apple was not lifted: delta_z={lifted_height:.6f}")

    move_tcp("preplace", preplace_tcp, base_rotation)
    move_tcp("place", place_tcp, base_rotation)
    detach_apple(grasp_joint)
    robot = Articulation(prim_paths_expr=ROBOT_PATH, name="original_rm75_after_release")
    robot.initialize()
    robot.set_max_efforts(
        np.array([[100.0]], dtype=np.float32),
        joint_indices=gripper_indices,
    )
    robot.set_gains(
        kps=np.array([[500.0]], dtype=np.float32),
        kds=np.array([[25.0]], dtype=np.float32),
        joint_indices=gripper_indices,
    )
    command_gripper(GRIPPER_OPEN, steps=240)
    move_tcp("retreat", preplace_tcp, base_rotation)
    for _ in range(180):
        APP.update()

    apple_final, _ = world_pose(APPLE_PATH)
    capture("04_final")
    place_xy_error = float(np.linalg.norm(apple_final[:2] - PLACE_POSITION[:2]))
    success = bool(
        place_xy_error < 0.08
        and apple_final[2] > 0.78
        and abs(float(apple_final[2] - PLACE_POSITION[2])) < 0.08
    )
    result = {
        "scene": SCENE,
        "robot": ROBOT_PATH,
        "dof_names": robot.dof_names,
        "apple_initial_position": apple_initial.tolist(),
        "apple_lifted_position": apple_lifted.tolist(),
        "apple_final_position": apple_final.tolist(),
        "place_position": PLACE_POSITION.tolist(),
        "lifted_height": lifted_height,
        "place_xy_error": place_xy_error,
        "grasp_mode": "runtime_fixed_joint_original_gripper_has_no_collision_api",
        "success": success,
    }
    (output_dir / "result.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"ORIGINAL_PICK_PLACE_RESULT {json.dumps(result)}", flush=True)
    if not success:
        raise RuntimeError(
            f"pick-and-place failed: xy_error={place_xy_error:.6f}, "
            f"apple_final={apple_final.tolist()}"
        )
    timeline.stop()
except Exception:
    traceback.print_exc()
    raise
finally:
    APP.close()
