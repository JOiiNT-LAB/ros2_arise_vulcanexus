"""La FK di fk_node (/fk_pose) coincide con la TF di robot_state_publisher?

Se non coincidono, la calibrazione hand-eye viene alimentata con pose del
braccio incoerenti con l'albero TF, e il risultato esce sistematicamente
sbagliato anche con un algoritmo corretto.
"""

import math
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from tf2_ros import TransformException
from tf2_ros.buffer import Buffer
from tf2_ros.transform_listener import TransformListener


def main():
    rclpy.init()
    node = Node("fk_vs_tf")
    buf = Buffer()
    TransformListener(buf, node)

    latest = {"pose": None}
    node.create_subscription(
        PoseStamped, "/fk_pose", lambda m: latest.__setitem__("pose", m), 10)

    diffs = []
    t0 = time.time()
    while time.time() - t0 < 10.0:
        rclpy.spin_once(node, timeout_sec=0.1)
        if latest["pose"] is None:
            continue
        try:
            tf = buf.lookup_transform("panda_link0", "panda_link8", rclpy.time.Time())
        except TransformException:
            continue
        p = latest["pose"].pose.position
        t = tf.transform.translation
        d = math.dist((p.x, p.y, p.z), (t.x, t.y, t.z))
        diffs.append((d, (p.x, p.y, p.z), (t.x, t.y, t.z)))
        time.sleep(0.5)

    if not diffs:
        print("dati insufficienti")
        return

    worst = max(diffs, key=lambda e: e[0])
    mean = sum(e[0] for e in diffs) / len(diffs)
    print("campioni: {}".format(len(diffs)))
    print("differenza posizione /fk_pose vs TF:")
    print("   media {:.4f} m   massima {:.4f} m".format(mean, worst[0]))
    print()
    print("esempio (campione peggiore):")
    print("   /fk_pose : {:+.4f} {:+.4f} {:+.4f}".format(*worst[1]))
    print("   TF       : {:+.4f} {:+.4f} {:+.4f}".format(*worst[2]))
    print()
    if mean < 0.002:
        print("-> COINCIDONO: fk_node e robot_state_publisher sono coerenti.")
    else:
        print("-> NON coincidono ({:.1f} mm): la calibrazione riceve pose".format(mean * 1000))
        print("   del braccio incoerenti con l'albero TF.")


if __name__ == "__main__":
    main()
