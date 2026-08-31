"""启动 Quest 输入服务，并按参数选择是否启动普通控制诊断链。"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    """构造 VR 网页、映射节点和可选控制节点的统一启动描述。"""

    isaac_vr_share = get_package_share_directory("isaac_vr")
    mink_share = get_package_share_directory("rm75_mink_ik")
    mux_share = get_package_share_directory("rm75_ros2_control")
    web_root = os.path.join(isaac_vr_share, "web")
    teleop_control_config = os.path.join(
        isaac_vr_share, "config", "rm75_teleop_control.yaml"
    )

    launch_web = LaunchConfiguration("launch_web")
    launch_control_stack = LaunchConfiguration("launch_control_stack")
    web_port = LaunchConfiguration("web_port")
    websocket_port = LaunchConfiguration("websocket_port")
    robot_urdf = LaunchConfiguration("robot_urdf")

    return LaunchDescription([
        DeclareLaunchArgument("launch_web", default_value="true"),
        DeclareLaunchArgument("launch_control_stack", default_value="true"),
        DeclareLaunchArgument("web_port", default_value="8080"),
        DeclareLaunchArgument("websocket_port", default_value="8443"),
        DeclareLaunchArgument(
            "robot_urdf",
            default_value="/opt/rm75/models/rm75_scout_planning/rm75_scout_planning.urdf",
        ),
        ExecuteProcess(
            cmd=[
                "bash", "-c",
                [
                    "while true; do python3 -m http.server ",
                    web_port,
                    " --bind 0.0.0.0 --directory ",
                    web_root,
                    "; sleep 1; done",
                ],
            ],
            output="screen",
            condition=IfCondition(launch_web),
        ),
        Node(
            package="isaac_vr",
            executable="isaac_vr_control_node",
            name="isaac_vr_control_node",
            output="screen",
            parameters=[
                os.path.join(isaac_vr_share, "config", "isaac_vr.yaml"),
                {"direct_websocket_port": websocket_port},
            ],
        ),
        Node(
            package="rm75_mink_ik",
            executable="rm75_mink_ik_node",
            name="rm75_mink_ik",
            output="screen",
            parameters=[
                os.path.join(mink_share, "config", "rm75_mink.yaml"),
                {
                    "robot_urdf": robot_urdf,
                    "ee_target_topic": "/isaac_vr/right_mapper_pose",
                },
            ],
            condition=IfCondition(launch_control_stack),
        ),
        Node(
            package="rm75_ros2_control",
            executable="rm75_target_mux_node",
            name="rm75_target_mux",
            output="screen",
            parameters=[os.path.join(mux_share, "config", "rm75_target_mux.yaml")],
            condition=IfCondition(launch_control_stack),
        ),
        Node(
            package="rm75_ros2_control",
            executable="rm75_target_adapter_node",
            name="rm75_target_adapter",
            output="screen",
            parameters=[teleop_control_config, {"use_sim_time": True}],
            condition=IfCondition(launch_control_stack),
        ),
        Node(
            package="rm75_ros2_control",
            executable="rm75_trajectory_backend_node",
            name="rm75_trajectory_backend",
            output="screen",
            parameters=[teleop_control_config, {"use_sim_time": True}],
            condition=IfCondition(launch_control_stack),
        ),
    ])
