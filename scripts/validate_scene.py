"""Load and briefly step the project scene inside Isaac Sim."""

from __future__ import annotations

import sys

from isaacsim import SimulationApp


SCENE = (
    sys.argv[1]
    if len(sys.argv) > 1
    else "/workspace/FaSim-Isaac/scenes/rm75_omnipicker_fruit.usda"
)

app = SimulationApp({"headless": True, "disable_viewport_updates": True})

try:
    import omni.timeline
    import omni.usd

    context = omni.usd.get_context()
    context.open_stage(SCENE)
    for update_count in range(2000):
        app.update()
        if update_count >= 5 and context.get_stage_loading_status()[2] == 0:
            break
    else:
        raise TimeoutError("scene did not finish loading after 2000 updates")

    print(
        f"FASIM_LOADED updates={update_count + 1} "
        f"status={context.get_stage_loading_status()}",
        flush=True,
    )

    stage = context.get_stage()
    stage.Load()
    for _ in range(30):
        app.update()

    required_prims = (
        "/World/RM75_OmniPicker/Realman_RM75",
        "/World/RM75_OmniPicker/Realman_RM75/link7",
        (
            "/World/RM75_OmniPicker/Realman_RM75/link7/ee/ee_fb_405/"
            "camera_stand_d405/d405/wrist_camera"
        ),
        "/World/RM75_OmniPicker/OmniPicker",
        "/World/RM75_OmniPicker/OmniPicker/gripper_base",
        "/World/RM75_OmniPicker/OmniPicker/gripper_base/AssemblerFixedJoint",
        "/World/grasp_fruits/apple",
        "/World/grasp_fruits/banana",
    )
    prim_results = {
        path: stage.GetPrimAtPath(path).IsValid() for path in required_prims
    }
    print(f"FASIM_PRIMS {prim_results}", flush=True)
    if not all(prim_results.values()):
        matching_paths = [
            prim.GetPath().pathString
            for prim in stage.Traverse()
            if any(
                token in prim.GetName().lower()
                for token in ("fruit", "apple", "banana")
            )
        ]
        print(f"FASIM_FRUIT_PATHS {matching_paths[:100]}", flush=True)
        raise RuntimeError("scene is missing one or more required prims")

    forbidden_active_prims = (
        "/World/RM75_OmniPicker/Realman_RM75/link7/ee_aidal",
    )
    forbidden_results = {
        path: stage.GetPrimAtPath(path).IsValid()
        and stage.GetPrimAtPath(path).IsActive()
        for path in forbidden_active_prims
    }
    print(f"FASIM_FORBIDDEN_ACTIVE {forbidden_results}", flush=True)
    if any(forbidden_results.values()):
        raise RuntimeError("scene still contains a conflicting RM75 end-effector")

    omnipicker_camera_prims = [
        prim.GetPath().pathString
        for prim in stage.Traverse()
        if prim.GetPath().pathString.startswith(
            "/World/RM75_OmniPicker/OmniPicker"
        )
        and prim.GetTypeName() == "Camera"
    ]
    print(f"FASIM_OMNIPICKER_CAMERAS {omnipicker_camera_prims}", flush=True)
    if omnipicker_camera_prims:
        raise RuntimeError("OmniPicker unexpectedly contains a camera prim")

    timeline = omni.timeline.get_timeline_interface()
    timeline.play()
    for _ in range(30):
        app.update()
    print(f"FASIM_STEPPED {timeline.is_playing()}", flush=True)
    timeline.stop()
finally:
    app.close()
