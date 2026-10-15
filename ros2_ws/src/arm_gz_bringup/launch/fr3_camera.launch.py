from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.substitutions import PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """FR3 simulation with the real camera and RViz open (fr3.launch.py with rviz:=true)."""
    return LaunchDescription([
        IncludeLaunchDescription(
            PathJoinSubstitution([FindPackageShare('arm_gz_bringup'), 'launch', 'fr3.launch.py']),
            launch_arguments={'rviz': 'true'}.items(),
        ),
    ])
