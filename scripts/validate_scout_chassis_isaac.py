"""Validate the extracted Scout chassis with Isaac Sim 5.1's own Kit/USD stack."""

from __future__ import annotations

import sys

from isaacsim import SimulationApp


SCENE = sys.argv[1] if len(sys.argv) > 1 else \
    "/workspace/FaSim-Isaac/outputs/gui_assembly/scout_mini_chassis_only.usd"

app = SimulationApp({"headless": True, "disable_viewport_updates": True})
try:
    import omni.timeline
    import omni.usd

    context = omni.usd.get_context()
    context.open_stage(SCENE)
    for update_count in range(400):
        app.update()
        if update_count > 10 and context.get_stage_loading_status()[2] == 0:
            break
    else:
        raise TimeoutError("Scout chassis did not finish loading")

    stage = context.get_stage()
    required = (
        "/ScoutMiniChassis",
        "/ScoutMiniChassis/base_link",
        "/physicsScene",
    )
    results = {path: stage.GetPrimAtPath(path).IsValid() for path in required}
    print(f"SCOUT_LOAD updates={update_count + 1} status={context.get_stage_loading_status()}")
    print(f"SCOUT_PRIMS {results}")
    if not all(results.values()):
        raise RuntimeError("extracted Scout chassis is missing a required prim")

    forbidden = [
        prim.GetPath().pathString
        for prim in stage.Traverse()
        if prim.GetTypeName() in ("Camera", "IsaacImuSensor")
        or prim.GetPath().pathString in ("/Warehouse", "/ActionGraph")
    ]
    print(f"SCOUT_FORBIDDEN {forbidden}")
    if forbidden:
        raise RuntimeError(f"environment or sensor leaked into chassis: {forbidden}")

    timeline = omni.timeline.get_timeline_interface()
    timeline.play()
    for _ in range(30):
        app.update()
    timeline.stop()
    print("SCOUT_STEP_OK")
finally:
    app.close()
