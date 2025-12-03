import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch_ros.actions import Node

def generate_launch_description():
    package_name = 'voice_command_interpreter'
    
    return LaunchDescription([
        Node(
            package=package_name,
            executable='voice_interpreter_node_real',
            name='voice_interpreter_node_real',
            output='screen',
            emulate_tty=True, # Permette l'output colorato
            parameters=[
                # Puoi aggiungere parametri qui se il nodo li supporta
            ]
        )
    ])