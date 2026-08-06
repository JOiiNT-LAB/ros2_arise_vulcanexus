from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    ur_type = LaunchConfiguration("ur_type")

    declared_arguments = [
        DeclareLaunchArgument("ur_type", default_value="ur10e",
                              description="Type of UR robot (ur5e, ur10e, ...)"),
    ]

    ur_sim = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [FindPackageShare("ur_simulation_gz"), "/launch/ur_sim_control.launch.py"]
        ),
        launch_arguments={
            "ur_type": ur_type,
            "description_package": "arm_gz_bringup",
            "description_file": "ur_camera_gripper_gz.urdf.xacro",
            "runtime_config_package": "arm_gz_bringup",
            "controllers_file": "ur_controllers_gz.yaml",
        }.items(),
    )

    gripper_spawner = TimerAction(
        period=8.0,
        actions=[
            Node(
                package="controller_manager",
                executable="spawner",
                arguments=["robotiq_gripper_controller", "-c", "/controller_manager"],
                output="screen",
            )
        ],
    )

    return LaunchDescription(declared_arguments + [ur_sim, gripper_spawner])
