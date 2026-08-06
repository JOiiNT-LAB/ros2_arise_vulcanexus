from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """
    Un solo comando per accendere un braccio: sim/controller Gazebo (questo
    package) + IK/FK/gripper/task (generic_arm_controller), selezionati
    entrambi dallo stesso argomento robot:=.

    Richiede che esistano, con lo stesso nome robot:
      - arm_gz_bringup/launch/<robot>.launch.py      (bringup Gazebo)
      - generic_arm_controller/config/robots/<robot>.yaml (profilo di controllo)

    Esempio:
      ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 enable_llm:=false
    """
    robot_arg = DeclareLaunchArgument(
        'robot', default_value='ur10e',
        description=(
            'Robot da avviare - seleziona sia arm_gz_bringup/launch/<robot>.launch.py '
            'sia generic_arm_controller/config/robots/<robot>.yaml.'
        ),
    )
    enable_realsense_arg = DeclareLaunchArgument('enable_realsense', default_value='false')
    enable_qb_arg = DeclareLaunchArgument('enable_qb', default_value='false')
    enable_llm_arg = DeclareLaunchArgument('enable_llm', default_value='true')

    robot = LaunchConfiguration('robot')

    sim_bringup = IncludeLaunchDescription(
        PathJoinSubstitution([
            FindPackageShare('arm_gz_bringup'), 'launch', [robot, '.launch.py'],
        ]),
    )

    controller_bringup = IncludeLaunchDescription(
        PathJoinSubstitution([
            FindPackageShare('generic_arm_controller'), 'launch',
            'robot_vision_ik_traj_setup.launch.py',
        ]),
        launch_arguments={
            'robot': robot,
            'enable_realsense': LaunchConfiguration('enable_realsense'),
            'enable_qb': LaunchConfiguration('enable_qb'),
            'enable_llm': LaunchConfiguration('enable_llm'),
        }.items(),
    )

    return LaunchDescription([
        robot_arg,
        enable_realsense_arg,
        enable_qb_arg,
        enable_llm_arg,
        sim_bringup,
        controller_bringup,
    ])
