#!/usr/bin/env python3
"""
Accuracy of arise_object_locator in Gazebo: its pose of the red cube against the simulator's.

With pick_demo_objects.sdf, the control stack, arise_object_locator and its server running:

  check_locator              # 20 positions and angles, in the area the arm can watch
  check_locator --runs 5

The arm goes to the viewing pose, then the cube is moved and located again and again.
Exit code 0 if at least 95% of the runs are within 5 mm and 3 deg.
"""

import argparse
import math
import random
import subprocess
import sys
import time

from geometry_msgs.msg import PoseStamped
from arise_object_locator_msgs.srv import LocateObject
import rclpy
from rclpy.duration import Duration
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.time import Time
from std_msgs.msg import Bool
from tf2_geometry_msgs import do_transform_pose
from tf2_msgs.msg import TFMessage
from tf2_ros import Buffer, TransformListener

BASE_FRAME = 'fr3_link0'
CUBE = 'grasp_cube'
HALF_CUBE_M = 0.03
MAX_ERROR_M, MAX_ERROR_DEG = 0.005, 3.0
VIEW_POSITION = (0.40, 0.0, 0.60)
VIEW_ORIENTATION = (0.9239, -0.3827, 0.0, 0.0)


def yaw_deg(q):
    return math.degrees(math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y ** 2 + q.z ** 2)))


class Check(Node):

    def __init__(self):
        super().__init__('check_locator', parameter_overrides=[
            Parameter('use_sim_time', value=True)])
        self.cube = None
        self.arrived = None
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, self)
        self.create_subscription(TFMessage, '/sim/model_poses', self._on_models, 10)
        self.create_subscription(Bool, '/ik_action_result', self._on_arrived, 10)
        self.target = self.create_publisher(PoseStamped, '/target_cartesian_pose', 10)
        self.client = self.create_client(LocateObject, '/locate_object')

    def _on_models(self, msg):
        self.cube = next((t.transform for t in msg.transforms if t.child_frame_id == CUBE),
                         self.cube)

    def _on_arrived(self, msg):
        self.arrived = msg.data

    def spin_for(self, seconds, until=lambda: False):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            rclpy.spin_once(self, timeout_sec=0.05)
        return until()

    def go_to_view(self):
        pose = PoseStamped()
        pose.header.frame_id = BASE_FRAME
        p, o = pose.pose.position, pose.pose.orientation
        p.x, p.y, p.z = VIEW_POSITION
        o.x, o.y, o.z, o.w = VIEW_ORIENTATION
        self.spin_for(5, lambda: self.target.get_subscription_count() > 0)
        self.target.publish(pose)
        return self.spin_for(30, lambda: self.arrived is not None) and self.arrived

    def locate(self, name):
        future = self.client.call_async(LocateObject.Request(object_name=name))
        self.spin_for(30, future.done)
        return future.result() if future.done() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().split('\n')[0])
    parser.add_argument('--runs', type=int, default=20)
    parser.add_argument('--object', default='red cube', help='description given to the locator')
    args = parser.parse_args()
    rclpy.init()
    node = Check()
    if not node.client.wait_for_service(timeout_sec=10) or not node.go_to_view():
        sys.exit('No /locate_object, or the arm did not reach the viewing pose.')

    rng, good, times = random.Random(1), 0, []
    for i in range(args.runs):
        x, y, yaw = rng.uniform(0.40, 0.55), rng.uniform(-0.10, 0.10), rng.uniform(-45, 45)
        subprocess.run(['ros2', 'run', 'arm_gz_bringup', 'goto_cube', '--move-cube',
                        f'{x:.3f}', f'{y:.3f}', '--yaw', f'{yaw:.1f}'],
                       check=True, stdout=subprocess.DEVNULL)
        node.spin_for(1.0)
        begin = time.monotonic()
        answer = node.locate(args.object)
        times.append(time.monotonic() - begin)
        label = f'{i + 1:2}  x={x:.3f} y={y:+.3f} yaw={yaw:+5.1f}'
        if answer is None or not answer.success:
            print(f'{label}  FAILED: {answer.message if answer else "no answer"}', flush=True)
            continue
        tf = node.tf.lookup_transform(BASE_FRAME, answer.pose.header.frame_id, Time(),
                                      timeout=Duration(seconds=1))
        found = do_transform_pose(answer.pose.pose, tf)
        true = node.cube
        dx, dy, dz = (found.position.x - true.translation.x,
                      found.position.y - true.translation.y,
                      found.position.z - true.translation.z - HALF_CUBE_M)
        error = math.sqrt(dx * dx + dy * dy + dz * dz)
        turn = (yaw_deg(found.orientation) - yaw_deg(true.rotation) + 45) % 90 - 45
        ok = error <= MAX_ERROR_M and abs(turn) <= MAX_ERROR_DEG
        good += ok
        print(f'{label}  error {error * 1000:4.1f} mm ({dx * 1000:+.1f} {dy * 1000:+.1f} '
              f'{dz * 1000:+.1f})  {turn:+.1f} deg  score {answer.score:.2f}  '
              f'{"ok" if ok else "OUT"}', flush=True)
    print(f'{good}/{args.runs} within {MAX_ERROR_M * 1000:.0f} mm and {MAX_ERROR_DEG:.0f} deg; '
          f'{sum(times) / len(times):.2f} s per call, max {max(times):.2f} s')
    sys.exit(0 if good >= 0.95 * args.runs else 1)


if __name__ == '__main__':
    main()
