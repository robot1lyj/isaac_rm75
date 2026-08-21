from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    config = PathJoinSubstitution([
        FindPackageShare("rm75_vr_teleop"),
        "config",
        "rm75_vr.yaml",
    ])
    return LaunchDescription([
        DeclareLaunchArgument("controller_side", default_value="right"),
        DeclareLaunchArgument("direct_websocket_port", default_value="8443"),
        Node(
            package="rm75_vr_teleop",
            executable="rm75_vr_teleop_node",
            name="rm75_vr_teleop",
            output="screen",
            parameters=[
                config,
                {
                    "controller_side": LaunchConfiguration("controller_side"),
                    "direct_websocket_port": LaunchConfiguration("direct_websocket_port"),
                },
            ],
        ),
    ])
