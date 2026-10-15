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

"""Camera (optional) + hand gesture detector + gesture commander."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    config_dir = PathJoinSubstitution([FindPackageShare('hand_gestures'), 'config'])
    args = [
        DeclareLaunchArgument(
            'start_camera', default_value='true',
            description='Start a v4l2_camera node on video_device (false: use image_topic as is)'),
        DeclareLaunchArgument(
            'video_device', default_value='/dev/video0',
            description='Webcam device for start_camera'),
        DeclareLaunchArgument(
            'image_topic', default_value='/gesture_camera/image_raw',
            description='rgb8/bgr8 image the detector reads (e.g. '
                        '/camera/camera/color/image_raw for the RealSense)'),
        DeclareLaunchArgument(
            'params_file', default_value=PathJoinSubstitution([config_dir, 'hand_gestures.yaml']),
            description='Parameters of the detector and the commander'),
        DeclareLaunchArgument(
            'mapping_file',
            default_value=PathJoinSubstitution([config_dir, 'gesture_mapping.yaml']),
            description='Gesture -> intents mapping'),
        DeclareLaunchArgument(
            'dry_run', default_value='false',
            description='Log the intents instead of sending them (tuning without a robot)'),
        DeclareLaunchArgument(
            'publish_debug_image', default_value='false',
            description='Publish ~/debug_image with the hand skeleton and the gesture'),
    ]

    camera = Node(
        package='v4l2_camera',
        executable='v4l2_camera_node',
        namespace='gesture_camera',
        name='v4l2_camera',
        output='screen',
        parameters=[{
            'video_device': LaunchConfiguration('video_device'),
            'image_size': [640, 480],
            'output_encoding': 'rgb8',
        }],
        condition=IfCondition(LaunchConfiguration('start_camera')),
    )
    detector = Node(
        package='hand_gestures',
        executable='hand_gesture_detector',
        output='screen',
        parameters=[LaunchConfiguration('params_file'), {
            'image_topic': LaunchConfiguration('image_topic'),
            'publish_debug_image': ParameterValue(
                LaunchConfiguration('publish_debug_image'), value_type=bool),
        }],
    )
    commander = Node(
        package='hand_gestures',
        executable='gesture_commander',
        output='screen',
        parameters=[LaunchConfiguration('params_file'), {
            'mapping_file': LaunchConfiguration('mapping_file'),
            'dry_run': ParameterValue(LaunchConfiguration('dry_run'), value_type=bool),
        }],
    )
    return LaunchDescription(args + [camera, detector, commander])
