"""注册 RM75 冰壶手柄抓取 Mimic 环境。"""

import gymnasium as gym

from ...contract import CONTRACT
from .env_cfg import Rm75CurlingHandleGraspMimicEnvCfg
from .mimic_env import Rm75CurlingHandleGraspMimicEnv
from .mimic_config import apply_mimic_config

if CONTRACT.env_id not in gym.registry:
    gym.register(
        id=CONTRACT.env_id,
        entry_point=(
            "rm75_curling_mimic.tasks.curling_handle_grasp.mimic_env:"
            "Rm75CurlingHandleGraspMimicEnv"
        ),
        disable_env_checker=True,
        kwargs={
            "env_cfg_entry_point": (
                "rm75_curling_mimic.tasks.curling_handle_grasp.env_cfg:"
                "Rm75CurlingHandleGraspMimicEnvCfg"
            )
        },
    )

__all__ = [
    "Rm75CurlingHandleGraspMimicEnv",
    "Rm75CurlingHandleGraspMimicEnvCfg",
    "apply_mimic_config",
]
