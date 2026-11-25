#!/usr/bin/env python3
"""
Second finger and fake grasp for the FR3 in Gazebo.

Second finger: fr3_finger_joint2 is a URDF mimic of joint1, which Gazebo Fortress ignores; this
node copies joint1's position to joint2's JointPositionController (fr3_camera.gazebo.xacro), so
both fingers open and close. In every FR3 world.

Fake grasp, pick demo only (worlds/pick_demo.sdf):

Grasping is not simulated: the FR3 model carries a DetachableJoint (urdf/fr3_camera.gazebo.xacro)
that fixes grasp_cube to the hand on /fr3/grasp/attach and releases it on /fr3/grasp/detach.
This node sends them from what the gripper does, so the usual commands (chat, voice, gestures,
saved sequences) pick the cube up:

- the fingers start closing (fr3_finger_joint1 drops below closed_below_m) with the TCP within
  max_distance_m of the cube centre -> attach;
- the fingers reopen above closed_below_m -> detach.

The cube pose comes from the world's dynamic poses (/sim/model_poses, bridged by fr3.launch.py).
The plugin attaches the cube when the simulation starts, so the node detaches it as soon as the
cube pose arrives. Without a grasp_cube in the world it stays idle.
"""

import math

import rclpy
from rclpy.node import Node
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_msgs.msg import Empty, Float64
from tf2_msgs.msg import TFMessage
from tf2_ros import Buffer, TransformListener


class SimGrasp(Node):

    def __init__(self):
        super().__init__('sim_grasp')
        self.declare_parameter('finger_joint', 'fr3_finger_joint1')
        self.declare_parameter('closed_below_m', 0.035)   # per-finger opening; 0.04 = open
        self.declare_parameter('max_distance_m', 0.04)    # TCP to cube centre, to grasp
        self.declare_parameter('base_frame', 'fr3_link0')  # = Gazebo world frame
        self.declare_parameter('tcp_frame', 'fr3_hand_tcp')
        self.declare_parameter('model_poses_topic', '/sim/model_poses')
        self.declare_parameter('cube_model', 'grasp_cube')

        self._finger_joint = self.get_parameter('finger_joint').value
        self._closed_below = self.get_parameter('closed_below_m').value
        self._max_distance = self.get_parameter('max_distance_m').value
        self._base_frame = self.get_parameter('base_frame').value
        self._tcp_frame = self.get_parameter('tcp_frame').value
        self._cube_model = self.get_parameter('cube_model').value

        self._attach_pub = self.create_publisher(Empty, '/fr3/grasp/attach', 10)
        self._detach_pub = self.create_publisher(Empty, '/fr3/grasp/detach', 10)
        self._finger2_pub = self.create_publisher(Float64, '/fr3/finger_joint2/cmd_pos', 10)
        self._tf_buffer = Buffer()
        self._tf_listener = TransformListener(self._tf_buffer, self)

        self._cube = None          # latest cube position (x, y, z) in base_frame
        self._closed = None        # fingers closed at the previous joint_states
        self._attached = False
        self._startup_detaches = 0

        self.create_subscription(
            TFMessage, self.get_parameter('model_poses_topic').value, self._on_models, 10)
        self.create_subscription(JointState, '/joint_states', self._on_joints, 10)
        # The bridge may not be connected to the first message: detach a few times at start.
        self._startup_timer = self.create_timer(0.5, self._startup_detach)

    def _startup_detach(self):
        if self._cube is None:
            return
        self._detach_pub.publish(Empty())
        self._startup_detaches += 1
        if self._startup_detaches >= 4:
            self._startup_timer.cancel()
            self.get_logger().info('grasp_cube found: released from the hand, ready.')

    def _on_models(self, msg):
        for t in msg.transforms:
            if t.child_frame_id == self._cube_model:
                p = t.transform.translation
                self._cube = (p.x, p.y, p.z)

    def _tcp_distance(self):
        # No timeout: waiting inside this callback blocks the node's only thread, /clock stops
        # being processed and, on sim time, the timeout never expires. The listener fills the
        # buffer from its own thread, so the latest transform is already there.
        try:
            t = self._tf_buffer.lookup_transform(self._base_frame, self._tcp_frame, Time())
        except Exception as e:  # noqa: BLE001 - any TF failure means "can't grasp now"
            self.get_logger().warning(f'No TF {self._base_frame} -> {self._tcp_frame}: {e}')
            return None
        tr = t.transform.translation
        return math.dist((tr.x, tr.y, tr.z), self._cube)

    def _on_joints(self, msg):
        if self._finger_joint not in msg.name:
            return
        opening = msg.position[msg.name.index(self._finger_joint)]
        self._finger2_pub.publish(Float64(data=opening))
        if self._cube is None:
            return
        closed = opening < self._closed_below
        was_closed, self._closed = self._closed, closed
        if was_closed is None or closed == was_closed:
            return

        if closed and not self._attached:
            distance = self._tcp_distance()
            if distance is None:
                return
            if distance <= self._max_distance:
                self._attach_pub.publish(Empty())
                self._attached = True
                self.get_logger().info(f'Gripper closed on the cube ({distance * 100:.1f} cm): '
                                       'cube attached.')
            else:
                self.get_logger().info(
                    f'Gripper closed {distance * 100:.1f} cm from the cube '
                    f'(max {self._max_distance * 100:.1f} cm): nothing grasped.')
        elif not closed and self._attached:
            self._detach_pub.publish(Empty())
            self._attached = False
            self.get_logger().info('Gripper opened: cube released.')


def main():
    rclpy.init()
    node = SimGrasp()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
