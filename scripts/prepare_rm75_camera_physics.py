"""Author a wrist camera and a Physics Scene into an RM75 USD output copy.

This script deliberately writes a new USD file.  The source stage is never
overwritten, which is important when the source is mounted read-only inside
the Isaac Sim container or is currently open in the GUI.

The script only uses USD/PhysX schemas; it does not start a second Isaac Sim
application.  It can therefore be run with the Kit Python shipped in the
``fasim-isaac:5.1.0`` container while the streaming GUI remains open.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics


DEFAULT_INPUT = (
    "/workspace/FaSim-Isaac/outputs/gui_assembly/Realman_RM75.usd"
)
DEFAULT_OUTPUT = (
    "/workspace/FaSim-Isaac/outputs/gui_assembly/"
    "Realman_RM75_camera_physics_ready.usd"
)
WRIST_CAMERA_PATH = (
    "/Realman_RM75/link7/ee/ee_fb_405/"
    "camera_stand_d405/d405/wrist_camera"
)
PHYSICS_SCENE_PATH = "/physicsScene"


def _register_physx_schema() -> object | None:
    """Load PhysxSchema when Kit exposes its plugin directory.

    A plain USD Python installation does not always ship PhysxSchema.  The
    fallback below still authors the exact schema attribute names, so the
    file remains inspectable and Isaac Sim can resolve them when opened.
    """

    try:
        from pxr import PhysxSchema, Plug
    except ImportError:
        return None

    schema_root = Path(
        "/isaac-sim/extscache/omni.usd.schema.physx-107.3.26+107.3.3."
        "lx64.r.cp311.u353/plugins/PhysxSchema/resources/plugInfo.json"
    )
    if schema_root.is_file():
        Plug.Registry().RegisterPlugins(str(schema_root))
    return PhysxSchema


def _set_camera(stage: Usd.Stage, path: str) -> None:
    camera = UsdGeom.Camera.Define(stage, Sdf.Path(path))
    camera.CreateFocalLengthAttr().Set(11.0)
    camera.CreateHorizontalApertureAttr().Set(20.955)
    camera.CreateFocusDistanceAttr().Set(0.5)
    camera.CreateClippingRangeAttr().Set(Gf.Vec2f(0.01, 10.0))

    # This is the local D405 optical frame used by the existing RM75 asset.
    # Keep the camera under the D405 prim so it inherits link7 motion.
    xformable = UsdGeom.Xformable(camera.GetPrim())
    xformable.ClearXformOpOrder()
    translate = xformable.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)
    translate.Set(Gf.Vec3d(0.001, 0.0, 0.0))
    orient = xformable.AddOrientOp(UsdGeom.XformOp.PrecisionFloat)
    orient.Set(Gf.Quatf(0.0, Gf.Vec3f(0.70710677, 0.0, -0.70710677)))
    xformable.SetXformOpOrder([translate, orient])


def _set_physics_scene(
    stage: Usd.Stage,
    path: str,
    steps_per_second: int,
    enable_ccd: bool,
) -> None:
    scene = UsdPhysics.Scene.Define(stage, Sdf.Path(path))
    scene.CreateGravityDirectionAttr().Set(Gf.Vec3f(0.0, 0.0, -1.0))
    scene.CreateGravityMagnitudeAttr().Set(9.81)

    physx_schema = _register_physx_schema()
    if physx_schema is not None:
        try:
            physx_scene = physx_schema.PhysxSceneAPI.Apply(scene.GetPrim())
            physx_scene.CreateTimeStepsPerSecondAttr().Set(steps_per_second)
            physx_scene.CreateEnableCCDAttr().Set(enable_ccd)
            return
        except Exception:
            # Some Kit Python launches import the generated PhysxSchema
            # bindings before the USD plugin registry is initialized.  The
            # exact raw attributes below are equivalent and are resolved by
            # the full Isaac Sim application when the file is opened.
            pass

    # Fallback for a USD-only Python process.  These are the official PhysX
    # schema names and will be interpreted by Isaac Sim when the file opens.
    api_schemas = scene.GetPrim().GetMetadata("apiSchemas")
    if api_schemas is None:
        api_schemas = Sdf.TokenListOp()
    if not api_schemas.HasItem("PhysxSceneAPI"):
        if api_schemas.isExplicit:
            api_schemas.explicitItems = list(api_schemas.explicitItems) + [
                "PhysxSceneAPI"
            ]
        else:
            api_schemas.prependedItems = list(api_schemas.prependedItems) + [
                "PhysxSceneAPI"
            ]
        scene.GetPrim().SetMetadata("apiSchemas", api_schemas)
    scene.GetPrim().CreateAttribute(
        "physxScene:timeStepsPerSecond", Sdf.ValueTypeNames.UInt, custom=False
    ).Set(steps_per_second)
    scene.GetPrim().CreateAttribute(
        "physxScene:enableCCD", Sdf.ValueTypeNames.Bool, custom=False
    ).Set(enable_ccd)


def prepare_stage(
    input_path: Path,
    output_path: Path,
    *,
    steps_per_second: int = 60,
    enable_ccd: bool = True,
    overwrite: bool = False,
) -> None:
    if not input_path.is_file():
        raise FileNotFoundError(f"input USD does not exist: {input_path}")
    if input_path.resolve() == output_path.resolve():
        raise ValueError("refusing to overwrite the input USD")
    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"output already exists (use --overwrite to replace it): {output_path}"
        )

    stage = Usd.Stage.Open(str(input_path), load=Usd.Stage.LoadAll)
    if stage is None:
        raise RuntimeError(f"failed to open USD stage: {input_path}")
    stage.SetEditTarget(stage.GetRootLayer())

    robot = stage.GetPrimAtPath("/Realman_RM75")
    if not robot or not robot.IsValid():
        raise RuntimeError("expected /Realman_RM75 was not found in the stage")
    d405 = stage.GetPrimAtPath(
        "/Realman_RM75/link7/ee/ee_fb_405/camera_stand_d405/d405"
    )
    if not d405 or not d405.IsValid():
        raise RuntimeError("expected D405 prim was not found in the stage")

    _set_camera(stage, WRIST_CAMERA_PATH)
    _set_physics_scene(
        stage,
        PHYSICS_SCENE_PATH,
        steps_per_second=steps_per_second,
        enable_ccd=enable_ccd,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    # Export only the edited root layer.  This keeps the original references,
    # variants, and session-independent stage structure intact.
    if output_path.exists():
        output_path.unlink()
    if not stage.GetRootLayer().Export(str(output_path)):
        raise RuntimeError(f"failed to export output USD: {output_path}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(DEFAULT_INPUT))
    parser.add_argument("--output", type=Path, default=Path(DEFAULT_OUTPUT))
    parser.add_argument("--steps-per-second", type=int, default=60)
    parser.add_argument(
        "--disable-ccd",
        action="store_true",
        help="leave scene-level continuous collision detection disabled",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace an existing output (the input is still never overwritten)",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    if args.steps_per_second <= 0:
        raise SystemExit("--steps-per-second must be positive")
    prepare_stage(
        args.input,
        args.output,
        steps_per_second=args.steps_per_second,
        enable_ccd=not args.disable_ccd,
        overwrite=args.overwrite,
    )
    print(f"prepared {args.output}")
    print(f"  wrist camera: {WRIST_CAMERA_PATH}")
    print(f"  physics scene: {PHYSICS_SCENE_PATH}")
    print(f"  steps per second: {args.steps_per_second}")
    print(f"  scene CCD: {not args.disable_ccd}")


if __name__ == "__main__":
    main()
