#!/usr/bin/env python3
"""Scan the declared RM75 scripted grasp reset region.

Each point runs in a fresh Isaac Sim process through the existing scripted
source generator.  This keeps PhysX contact history isolated while the host
side manifest preserves successful and failed points alike.  The scan does
not alter the task success condition or the grasp controller.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_ROOT = ROOT / "source/rm75_curling_mimic"
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from rm75_curling_mimic.reset_profile import (  # noqa: E402
    ResetProfile,
    freeze_production_region,
)


DEFAULT_SCENE = ROOT / "outputs/gui_assembly/RM75_scout_curling_scene_v003.usd"
DEFAULT_ARTIFACT_DIR = ROOT / "outputs/datasets/rm75_mimic/d2a_reset_scan"
DEFAULT_MANIFEST = ROOT / "outputs/datasets/rm75_mimic/d2a_reset_scan.json"
DEFAULT_CACHE_ROOT = ROOT / ".cache/isaaclab-runtime"
DEFAULT_IMAGE = "fasim-isaac:5.1.0-rm75-lab232"
DEFAULT_SEED = 20260831


def _path_in(root: Path, value: Path, *, name: str) -> Path:
    resolved = value.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"{name} must be under {root}") from exc
    return resolved


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=DEFAULT_SCENE)
    parser.add_argument("--image", default=os.environ.get("FASIM_IMAGE", DEFAULT_IMAGE))
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument("--manifest-file", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--cache-root", type=Path, default=DEFAULT_CACHE_ROOT)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--settle-steps", type=int, default=60)
    parser.add_argument("--attempt-limit", type=int, default=1)
    parser.add_argument(
        "--no-shrink",
        action="store_true",
        help="do not use the one allowed half-envelope retry if the full scan has no region",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="reuse completed point records in an existing running manifest",
    )
    parser.add_argument(
        "--select-only",
        action="store_true",
        help="recompute freeze selection from an existing manifest without Isaac Sim",
    )
    args = parser.parse_args()
    if not args.scene.is_file():
        parser.error(f"scene does not exist: {args.scene}")
    if args.seed < 0 or args.settle_steps < 1 or args.attempt_limit < 1:
        parser.error("seed, settle steps, and attempt limit must be positive/non-negative")
    if args.manifest_file.suffix.lower() != ".json":
        parser.error("--manifest-file must use the .json suffix")
    try:
        _path_in(ROOT / "outputs", args.artifact_dir, name="--artifact-dir")
        _path_in(ROOT / "outputs", args.manifest_file, name="--manifest-file")
    except ValueError as exc:
        parser.error(str(exc))
    if args.resume and args.select_only:
        parser.error("--resume and --select-only cannot be used together")
    if args.manifest_file.exists() and not args.resume and not args.select_only:
        parser.error(f"refusing to overwrite manifest: {args.manifest_file}")
    if args.select_only and not args.manifest_file.is_file():
        parser.error(f"--select-only requires an existing manifest: {args.manifest_file}")
    return args


ARGS = parse_args()


def _container_path(path: Path) -> str:
    relative = path.resolve().relative_to(ROOT.resolve())
    return f"/workspace/FaSim-Isaac/{relative.as_posix()}"


def _point_name(index: int) -> str:
    return f"point_{index:02d}"


def _marker(line: str, prefix: str) -> dict[str, Any] | None:
    if prefix not in line:
        return None
    payload = line.split(prefix, 1)[1].strip()
    try:
        value = json.loads(payload)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _failure_reason(lines: list[str], returncode: int) -> str:
    for line in reversed(lines):
        stripped = line.strip()
        if "failed to export" in stripped or "Traceback" in stripped:
            return stripped[-600:]
    if returncode == 0:
        return "formal success not reached; generator produced no successful demo"
    return f"generator exited with code {returncode}"


def _docker_command(
    *,
    scene: Path,
    image: str,
    cache_root: Path,
    output_file: Path,
    manifest_file: Path,
    screenshot_dir: Path,
    seed: int,
    settle_steps: int,
    attempt_limit: int,
    offset: tuple[float, float, float],
) -> list[str]:
    output_root = ROOT / "outputs"
    command = [
        "docker",
        "run",
        "--rm",
        "--gpus",
        "all",
        "--network",
        "host",
        "--ipc",
        "host",
        "--user",
        "ubuntu",
        "--env",
        "HOME=/home/ubuntu",
        "--env",
        "ACCEPT_EULA=Y",
        "--env",
        f"PRIVACY_CONSENT={os.environ.get('PRIVACY_CONSENT', 'Y')}",
        "--env",
        "PYTHONUNBUFFERED=1",
        "--env",
        "PYTHONPATH=/workspace/FaSim-Isaac/source/rm75_curling_mimic:/workspace/FaSim-Isaac",
        "--volume",
        f"{ROOT}:/workspace/FaSim-Isaac:ro",
        "--volume",
        f"{output_root}:/workspace/FaSim-Isaac/outputs:rw",
        "--volume",
        f"{cache_root / 'kit-cache'}:/isaac-sim/kit/cache:rw",
        "--volume",
        f"{cache_root / 'kit-data'}:/isaac-sim/kit/data:rw",
        "--volume",
        f"{cache_root / 'kit-logs'}:/isaac-sim/kit/logs:rw",
        "--entrypoint",
        "/isaac-sim/python.sh",
        image,
        _container_path(ROOT / "scripts/generate_rm75_scripted_sources.py"),
        "--scene",
        _container_path(scene),
        "--output-file",
        _container_path(output_file),
        "--manifest-file",
        _container_path(manifest_file),
        "--screenshot-dir",
        _container_path(screenshot_dir),
        "--num-demos",
        "1",
        "--seed",
        str(seed),
        "--reset-mode",
        "reachable_xy",
        "--reset-offset",
        *(str(value) for value in offset),
        "--attempt-limit",
        str(attempt_limit),
        "--settle-steps",
        str(settle_steps),
        "--headless",
    ]
    return command


def _run_point(
    *,
    profile_id: str,
    point_index: int,
    offset: tuple[float, float, float],
) -> dict[str, Any]:
    point_dir = ARGS.artifact_dir.resolve() / profile_id
    point_dir.mkdir(parents=True, exist_ok=True)
    point_name = _point_name(point_index)
    output_file = point_dir / f"{point_name}.hdf5"
    manifest_file = point_dir / f"{point_name}.json"
    screenshot_dir = ROOT / "outputs/screenshots/rm75_mimic/d2a" / profile_id / point_name
    point_seed = ARGS.seed + point_index + (1000 if profile_id == "shrunk_half" else 0)
    if output_file.exists() or manifest_file.exists():
        return {
            "index": point_index,
            "offset": list(offset),
            "seed": point_seed,
            "status": "artifact_exists",
            "formal_success": False,
            "reached": False,
            "dual_finger_contact": {"left": False, "right": False, "both": False},
            "failure_reason": f"refusing to overwrite point artifact: {output_file}",
            "runtime_s": 0.0,
            "artifacts": {
                "dataset": str(output_file),
                "manifest": str(manifest_file),
            },
        }

    command = _docker_command(
        scene=ARGS.scene,
        image=ARGS.image,
        cache_root=ARGS.cache_root.resolve(),
        output_file=output_file,
        manifest_file=manifest_file,
        screenshot_dir=screenshot_dir,
        seed=point_seed,
        settle_steps=ARGS.settle_steps,
        attempt_limit=ARGS.attempt_limit,
        offset=offset,
    )
    print(
        f"D2A_POINT_START profile={profile_id} index={point_index} "
        f"offset_m={json.dumps(offset)} seed={point_seed}",
        flush=True,
    )
    started = time.monotonic()
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        bufsize=1,
    )
    lines: list[str] = []
    reset_record: dict[str, Any] | None = None
    final_record: dict[str, Any] | None = None
    assert process.stdout is not None
    for line in process.stdout:
        lines.append(line)
        if "RM75_SCRIPTED_RESET" in line:
            reset_record = _marker(line, "RM75_SCRIPTED_RESET") or reset_record
            print(line.rstrip(), flush=True)
        elif "RM75_SCRIPTED_FINAL" in line:
            final_record = _marker(line, "RM75_SCRIPTED_FINAL") or final_record
            print(line.rstrip(), flush=True)
        elif "RM75_SCRIPTED_SOURCE_OK" in line or "failed to export" in line:
            print(line.rstrip(), flush=True)
    returncode = process.wait()
    runtime_s = time.monotonic() - started

    final_metrics = {}
    if manifest_file.is_file():
        try:
            source_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            demos = source_manifest.get("demos", [])
            if isinstance(demos, list) and demos and isinstance(demos[0], dict):
                final_metrics = dict(demos[0].get("final_metrics", {}))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            final_metrics = {}
    if not final_metrics and final_record:
        final_metrics = dict(final_record.get("metrics", {}))
    formal_success = bool(final_metrics.get("success", False)) and returncode == 0
    left_contact = bool(final_metrics.get("left_finger_contact", False))
    right_contact = bool(final_metrics.get("right_finger_contact", False))
    reset_applied = bool(reset_record and reset_record.get("status") != "settle_failed")
    if formal_success:
        status = "success"
        failure_reason = ""
    else:
        status = "failure"
        failure_reason = _failure_reason(lines, returncode)
    result = {
        "index": point_index,
        "offset": list(offset),
        "seed": point_seed,
        "status": status,
        "returncode": returncode,
        "runtime_s": runtime_s,
        "reset_applied": reset_applied,
        "requested": {
            "offset": (reset_record or {}).get("requested_offset", {
                "x_m": offset[0],
                "y_m": offset[1],
                "yaw_rad": offset[2],
            }),
            "stone_root_pose": (reset_record or {}).get("requested_stone_root_pose"),
        },
        "actual": {
            "stone_root_pose_after_reset": (reset_record or {}).get(
                "actual_stone_root_pose_after_reset"
            ),
            "stone_root_pose_after_settle": (reset_record or {}).get(
                "actual_stone_root_pose_after_settle"
            ),
            "handle_pose_after_settle": (reset_record or {}).get(
                "actual_handle_pose_after_settle"
            ),
        },
        "reached": bool(final_metrics.get("handle_in_region", False)),
        "dual_finger_contact": {
            "left": left_contact,
            "right": right_contact,
            "both": left_contact and right_contact,
        },
        "formal_success": formal_success,
        "final_metrics": final_metrics,
        "failure_reason": failure_reason,
        "artifacts": {
            "dataset": str(output_file) if output_file.is_file() else None,
            "manifest": str(manifest_file) if manifest_file.is_file() else None,
        },
    }
    print(
        "D2A_POINT_RESULT "
        + json.dumps(
            {
                "profile": profile_id,
                "index": point_index,
                "status": status,
                "reached": result["reached"],
                "both_finger_contact": result["dual_finger_contact"]["both"],
                "formal_success": formal_success,
                "runtime_s": round(runtime_s, 3),
                "failure_reason": failure_reason,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return result


def _write_manifest(
    status: str,
    scans: list[dict[str, Any]],
    *,
    selected_scan: str | None = None,
    production_region: dict[str, Any] | None = None,
    error: str | None = None,
    base_manifest: dict[str, Any] | None = None,
) -> None:
    base = base_manifest or {}
    payload: dict[str, Any] = {
        "schema_version": base.get("schema_version", 1),
        "stage": base.get("stage", "d2a_reset_scan"),
        "source_kind": base.get("source_kind", "scripted"),
        "provenance": base.get(
            "provenance", "scripted_physical_success_isolated_process_scan"
        ),
        "env_id": base.get(
            "env_id", "Isaac-RM75-Curling-Handle-Grasp-IK-Rel-Mimic-v0"
        ),
        "scene": base.get("scene", str(ARGS.scene.resolve())),
        "image": base.get("image", ARGS.image),
        "scan_seed": base.get("scan_seed", ARGS.seed),
        "status": status,
        "selected_scan": selected_scan,
        "production_region": production_region,
        "error": error,
        "scans": scans,
    }
    manifest_path = ARGS.manifest_file.resolve()
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = manifest_path.with_name(manifest_path.name + ".tmp")
    temporary_path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary_path.replace(manifest_path)


def _previous_points(existing: dict[str, Any] | None, profile_id: str) -> dict[int, dict[str, Any]]:
    if not existing:
        return {}
    for scan in existing.get("scans", []):
        if isinstance(scan, dict) and scan.get("profile_id") == profile_id:
            points = scan.get("points", [])
            return {
                int(point["index"]): point
                for point in points
                if (
                    isinstance(point, dict)
                    and "index" in point
                    # An artifact_exists record is a refusal to overwrite, not
                    # a completed physical result.  It must be rerun on resume.
                    and point.get("status") != "artifact_exists"
                )
            }
    return {}


def _profile_for_id(profile_id: str) -> ResetProfile:
    if profile_id == "full":
        return ResetProfile.d2_candidate_xy()
    if profile_id == "shrunk_half":
        return ResetProfile.d2_shrunk_xy()
    raise ValueError(f"unsupported D2A profile in manifest: {profile_id!r}")


def _scan_successes(
    scan: dict[str, Any], profile: ResetProfile
) -> dict[tuple[float, float, float], bool]:
    points = scan.get("points")
    if not isinstance(points, list):
        raise ValueError(f"scan {scan.get('profile_id')!r} has no point list")
    expected = set(profile.candidates)
    results: dict[tuple[float, float, float], bool] = {}
    for point in points:
        if not isinstance(point, dict):
            raise ValueError(f"scan {scan.get('profile_id')!r} contains a non-object point")
        try:
            offset = tuple(float(value) for value in point["offset"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"scan {scan.get('profile_id')!r} contains an invalid point offset"
            ) from exc
        if len(offset) != 3 or offset not in expected:
            raise ValueError(
                f"scan {scan.get('profile_id')!r} contains an unexpected point offset: {offset}"
            )
        if offset in results:
            raise ValueError(
                f"scan {scan.get('profile_id')!r} contains duplicate point offset: {offset}"
            )
        results[offset] = bool(point.get("formal_success", False))
    missing = expected.difference(results)
    if missing:
        raise ValueError(
            f"scan {scan.get('profile_id')!r} is missing point offsets: {sorted(missing)}"
        )
    return results


def _select_only(existing: dict[str, Any]) -> int:
    """Recompute D2A freeze metadata without launching a physical process."""

    source_scans = {
        scan.get("profile_id"): scan
        for scan in existing.get("scans", [])
        if isinstance(scan, dict) and scan.get("profile_id") in {"full", "shrunk_half"}
    }
    if not {"full", "shrunk_half"}.issubset(source_scans):
        raise SystemExit("--select-only requires both full and shrunk_half scans")

    scans: list[dict[str, Any]] = []
    selected_scan: str | None = None
    production_region: dict[str, Any] | None = None
    freeze_errors: list[str] = []
    for profile_id in ("full", "shrunk_half"):
        source_scan = source_scans[profile_id]
        profile = _profile_for_id(profile_id)
        scan = dict(source_scan)
        try:
            success_by_offset = _scan_successes(scan, profile)
            region = freeze_production_region(profile, success_by_offset)
        except ValueError as exc:
            error = str(exc)
            freeze_errors.append(f"{profile_id}: {error}")
            scan.update(
                {
                    "anchor_successes": None,
                    "anchor_total": 9,
                    "freeze_status": "rejected",
                    "freeze_error": error,
                }
            )
            print(
                f"D2A_SELECT_ONLY_REJECTED profile={profile_id} reason={error}",
                flush=True,
            )
        else:
            scan.update(
                {
                    "anchor_successes": region["source_anchor_successes"],
                    "anchor_total": region["source_anchor_total"],
                    "freeze_status": "completed",
                    "freeze_error": None,
                }
            )
            if selected_scan is None:
                selected_scan = profile_id
                production_region = region
        scans.append(scan)

    if production_region is None:
        error = "; ".join(freeze_errors) or "no production region selected"
        _write_manifest(
            "failed",
            scans,
            error=error,
            base_manifest=existing,
        )
        print(
            "D2A_SELECT_ONLY_FAILURE "
            + json.dumps({"manifest": str(ARGS.manifest_file), "error": error}, sort_keys=True),
            flush=True,
        )
        return 1

    _write_manifest(
        "completed",
        scans,
        selected_scan=selected_scan,
        production_region=production_region,
        base_manifest=existing,
    )
    print(
        "D2A_SELECT_ONLY_OK "
        + json.dumps(
            {
                "manifest": str(ARGS.manifest_file),
                "selected_scan": selected_scan,
                "production_region": production_region,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return 0


def main() -> int:
    existing = None
    if ARGS.manifest_file.exists():
        try:
            existing = json.loads(ARGS.manifest_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"cannot resume invalid manifest: {exc}")
        if not isinstance(existing, dict):
            raise SystemExit("cannot resume a non-object manifest")
    if ARGS.select_only:
        return _select_only(existing or {})
    for subdir in ("kit-cache", "kit-data", "kit-logs"):
        (ARGS.cache_root.resolve() / subdir).mkdir(parents=True, exist_ok=True)

    scans: list[dict[str, Any]] = []
    profiles = [("full", ResetProfile.d2_candidate_xy())]
    selected_scan = None
    production_region = None
    freeze_error = None
    for profile_id, profile in profiles:
        previous = _previous_points(existing, profile_id) if ARGS.resume else {}
        points = []
        for index, offset in enumerate(profile.candidates):
            previous_point = previous.get(index)
            if previous_point is not None and previous_point.get("offset") == list(offset):
                result = dict(previous_point)
                if (
                    result.get("status") == "failure"
                    and result.get("returncode") == 0
                    and result.get("failure_reason") == "generator exited with code 0"
                ):
                    result["failure_reason"] = (
                        "formal success not reached; generator produced no successful demo"
                    )
                print(
                    f"D2A_POINT_RESUME profile={profile_id} index={index} status={result.get('status')}",
                    flush=True,
                )
            else:
                result = _run_point(
                    profile_id=profile_id,
                    point_index=index,
                    offset=offset,
                )
            points.append(result)
            scans = [
                scan for scan in scans if scan.get("profile_id") != profile_id
            ]
            scans.append(
                {
                    "profile_id": profile_id,
                    "profile": profile.to_dict(),
                    "points": points,
                }
            )
            _write_manifest("running", scans)
        success_by_offset = {
            tuple(float(value) for value in point["offset"]): bool(
                point.get("formal_success", False)
            )
            for point in points
        }
        try:
            production_region = freeze_production_region(profile, success_by_offset)
            scan_entry = next(
                scan for scan in scans if scan.get("profile_id") == profile_id
            )
            scan_entry.update(
                {
                    "anchor_successes": production_region["source_anchor_successes"],
                    "anchor_total": production_region["source_anchor_total"],
                    "freeze_status": "completed",
                    "freeze_error": None,
                }
            )
            selected_scan = profile_id
            break
        except ValueError as exc:
            freeze_error = str(exc)
            print(f"D2A_FREEZE_REJECTED profile={profile_id} reason={freeze_error}", flush=True)
            scan_entry = next(
                scan for scan in scans if scan.get("profile_id") == profile_id
            )
            scan_entry.update(
                {
                    "anchor_successes": None,
                    "anchor_total": 9,
                    "freeze_status": "rejected",
                    "freeze_error": freeze_error,
                }
            )
            _write_manifest("running", scans)
            if ARGS.no_shrink or profile_id == "shrunk_half":
                break
            profiles.append(("shrunk_half", ResetProfile.d2_shrunk_xy()))
            # The loop continues with the one explicitly allowed retry.  The
            # profile guard above is important: appending while iterating is
            # intentional here, but a failed retry must terminate rather than
            # appending an unbounded sequence of identical profiles.
            continue

    if production_region is None:
        _write_manifest(
            "failed",
            scans,
            error=freeze_error or "no production region selected",
        )
        print(
            "D2A_RESET_SCAN_FAILURE "
            + json.dumps({"manifest": str(ARGS.manifest_file), "error": freeze_error}, sort_keys=True),
            flush=True,
        )
        return 1
    _write_manifest(
        "completed",
        scans,
        selected_scan=selected_scan,
        production_region=production_region,
    )
    selected_points = next(
        scan["points"] for scan in scans if scan["profile_id"] == selected_scan
    )
    print(
        "D2A_RESET_SCAN_OK "
        + json.dumps(
            {
                "manifest": str(ARGS.manifest_file),
                "selected_scan": selected_scan,
                "points": len(selected_points),
                "anchor_successes": production_region["source_anchor_successes"],
                "anchor_total": production_region["source_anchor_total"],
                "production_region": production_region,
            },
            sort_keys=True,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
