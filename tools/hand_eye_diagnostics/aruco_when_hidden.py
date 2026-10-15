"""aruco_single continua a pubblicare quando il marker e' coperto?

Se si, e con quali valori: se sono statici (ripete l'ultima posa nota) e'
un comportamento del nodo aruco stesso, non un problema nostro.
"""

import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node

DURATION_S = 40.0


def main():
    rclpy.init()
    node = Node("aruco_when_hidden")
    msgs = []
    node.create_subscription(
        PoseStamped, "/aruco_single/pose",
        lambda m: msgs.append((time.time(), m.pose.position.x, m.pose.position.y, m.pose.position.z)),
        10)

    print("marker COPERTO per {:.0f}s...".format(DURATION_S))
    t0 = time.time()
    while time.time() - t0 < DURATION_S:
        rclpy.spin_once(node, timeout_sec=0.1)

    print("messaggi ricevuti mentre coperto: {}".format(len(msgs)))
    if not msgs:
        print("-> zero messaggi: il nodo NON pubblica quando il marker e' coperto (atteso).")
        return

    first, last = msgs[0], msgs[-1]
    print("primo : t={:5.1f}s  pos=({:.4f},{:.4f},{:.4f})".format(first[0]-t0, *first[1:]))
    print("ultimo: t={:5.1f}s  pos=({:.4f},{:.4f},{:.4f})".format(last[0]-t0, *last[1:]))
    distinct = len(set(m[1:] for m in msgs))
    print("valori distinti: {} su {} messaggi".format(distinct, len(msgs)))
    if distinct <= 2:
        print("-> il nodo CONTINUA a pubblicare l'ultima posa nota anche a marker coperto.")
        print("   E' un comportamento di aruco_single stesso: la TF 'aruco_marker' non")
        print("   sparisce mai finche' il nodo resta vivo, quindi tf2 la trova sempre")
        print("   valida e il nostro fallback non puo' mai scattare.")
    else:
        print("-> i valori cambiano: aruco_single sta rilevando qualcosa, marker davvero coperto?")


if __name__ == "__main__":
    main()
