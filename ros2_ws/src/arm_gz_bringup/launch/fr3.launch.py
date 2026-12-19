import importlib.util
import os

import xacro
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction, \
    RegisterEventHandler
from launch.conditions import IfCondition, LaunchConfigurationEquals
from launch.event_handlers import OnProcessExit
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def _world_file(context):
    """Resolve the world launch arg: a file name in arm_gz_bringup/worlds, or a full path."""
    world = LaunchConfiguration('world').perform(context)
    if os.path.sep in world:
        return world
    return os.path.join(get_package_share_directory('arm_gz_bringup'), 'worlds', world)


def _gazebo(context):
    """
    Start Gazebo without a shell in between, so it stops with the launch.

    ros_gz_sim's gz_sim.launch.py runs `ruby gz sim` through /bin/sh: on shutdown the
    launch's SIGINT only reaches the shell and Gazebo keeps running. Sent to `gz sim`
    itself, SIGINT also stops its server and GUI processes. No pkill either: the container
    shares the host's PID namespace, so a pkill by name also hits other launches' Gazebo.
    The environment is the one gz_sim.launch.py builds (its GazeboRosPaths helper).
    """
    gz_sim_launch = os.path.join(
        get_package_share_directory('ros_gz_sim'), 'launch', 'gz_sim.launch.py')
    spec = importlib.util.spec_from_file_location('ros_gz_sim_gz_sim_launch', gz_sim_launch)
    gz_sim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gz_sim)
    model_paths, plugin_paths = gz_sim.GazeboRosPaths.get_paths()

    ld_library_path = os.environ.get('LD_LIBRARY_PATH', '')
    env = {
        'GZ_SIM_SYSTEM_PLUGIN_PATH': os.pathsep.join(
            [os.environ.get('GZ_SIM_SYSTEM_PLUGIN_PATH', ''), ld_library_path, plugin_paths]),
        'GZ_SIM_RESOURCE_PATH': os.pathsep.join(
            [os.environ.get('GZ_SIM_RESOURCE_PATH', ''), model_paths]),
    }

    args = [_world_file(context), '-r']
    if LaunchConfiguration('gz_gui').perform(context) != 'true':
        args.append('-s')
    return [ExecuteProcess(
        cmd=['gz', 'sim', *args],
        name='gazebo',
        additional_env=env,
        output='screen',
    )]


def _robot_state_publisher(context):
    """Build the FR3 + eye-in-hand camera description (see urdf/fr3_camera.gazebo.xacro)."""
    xacro_file = os.path.join(
        get_package_share_directory('arm_gz_bringup'), 'urdf', 'fr3_camera.gazebo.xacro')
    description = xacro.process_file(xacro_file, mappings={
        'robot_type': 'fr3',
        'hand': 'true',
        'gazebo': 'true',
        'ee_id': 'franka_hand',
        # Position control: on Jazzy franka_gazebo_hardware (effort + gravity compensation) fails
        # with the apt ros2_control ("Failed to build the gravity compensation model").
        'gazebo_effort': 'false',
    }).toxml()
    # Our gz_ros_control parameters after Franka's (config/gz_ros_control.yaml explains why).
    extra = os.path.join(get_package_share_directory('arm_gz_bringup'), 'config',
                         'gz_ros_control.yaml')
    assert description.count('</parameters>') == 1, 'expected one gz_ros2_control <parameters>'
    description = description.replace(
        '</parameters>', f'</parameters><parameters>{extra}</parameters>')
    return [Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        name='robot_state_publisher',
        output='both',
        parameters=[{'robot_description': description, 'use_sim_time': True}],
    )]


def generate_launch_description():
    """
    FR3 in Gazebo with the real robot's eye-in-hand camera (robot:=fr3 of bringup.launch.py).

    The robot is built from our own xacro (franka_gazebo_bringup's launch does not allow
    overriding its description), with the camera placed by the real hand-eye calibration.
    The image is published with the real RealSense topic names, so the vision stack's
    defaults (/camera/camera/color/...) work unchanged, and the base frame is also published
    as panda_link0 (the real robot's name) so poses saved on the real FR3 can be replayed here.

    Needs GZ_IP=127.0.0.1 in this container, otherwise the Gazebo GUI never sees its server
    (docker-compose.yml sets it).
    """
    gz_gui_arg = DeclareLaunchArgument(
        'gz_gui', default_value='true',
        description='Open the Gazebo window (false: simulation server only, e.g. with RViz)')
    rviz_arg = DeclareLaunchArgument('rviz', default_value='false',
                                     description='Open RViz with robot, TF and camera image')
    # The default empty.sdf has no Sensors system: the camera would never render.
    world_arg = DeclareLaunchArgument(
        'world', default_value='empty_camera.sdf',
        description='World in arm_gz_bringup/worlds (or a full path); pick_demo.sdf: table + '
                    'cube with an ArUco marker for the pick demo')

    # Same resource path franka_gazebo_bringup sets, so package://franka_description resolves,
    # plus our models (model://grasp_cube).
    simulator_arg = DeclareLaunchArgument(
        'simulator', default_value='gazebo', choices=['gazebo', 'isaac'],
        description='gazebo: start Gazebo here. isaac: the FR3 runs in Isaac Sim '
                    '(../isaac_robot_sim, scenario fr3_cabinet), which serves ros2_control, /clock, '
                    'the gripper action and the camera itself: only the ROS-side nodes start here')
    # Gazebo-only actions: Isaac Sim provides their counterparts
    # (isaac_robot_sim robotsim/controllers/ros2.py)
    gazebo_only = LaunchConfigurationEquals('simulator', 'gazebo')

    os.environ['GZ_SIM_RESOURCE_PATH'] = os.pathsep.join([
        os.path.dirname(get_package_share_directory('franka_description')),
        get_package_share_directory('franka_gazebo_bringup'),
        os.path.join(get_package_share_directory('arm_gz_bringup'), 'models'),
    ])
    gazebo = OpaqueFunction(function=_gazebo, condition=gazebo_only)

    spawn = Node(
        package='ros_gz_sim', executable='create',
        arguments=['-topic', '/robot_description'],
        output='screen',
        condition=gazebo_only,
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
            '--param-file',
            PathJoinSubstitution([FindPackageShare('arm_gz_bringup'), 'config',
                                  'fr3_controllers_gz.yaml']),
            '-c', '/controller_manager',
            '--controller-manager-timeout', '30',
        ],
        output='screen',
    )

    franka_gripper_controller = Node(
        package='controller_manager', executable='spawner',
        arguments=[
            'franka_gripper',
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
            '/camera_sensor/image@sensor_msgs/msg/Image[gz.msgs.Image',
            '/camera_sensor/depth_image@sensor_msgs/msg/Image[gz.msgs.Image',
            '/camera_sensor/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo',
        ],
        remappings=[
            ('/camera_sensor/image', '/camera/camera/color/image_raw'),
            ('/camera_sensor/depth_image',
             '/camera/camera/aligned_depth_to_color/image_raw'),
            ('/camera_sensor/camera_info', '/camera/camera/color/camera_info'),
        ],
        output='screen',
        condition=gazebo_only,
    )

    # Sim time: the camera images carry Gazebo's clock, and marker_lock rejects detections older
    # than marker_max_tf_age_s against the node clock, so the stack runs on /clock in simulation
    # (use_sim_time in config/robots/fr3.yaml). Pick demo: grasp attach/detach commands to the
    # FR3's DetachableJoint, and the poses of the moving models (the cube) in the world frame
    # (= fr3_link0) as a TFMessage on /sim/model_poses: one transform per model, child_frame_id
    # = model name (the grasp_cube PosePublisher). Not on /tf, which must stay the robot's.
    sim_bridge = Node(
        package='ros_gz_bridge', executable='parameter_bridge', name='sim_bridge',
        arguments=[
            '/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock',
            '/fr3/grasp/attach@std_msgs/msg/Empty]gz.msgs.Empty',
            '/fr3/grasp/detach@std_msgs/msg/Empty]gz.msgs.Empty',
            '/fr3/finger_joint2/cmd_pos@std_msgs/msg/Float64]gz.msgs.Double',
            '/model/grasp_cube/pose@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',
        ],
        remappings=[('/model/grasp_cube/pose', '/sim/model_poses')],
        output='screen',
        condition=gazebo_only,
    )

    # Second finger mirror (Fortress ignores the URDF mimic, see fr3_camera.gazebo.xacro) and
    # fake grasp for the pick demo: attaches the cube when the gripper closes near it (idle
    # when the world has no grasp_cube).
    sim_grasp = Node(
        package='arm_gz_bringup', executable='sim_grasp',
        parameters=[{'use_sim_time': True}],
        output='screen',
        condition=gazebo_only,
    )

    # The real robot calls its base panda_link0 (legacy naming), poses saved there reference it.
    base_alias = Node(
        package='tf2_ros', executable='static_transform_publisher',
        name='panda_link0_alias',
        arguments=['--frame-id', 'fr3_link0', '--child-frame-id', 'panda_link0'],
        output='screen',
    )

    rviz = Node(
        package='rviz2', executable='rviz2', name='rviz2',
        arguments=['-d', PathJoinSubstitution([FindPackageShare('arm_gz_bringup'), 'rviz',
                                               'fr3_camera.rviz'])],
        condition=IfCondition(LaunchConfiguration('rviz')),
        parameters=[{'use_sim_time': True}],
        output='screen',
    )

    return LaunchDescription([
        gz_gui_arg,
        rviz_arg,
        world_arg,
        simulator_arg,
        gazebo,
        OpaqueFunction(function=_robot_state_publisher),
        spawn,
        RegisterEventHandler(OnProcessExit(
            target_action=spawn,
            on_exit=[joint_state_broadcaster, joint_trajectory_controller,
                     franka_gripper_controller]), condition=gazebo_only),
        camera_bridge,
        sim_bridge,
        sim_grasp,
        base_alias,
        rviz,
    ])
