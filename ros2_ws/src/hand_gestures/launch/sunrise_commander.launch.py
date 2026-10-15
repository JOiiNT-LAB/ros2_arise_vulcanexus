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

A second gesture_commander, named sunrise_commander, that reads the discrete
event names published by the demo adapter (demos/sunrise_interop) and maps them
with config/sunrise_mapping.yaml. It needs the llm_app skill, like the camera one.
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
            'event_topic', default_value='/sunrise/events',
            description='std_msgs/String event names published by the demo adapter'),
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
            'gesture_topic': '',  # no camera gestures: events only
            'event_topic': LaunchConfiguration('event_topic'),
            'mapping_file': LaunchConfiguration('mapping_file'),
            'dry_run': ParameterValue(LaunchConfiguration('dry_run'), value_type=bool),
        }],
    )
    return LaunchDescription(args + [commander])
