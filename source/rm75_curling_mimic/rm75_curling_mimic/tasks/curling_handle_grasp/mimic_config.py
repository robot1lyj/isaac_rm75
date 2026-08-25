"""Isaac Lab 2.3.2 Mimic config hook for the future concrete manager config."""

from isaaclab.envs.mimic_env_cfg import SubTaskConfig

from ...contract import CONTRACT


def apply_mimic_config(env_cfg):
    """Attach the frozen one-segment Mimic contract to a concrete env config.

    S4 will supply the concrete manager-based scene/action/observation config.
    Keeping this as a hook avoids presenting an incomplete scene config as a
    runnable Gym environment.
    """

    env_cfg.datagen_config.name = "rm75_curling_handle_grasp_D0"
    env_cfg.datagen_config.generation_guarantee = True
    env_cfg.datagen_config.generation_keep_failed = False
    env_cfg.datagen_config.generation_num_trials = 10
    env_cfg.datagen_config.generation_select_src_per_subtask = True
    env_cfg.datagen_config.generation_transform_first_robot_pose = False
    env_cfg.datagen_config.generation_interpolate_from_last_target_pose = True
    env_cfg.datagen_config.generation_relative = True
    env_cfg.datagen_config.max_num_failures = 25
    env_cfg.datagen_config.seed = 1
    env_cfg.subtask_configs[CONTRACT.eef_name] = [
        SubTaskConfig(
            object_ref=CONTRACT.object_ref,
            # This is the only and final segment.  Per the official example,
            # its endpoint is the successful episode end, so no extra split
            # signal or stitching offset is required.
            subtask_term_signal=None,
            subtask_term_offset_range=(0, 0),
            selection_strategy="nearest_neighbor_object",
            selection_strategy_kwargs={"nn_k": 3},
            action_noise=0.01,
            num_interpolation_steps=5,
            num_fixed_steps=0,
            apply_noise_during_interpolation=False,
            description="Reach, close on, and stably hold the curling handle",
        )
    ]
    return env_cfg
