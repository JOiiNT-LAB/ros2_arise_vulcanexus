# Copyright 2026 JOiiNT-LAB
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""
Gesture commander for Sunrise events (ARISE interoperability demo).

A second gesture_commander, named sunrise_commander, that subscribes directly to the
topics Sunrise publishes (sunrise_msgs) and maps them with config/sunrise_mapping.yaml.
It needs sunrise_msgs (built from the Sunrise repository, see the Dockerfile) and the
llm_app skill, like the camera commander.
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    config_dir = PathJoinSubstitution([FindPackageShare('hand_gestures'), 'config'])
    args = [
        DeclareLaunchArgument(
            'gesture_topic', default_value='/human/body/person1/gesture',
            description='sunrise_msgs/Gesture published by Sunrise (Tactigon or its mock)'),
        DeclareLaunchArgument(
            'speech_topic', default_value='/human/voices/person1/livespeech',
            description='sunrise_msgs/Transcription published by Sunrise'),
        DeclareLaunchArgument(
            'mapping_file',
            default_value=PathJoinSubstitution([config_dir, 'sunrise_mapping.yaml']),
            description='Sunrise event -> intents mapping'),
        DeclareLaunchArgument(
            'dry_run', default_value='false',
            description='Log the intents instead of sending them'),
    ]
    commander = Node(
        package='hand_gestures',
        executable='gesture_commander',
        name='sunrise_commander',
        output='screen',
        parameters=[{
            'gesture_topic': '',  # no camera gestures: Sunrise only
            'sunrise_gesture_topic': LaunchConfiguration('gesture_topic'),
            'sunrise_speech_topic': LaunchConfiguration('speech_topic'),
            'mapping_file': LaunchConfiguration('mapping_file'),
            'dry_run': ParameterValue(LaunchConfiguration('dry_run'), value_type=bool),
        }],
    )
    return LaunchDescription(args + [commander])
