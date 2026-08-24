from launch import LaunchDescription
from launch.substitutions import Command, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    """
    Serve solo a far vedere il modello 3D del Franka reale in RViz da questa
    macchina. Il /robot_description "vero" (pubblicato dal robot_state_publisher
    sul PC real-time) referenzia mesh come package://franka_description/... —
    nome pacchetto che qui punta al submodule fr3.yaml (1.6.1, naming fr3_*,
    layout mesh diverso), quindi RViz non le trova.

    Qui pubblichiamo lo stesso URDF panda_* ma costruito dal pacchetto vendorizzato
    (franka_description_panda_legacy), che referenzia le mesh corrette e che
    abbiamo davvero sul disco. Il remap di joint_states a un topic inesistente
    è voluto: senza input questo robot_state_publisher non calcola mai TF, quindi
    non entra in conflitto col /tf reale già pubblicato dall'altro PC (stessi
    nomi di frame panda_* - basta un solo publisher di TF, quello vero).
    """
    robot_description_content = ParameterValue(
        Command([
            'xacro ',
            PathJoinSubstitution([
                FindPackageShare('franka_description_panda_legacy'),
                'robots', 'panda_kinematic.urdf.xacro',
            ]),
            ' hand:=true',
        ]),
        value_type=str,
    )

    robot_state_publisher_node = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        name='robot_state_publisher_rviz_bridge',
        output='screen',
        parameters=[{'robot_description': robot_description_content}],
        remappings=[
            ('robot_description', '/robot_description_rviz'),
            ('joint_states', '/joint_states_rviz_bridge_unused'),
        ],
    )

    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        arguments=[
            '-d', PathJoinSubstitution([
                FindPackageShare('franka_description_panda_legacy'),
                'rviz', 'panda_real.rviz',
            ]),
        ],
    )

    return LaunchDescription([robot_state_publisher_node, rviz_node])
