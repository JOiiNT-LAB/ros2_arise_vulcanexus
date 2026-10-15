import os

import xacro
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction, \
    RegisterEventHandler
from launch.conditions import IfCondition
from launch.event_handlers import OnProcessExit
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def _robot_state_publisher(context):
    """Build the FR3 + eye-in-hand camera description (see urdf/fr3_camera.gazebo.xacro)."""
    xacro_file = os.path.join(
        get_package_share_directory('arm_gz_bringup'), 'urdf', 'fr3_camera.gazebo.xacro')
    description = xacro.process_file(xacro_file, mappings={
        'robot_type': 'fr3',
        'hand': 'true',
        'gazebo': 'true',
        'ee_id': 'franka_hand',
        'gazebo_effort': 'true',
    }).toxml()
    return [Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        name='robot_state_publisher',
        output='both',
        parameters=[{'robot_description': description}],
    )]


def generate_launch_description():
    """
    FR3 in Gazebo with the real robot's eye-in-hand camera, plus RViz.

    Same as fr3.launch.py (joint_trajectory_controller on top of franka_gazebo_bringup's
    setup) but the robot is built from our own xacro, which franka_gazebo_bringup's launch
    does not allow overriding. The camera is published with the real RealSense topic names,
    so the vision stack's defaults (/camera/camera/color/...) work unchanged.

    Needs IGN_IP=127.0.0.1 in this container, otherwise the Gazebo GUI never sees its server.
    """
    rviz_arg = DeclareLaunchArgument('rviz', default_value='true',
                                     description='Open RViz with robot, TF and camera image')

    # Same resource path franka_gazebo_bringup sets, so package://franka_description resolves.
    os.environ['GZ_SIM_RESOURCE_PATH'] = os.pathsep.join([
        os.path.dirname(get_package_share_directory('franka_description')),
        get_package_share_directory('franka_gazebo_bringup'),
    ])

    # The default empty.sdf has no Sensors system: the camera would never render.
    world_file = os.path.join(
        get_package_share_directory('arm_gz_bringup'), 'worlds', 'empty_camera.sdf')
    gazebo = IncludeLaunchDescription(
        PathJoinSubstitution([FindPackageShare('ros_gz_sim'), 'launch', 'gz_sim.launch.py']),
        launch_arguments={'gz_args': f'{world_file} -r'}.items(),
    )

    spawn = Node(
        package='ros_gz_sim', executable='create',
        arguments=['-topic', '/robot_description'],
        output='screen',
    )

    joint_state_broadcaster = Node(
        package='controller_manager', executable='spawner',
        arguments=['joint_state_broadcaster', '-c', '/controller_manager',
                   '--controller-manager-timeout', '30'],
        output='screen',
    )
    joint_trajectory_controller = Node(
        package='controller_manager', executable='spawner',
        arguments=[
            'joint_trajectory_controller',
            '--controller-type', 'joint_trajectory_controller/JointTrajectoryController',
            '--param-file',
            PathJoinSubstitution([FindPackageShare('arm_gz_bringup'), 'config',
                                  'fr3_controllers_gz.yaml']),
            '-c', '/controller_manager',
            '--controller-manager-timeout', '30',
        ],
        output='screen',
    )

    camera_bridge = Node(
        package='ros_gz_bridge', executable='parameter_bridge',
        arguments=[
            '/camera_sensor/image_raw@sensor_msgs/msg/Image[ignition.msgs.Image',
            '/camera_sensor/camera_info@sensor_msgs/msg/CameraInfo[ignition.msgs.CameraInfo',
        ],
        remappings=[
            ('/camera_sensor/image_raw', '/camera/camera/color/image_raw'),
            ('/camera_sensor/camera_info', '/camera/camera/color/camera_info'),
        ],
        output='screen',
    )

    rviz = Node(
        package='rviz2', executable='rviz2', name='rviz2',
        arguments=['-d', PathJoinSubstitution([FindPackageShare('arm_gz_bringup'), 'rviz',
                                               'fr3_camera.rviz'])],
        condition=IfCondition(LaunchConfiguration('rviz')),
        output='screen',
    )

    return LaunchDescription([
        rviz_arg,
        gazebo,
        OpaqueFunction(function=_robot_state_publisher),
        spawn,
        RegisterEventHandler(OnProcessExit(
            target_action=spawn,
            on_exit=[joint_state_broadcaster, joint_trajectory_controller])),
        camera_bridge,
        rviz,
    ])
