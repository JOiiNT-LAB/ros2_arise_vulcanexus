"""Quale dei due topic di ingresso della calibrazione hand-eye e' muto."""

import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node

WATCH_S = 12.0
TOPICS = ("/fk_pose", "/aruco_single/pose")


def main():
    rclpy.init()
    node = Node("calib_inputs_check")

    counts = {t: 0 for t in TOPICS}
    last = {t: None for t in TOPICS}

    def make_cb(topic):
        def cb(msg):
            counts[topic] += 1
            last[topic] = msg
        return cb

    for t in TOPICS:
        node.create_subscription(PoseStamped, t, make_cb(t), 10)

    t0 = time.time()
    while time.time() - t0 < WATCH_S:
        rclpy.spin_once(node, timeout_sec=0.1)

    for t in TOPICS:
        n = counts[t]
        stato = "OK" if n else "MUTO"
        print("{:<22} {:5d} msg in {:.0f}s   [{}]".format(t, n, WATCH_S, stato))
        m = last[t]
        if m is not None:
            p = m.pose.position
            print("    frame={}  pos=({:.4f}, {:.4f}, {:.4f})".format(
                m.header.frame_id, p.x, p.y, p.z))

    if all(counts.values()):
        print("\n-> entrambi presenti: /calibration_take_pose dovrebbe funzionare.")
    else:
        muti = [t for t in TOPICS if not counts[t]]
        print("\n-> manca: {}".format(", ".join(muti)))


if __name__ == "__main__":
    main()
