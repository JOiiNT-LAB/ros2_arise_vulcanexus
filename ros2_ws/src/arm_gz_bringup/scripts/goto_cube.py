#!/usr/bin/env python3
"""
Move the simulated FR3 relative to grasp_cube (pick demo, worlds/pick_demo.sdf).

In the real cell the operator guides the arm by hand; in simulation this command takes its
place. It reads the cube pose from Gazebo, publishes one flange pose on /target_cartesian_pose
(same path as any other Cartesian move: IK safety checks included) and waits for the outcome.
Then save the pose as usual: chat, voice or gestures.

  goto_cube                       # 15 cm above the cube, hand pointing down (marker in view)
  goto_cube --height 0            # grasp: fingertips at the cube centre
  goto_cube --height 0.15         # lift (with the cube attached it follows the hand)
  goto_cube --zone --height 0     # place in the drop zone drawn on the table
  goto_cube --dy 0.2 --height 0 --table   # place 20 cm to the left, on the table
  goto_cube --move-cube 0.45 -0.15 [--yaw 30]   # move the cube itself (versatility scene)

The target is the TCP (fr3_hand_tcp, between the fingertips); the flange pose sent to the IK
is 0.1034 m above it, with the hand turned like the cube (yaw modulo 90 deg, the shortest way).
"""

import argparse
import math
import subprocess
import sys
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from std_msgs.msg import Bool, String
from tf2_msgs.msg import TFMessage

BASE_FRAME = 'fr3_link0'        # = Gazebo world frame in pick_demo.sdf
TCP_OFFSET_M = 0.1034           # fr3_hand -> fr3_hand_tcp, along the hand z (pointing down)
TABLE_CUBE_Z = 0.231            # cube centre resting on the table (top at 0.20, cube 6 cm)
DROP_ZONE_XY = (0.45, 0.25)     # centre of the drop zone drawn on the table (pick_demo.sdf)
# Flange orientation with the hand pointing down, fingers along the world y axis (home pose).
DOWN_Q = (0.9238795, -0.3826834, 0.0, 0.0)   # x, y, z, w
WORLD = 'pick_demo'
CUBE = 'grasp_cube'
MODEL_POSES_TOPIC = '/sim/model_poses'   # world dynamic poses, bridged by fr3.launch.py (or Isaac Sim)
SET_MODEL_POSES_TOPIC = '/sim/set_model_poses'  # Isaac Sim (isaac_robot_sim): teleports named objects


def _yaw_of(q):
    x, y, z, w = q
    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


def _mul(a, b):
    """Hamilton product of two (x, y, z, w) quaternions."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def flange_target(cube_pos, cube_q, height, dx=0.0, dy=0.0, table=False, zone=False):
    """Flange position and orientation that put the TCP `height` above the cube centre
    (or above where the cube centre would be on the table / in the drop zone)."""
    x, y, z = cube_pos
    if zone:
        x, y = DROP_ZONE_XY
    z = TABLE_CUBE_Z if (table or zone) else z
    tcp = (x + dx, y + dy, z + height)
    # The cube is square: any multiple of 90 deg grasps it, take the closest to the home yaw.
    yaw = (_yaw_of(cube_q) + math.pi / 4) % (math.pi / 2) - math.pi / 4
    qz = (0.0, 0.0, math.sin(yaw / 2), math.cos(yaw / 2))
    return (tcp[0], tcp[1], tcp[2] + TCP_OFFSET_M), _mul(qz, DOWN_Q)


class GotoCube(Node):

    def __init__(self):
        super().__init__('goto_cube')
        self.cube = None
        self.result = None
        self.reason = ''
        self.create_subscription(TFMessage, MODEL_POSES_TOPIC, self._on_models, 10)
        self.create_subscription(Bool, '/ik_action_result', self._on_result, 10)
        self.create_subscription(String, '/ik_action_result_reason', self._on_reason, 10)
        self.pub = self.create_publisher(PoseStamped, '/target_cartesian_pose', 10)

    def _on_models(self, msg):
        for t in msg.transforms:
            if t.child_frame_id == CUBE:
                self.cube = t.transform

    def _on_result(self, msg):
        self.result = msg.data

    def _on_reason(self, msg):
        self.reason = msg.data

    def spin_until(self, condition, timeout_s):
        end = self.get_clock().now().nanoseconds + timeout_s * 1e9
        while rclpy.ok() and not condition():
            if self.get_clock().now().nanoseconds > end:
                return False
            rclpy.spin_once(self, timeout_sec=0.1)
        return True


def _move_cube_isaac(x, y, yaw):
    """Teleport the cube through Isaac Sim's /sim/set_model_poses; False if nobody listens (Gazebo)."""
    from geometry_msgs.msg import TransformStamped
    rclpy.init()
    node = rclpy.create_node('goto_cube_move')
    try:
        pub = node.create_publisher(TFMessage, SET_MODEL_POSES_TOPIC, 10)
        end = time.monotonic() + 2.0
        while pub.get_subscription_count() == 0 and time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.1)
        if pub.get_subscription_count() == 0:
            return False
        t = TransformStamped()
        t.header.frame_id, t.child_frame_id = 'world', CUBE
        t.transform.translation.x, t.transform.translation.y = float(x), float(y)
        t.transform.translation.z = TABLE_CUBE_Z
        t.transform.rotation.z, t.transform.rotation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        pub.publish(TFMessage(transforms=[t]))
        time.sleep(0.5)  # let it go out before the node is destroyed
        return True
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def move_cube(x, y, yaw_deg):
    """Teleport the cube onto the table: Isaac Sim's topic if it is there, else Gazebo's set_pose service."""
    yaw = math.radians(yaw_deg)
    if _move_cube_isaac(x, y, yaw):
        print(f'Cube moved to x={x} y={y} yaw={yaw_deg} deg (Isaac Sim)')
        return True
    req = (f'name: "{CUBE}", position: {{x: {x}, y: {y}, z: {TABLE_CUBE_Z}}}, '
           f'orientation: {{z: {math.sin(yaw / 2)}, w: {math.cos(yaw / 2)}}}')
    cmd = ['ign', 'service', '-s', f'/world/{WORLD}/set_pose',
           '--reqtype', 'ignition.msgs.Pose', '--reptype', 'ignition.msgs.Boolean',
           '--timeout', '2000', '--req', req]
    out = subprocess.run(cmd, capture_output=True, text=True)
    ok = out.returncode == 0 and 'true' in out.stdout
    print(f'Cube moved to x={x} y={y} yaw={yaw_deg} deg' if ok
          else f'set_pose failed: {out.stdout.strip()} {out.stderr.strip()}')
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--height', type=float, default=0.15,
                        help='TCP height above the cube centre [m] (0 = grasp)')
    parser.add_argument('--dx', type=float, default=0.0, help='offset along world x [m]')
    parser.add_argument('--dy', type=float, default=0.0, help='offset along world y [m]')
    parser.add_argument('--table', action='store_true',
                        help='height measured from a cube resting on the table, not from the '
                             'cube itself (to place a cube the hand is holding)')
    parser.add_argument('--zone', action='store_true',
                        help='target the drop zone drawn on the table instead of the cube '
                             '(height measured from a cube resting there)')
    parser.add_argument('--move-cube', nargs=2, type=float, metavar=('X', 'Y'),
                        help='move the cube onto the table at X, Y instead of moving the arm')
    parser.add_argument('--yaw', type=float, default=0.0, help='cube yaw for --move-cube [deg]')
    parser.add_argument('--timeout', type=float, default=30.0, help='seconds to wait')
    args, ros_args = parser.parse_known_args()

    if args.move_cube:
        sys.exit(0 if move_cube(*args.move_cube, args.yaw) else 1)

    rclpy.init(args=[sys.argv[0]] + ros_args)
    node = GotoCube()
    try:
        if not node.spin_until(lambda: node.cube is not None, 5.0):
            print(f'No {CUBE} on {MODEL_POSES_TOPIC}: is the pick world running '
                  '(world:=pick_demo.sdf)?')
            sys.exit(1)
        p, o = node.cube.translation, node.cube.rotation
        pos, q = flange_target((p.x, p.y, p.z), (o.x, o.y, o.z, o.w),
                               args.height, args.dx, args.dy, args.table, args.zone)

        target = PoseStamped()
        target.header.frame_id = BASE_FRAME
        target.header.stamp = node.get_clock().now().to_msg()
        target.pose.position.x, target.pose.position.y, target.pose.position.z = pos
        (target.pose.orientation.x, target.pose.orientation.y,
         target.pose.orientation.z, target.pose.orientation.w) = q
        # Let the subscription to /target_cartesian_pose be matched before publishing.
        node.spin_until(lambda: node.pub.get_subscription_count() > 0, 3.0)
        node.pub.publish(target)
        print(f'Cube at ({p.x:.3f}, {p.y:.3f}, {p.z:.3f}); flange target '
              f'({pos[0]:.3f}, {pos[1]:.3f}, {pos[2]:.3f}) in {BASE_FRAME}.')

        if not node.spin_until(lambda: node.result is not None, args.timeout):
            print(f'No /ik_action_result within {args.timeout:.0f} s.')
            sys.exit(1)
        if node.result:
            print('Arrived.')
        else:
            print(f'Refused or failed: {node.reason}')
            sys.exit(1)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
