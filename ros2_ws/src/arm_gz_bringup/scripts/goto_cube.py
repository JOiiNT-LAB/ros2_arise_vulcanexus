#!/usr/bin/env python3
"""
Move the simulated FR3 relative to grasp_cube (pick demo) or a DIN module (Isaac fr3_panel).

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

Electrical panel (Isaac Sim scenario fr3_panel): any object or slot named on /sim/model_poses.
  goto_cube --object mcb_1                  # 15 cm above the module
  goto_cube --object mcb_1 --height 0       # grasp: the 45 mm front bezel, fingers closing along x
  goto_cube --to slot_A1 --height 0.15      # above slot A1
  goto_cube --to slot_A1 --height 0.005     # place: the held module 5 mm above its seat
  goto_cube --object panel --move-cube 0.52 0.05 --yaw 10   # move the panel (its slots follow)

The target is the TCP (fr3_hand_tcp, between the fingertips); the flange pose sent to the IK
is 0.1034 m above it, with the hand turned like the cube (yaw modulo 90 deg, the shortest way).
For a module, height 0 puts the TCP in the middle of the bezel and the hand is turned 90 deg from
the module's yaw (modulo 180); with --to, the height is from where the held object's frame would be.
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
# Any other object is a DIN module or device lying on its back (isaac_robot_sim fr3_panel, fr3_cabinet):
# fingers across its 45 mm bezel (along the module x). Isaac gives modules at their grip point (middle
# of the bezel) and the slots (slot_A1, ...) where that point is once the module is seated.
# world dynamic poses, bridged by fr3.launch.py (or published by Isaac Sim)
MODEL_POSES_TOPIC = '/sim/model_poses'
# Isaac Sim (isaac_robot_sim): teleports named objects
SET_MODEL_POSES_TOPIC = '/sim/set_model_poses'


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


def flange_target(cube_pos, cube_q, height, dx=0.0, dy=0.0, table=False, zone=False, module=False):
    """
    Flange position and orientation that put the TCP `height` above the cube centre.

    Or above where the cube centre would be on the table / in the drop zone. module=True: the
    TCP `height` above a DIN module's frame (its grip point, mid-bezel), fingers across it.
    """
    x, y, z = cube_pos
    if zone:
        x, y = DROP_ZONE_XY
    z = TABLE_CUBE_Z if (table or zone) else z
    tcp = (x + dx, y + dy, z + height)
    # Any multiple of the object's symmetry grasps it the same way (cube 90 deg, module 180 deg):
    # take the one closest to 0, then turn a module's fingers along its x. Reducing after the turn
    # would tie at +-90 deg for a module at yaw ~0, and pick vs place could flip the wrist.
    sym = math.pi if module else math.pi / 2
    yaw = (_yaw_of(cube_q) + sym / 2) % sym - sym / 2 + (math.pi / 2 if module else 0.0)
    qz = (0.0, 0.0, math.sin(yaw / 2), math.cos(yaw / 2))
    return (tcp[0], tcp[1], tcp[2] + TCP_OFFSET_M), _mul(qz, DOWN_Q)


class GotoCube(Node):

    def __init__(self, names):
        super().__init__('goto_cube')
        self.names = names
        self.poses = {}
        self.result = None
        self.reason = ''
        self.create_subscription(TFMessage, MODEL_POSES_TOPIC, self._on_models, 10)
        self.create_subscription(Bool, '/ik_action_result', self._on_result, 10)
        self.create_subscription(String, '/ik_action_result_reason', self._on_reason, 10)
        self.pub = self.create_publisher(PoseStamped, '/target_cartesian_pose', 10)

    def _on_models(self, msg):
        for t in msg.transforms:
            if t.child_frame_id in self.names:
                self.poses[t.child_frame_id] = t.transform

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


def _move_cube_isaac(name, x, y, yaw):
    """Teleport an object via Isaac Sim's /sim/set_model_poses, keeping its height (the cube: on the
    table); False if nobody listens."""
    from geometry_msgs.msg import TransformStamped
    rclpy.init()
    node = rclpy.create_node('goto_cube_move')
    try:
        pub = node.create_publisher(TFMessage, SET_MODEL_POSES_TOPIC, 10)
        z = []
        node.create_subscription(TFMessage, MODEL_POSES_TOPIC, lambda m: z.extend(
            t.transform.translation.z for t in m.transforms if t.child_frame_id == name), 10)
        end = time.monotonic() + 2.0
        while (pub.get_subscription_count() == 0 or not z) and time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.1)
        if pub.get_subscription_count() == 0 or not z:
            return False
        t = TransformStamped()
        t.header.frame_id, t.child_frame_id = 'world', name
        t.transform.translation.x, t.transform.translation.y = float(x), float(y)
        t.transform.translation.z = TABLE_CUBE_Z if name == CUBE else z[0]
        t.transform.rotation.z, t.transform.rotation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        pub.publish(TFMessage(transforms=[t]))
        time.sleep(0.5)  # let it go out before the node is destroyed
        return True
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


def move_cube(x, y, yaw_deg, name=CUBE):
    """Teleport the cube onto the table: Isaac Sim's topic if present, else Gazebo's set_pose."""
    yaw = math.radians(yaw_deg)
    if _move_cube_isaac(name, x, y, yaw):
        print(f'{name} moved to x={x} y={y} yaw={yaw_deg} deg (Isaac Sim)')
        return True
    if name != CUBE:
        print(f'No {name} on {MODEL_POSES_TOPIC} (Isaac Sim): only the cube moves in Gazebo')
        return False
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
    parser.add_argument('--object', default=CUBE,
                        help=f'object to go to, by its name on {MODEL_POSES_TOPIC} (default %(default)s)')
    parser.add_argument('--to', metavar='FRAME',
                        help=f'go to this frame on {MODEL_POSES_TOPIC} (e.g. slot_A1) holding --object: '
                             'height from where the object frame would be there')
    parser.add_argument('--move-cube', nargs=2, type=float, metavar=('X', 'Y'),
                        help='move the cube (or --object) to X, Y instead of moving the arm')
    parser.add_argument('--yaw', type=float, default=0.0, help='cube yaw for --move-cube [deg]')
    parser.add_argument('--timeout', type=float, default=30.0, help='seconds to wait')
    args, ros_args = parser.parse_known_args()

    if args.move_cube:
        sys.exit(0 if move_cube(*args.move_cube, args.yaw, args.object) else 1)

    rclpy.init(args=[sys.argv[0]] + ros_args)
    frame = args.to or args.object
    node = GotoCube({frame})
    try:
        if not node.spin_until(lambda: frame in node.poses, 5.0):
            print(f'No {frame} on {MODEL_POSES_TOPIC}: is the pick world (world:=pick_demo.sdf) '
                  'or the Isaac scenario with it running?')
            sys.exit(1)
        p, o = node.poses[frame].translation, node.poses[frame].rotation
        pos, q = flange_target((p.x, p.y, p.z), (o.x, o.y, o.z, o.w),
                               args.height, args.dx, args.dy, args.table, args.zone,
                               module=args.object != CUBE)

        target = PoseStamped()
        target.header.frame_id = BASE_FRAME
        target.header.stamp = node.get_clock().now().to_msg()
        target.pose.position.x, target.pose.position.y, target.pose.position.z = pos
        (target.pose.orientation.x, target.pose.orientation.y,
         target.pose.orientation.z, target.pose.orientation.w) = q
        # Let the subscription to /target_cartesian_pose be matched before publishing.
        node.spin_until(lambda: node.pub.get_subscription_count() > 0, 3.0)
        node.pub.publish(target)
        print(f'{frame} at ({p.x:.3f}, {p.y:.3f}, {p.z:.3f}); flange target '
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
