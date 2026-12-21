from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument, ExecuteProcess, IncludeLaunchDescription, TimerAction)
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution, PythonExpression
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """
    Un solo comando per accendere un braccio.

    Sim/controller Gazebo (questo package) + IK/FK/gripper/task
    (arise_arm_controller), selezionati entrambi dallo stesso argomento robot:=.

    Richiede che esistano, con lo stesso nome robot:
      - arm_gz_bringup/launch/<robot>.launch.py      (bringup Gazebo)
      - arise_arm_controller/config/robots/<robot>.yaml (profilo di controllo)

    Esempio:
      ros2 launch arm_gz_bringup bringup.launch.py robot:=fr3 enable_llm:=false
      ros2 launch arm_gz_bringup bringup.launch.py robot:=ur10e open_chat:=true
    """
    robot_arg = DeclareLaunchArgument(
        'robot', default_value='fr3',
        description=(
            'Robot da avviare - seleziona sia arm_gz_bringup/launch/<robot>.launch.py '
            'sia arise_arm_controller/config/robots/<robot>.yaml.'
        ),
    )
    enable_realsense_arg = DeclareLaunchArgument('enable_realsense', default_value='false')
    enable_qb_arg = DeclareLaunchArgument('enable_qb', default_value='false')
    enable_llm_arg = DeclareLaunchArgument('enable_llm', default_value='true')
    enable_gestures_arg = DeclareLaunchArgument(
        'enable_gestures', default_value='false',
        description=(
            'Hand gesture control from the webcam (arise_hand_gestures package); its commands '
            'go through llm_app, so it needs enable_llm:=true.'
        ),
    )
    enable_object_locator_arg = DeclareLaunchArgument(
        'enable_object_locator', default_value='false',
        description=(
            'Objects without markers (arise_object_locator package, fr3 only). The segmentation '
            'server runs in its own container: docker compose --profile vision up -d.'
        ),
    )
    enable_web_arg = DeclareLaunchArgument(
        'enable_web', default_value='false',
        description='Operator web page on http://127.0.0.1:8080 (arise_operator_web package).',
    )
    open_chat_arg = DeclareLaunchArgument(
        'open_chat', default_value='false',
        description=(
            'Se true, apre automaticamente "ros2 run arise_llm_app chatlive" in una nuova '
            'finestra terminator (richiede X11/DISPLAY, come RViz/Gazebo - vedi '
            'xhost +local:docker). Ha senso solo con enable_llm:=true (default).'
        ),
    )

    rviz_arg = DeclareLaunchArgument(
        'rviz', default_value='false',
        description=(
            'Open RViz with the robot, TF and camera image. Only the launch files that '
            'declare an "rviz" argument use it (fr3); the others ignore it.'
        ),
    )

    world_arg = DeclareLaunchArgument(
        'world', default_value='empty_camera.sdf',
        description=(
            'Gazebo world in arm_gz_bringup/worlds (fr3 only; ur10e uses world_file). '
            'pick_demo.sdf: table + cube with an ArUco marker, see docs/demo-pick-sim.md. '
            'pick_demo_objects.sdf: the same without markers, for enable_object_locator.'
        ),
    )

    simulator_arg = DeclareLaunchArgument(
        'simulator', default_value='gazebo',
        description='fr3 only: gazebo, or isaac '
                    '(the FR3 runs in ../isaac_robot_sim, scenario fr3_cabinet)')

    robot = LaunchConfiguration('robot')

    sim_bringup = IncludeLaunchDescription(
        PathJoinSubstitution([
            FindPackageShare('arm_gz_bringup'), 'launch', [robot, '.launch.py'],
        ]),
        launch_arguments={
            'rviz': LaunchConfiguration('rviz'),
            'world': LaunchConfiguration('world'),
            'simulator': LaunchConfiguration('simulator'),
        }.items(),
    )

    controller_bringup = IncludeLaunchDescription(
        PathJoinSubstitution([
            FindPackageShare('arise_arm_controller'), 'launch',
            'robot_vision_ik_traj_setup.launch.py',
        ]),
        launch_arguments={
            'robot': robot,
            'enable_realsense': LaunchConfiguration('enable_realsense'),
            'enable_qb': LaunchConfiguration('enable_qb'),
        }.items(),
    )

    # The language, gesture and web front-ends are started here, not by the control stack, which
    # runs without them. Hand gestures send their commands to the llm_app skill.
    # The web page shows the ArUco result image: the operator sees the marker box, and aruco_ros,
    # which works only while its outputs have a subscriber, keeps searching without rqt_image_view.
    marker_image = PythonExpression([
        "'/aruco_markers/result' if '", LaunchConfiguration('marker_ids', default=''),
        "' else '/aruco_single/result'"])
    front_ends = [
        TimerAction(
            period=3.0,
            actions=[IncludeLaunchDescription(
                PathJoinSubstitution([FindPackageShare(package), 'launch', launch_file]),
                launch_arguments=arguments.items())],
            condition=IfCondition(LaunchConfiguration(enable)),
        )
        for package, launch_file, enable, arguments in (
            ('arise_llm_app', 'llm_app.launch.py', 'enable_llm', {}),
            ('arise_hand_gestures', 'hand_gestures.launch.py', 'enable_gestures', {}),
            ('arise_operator_web', 'arise_operator_web.launch.py', 'enable_web',
             {'camera_topic': marker_image}))
    ]

    arise_object_locator = IncludeLaunchDescription(
        PathJoinSubstitution([
            FindPackageShare('arise_object_locator'), 'launch', 'arise_object_locator.launch.py']),
        launch_arguments={'use_sim_time': 'true'}.items(),
        condition=IfCondition(LaunchConfiguration('enable_object_locator')),
    )

    # llm_app parte con 3s di ritardo e poi fa configure/activate: 8s totali
    # danno margine perché il server /skill/llm_app sia pronto prima che chatlive lo interroghi.
    chat_window = TimerAction(
        period=8.0,
        actions=[
            ExecuteProcess(
                # -x (non -e): consuma il resto degli argv come comando+argomenti
                # diretti, senza bisogno che terminator faccia parsing di una stringa
                # con virgolette annidate (ExecuteProcess non passa per una shell qui).
                cmd=[
                    'terminator', '-x', 'bash', '-c',
                    'source /home/rosuser/ros2_ws/install_jazzy/setup.bash '
                    '&& ros2 run arise_llm_app chatlive; exec bash',
                ],
                output='screen',
                condition=IfCondition(LaunchConfiguration('open_chat')),
            )
        ],
    )

    return LaunchDescription([
        robot_arg,
        enable_realsense_arg,
        enable_qb_arg,
        enable_llm_arg,
        enable_gestures_arg,
        enable_object_locator_arg,
        enable_web_arg,
        open_chat_arg,
        rviz_arg,
        world_arg,
        simulator_arg,
        sim_bringup,
        controller_bringup,
        arise_object_locator,
        *front_ends,
        chat_window,
    ])
