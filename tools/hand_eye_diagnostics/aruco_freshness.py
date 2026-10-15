"""/aruco_single/pose si aggiorna davvero, o ripete lo stesso valore?

Registra ogni messaggio ricevuto con il suo contenuto e stamp. Se il
contenuto resta identico per molti secondi mentre la camera si muove
(il marker e' fermo, quindi un piccolo movimento della camera DEVE cambiare
la posa rilevata), il nodo aruco non sta ri-rilevando, sta ripetendo.
"""

import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node

DURATION_S = 25.0


def main():
    rclpy.init()
    node = Node("aruco_freshness")

    msgs = []

    def cb(msg):
        p, o = msg.pose.position, msg.pose.orientation
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        msgs.append((time.time(), stamp, (p.x, p.y, p.z, o.x, o.y, o.z, o.w)))

    node.create_subscription(PoseStamped, "/aruco_single/pose", cb, 10)

    print("ascolto /aruco_single/pose per {:.0f}s - muovi il braccio, marker inquadrato".format(DURATION_S))
    t0 = time.time()
    while time.time() - t0 < DURATION_S:
        rclpy.spin_once(node, timeout_sec=0.1)

    print("messaggi ricevuti: {}".format(len(msgs)))
    if len(msgs) < 2:
        print("troppo pochi messaggi")
        return

    distinct_stamps = len(set(s for (_, s, _) in msgs))
    distinct_values = len(set(v for (_, _, v) in msgs))
    print("header.stamp distinti : {}".format(distinct_stamps))
    print("valori (pos+quat) distinti: {}".format(distinct_values))

    # quanto e' durata la piu' lunga sequenza di valori IDENTICI consecutivi
    max_run = 1
    run = 1
    for i in range(1, len(msgs)):
        if msgs[i][2] == msgs[i - 1][2]:
            run += 1
            max_run = max(max_run, run)
        else:
            run = 1
    t_span_max_run = None
    if max_run > 1:
        # trova la finestra temporale di quella run
        run = 1
        best_start = 0
        cur_start = 0
        for i in range(1, len(msgs)):
            if msgs[i][2] == msgs[i - 1][2]:
                run += 1
                if run == max_run:
                    best_start = cur_start
            else:
                run = 1
                cur_start = i
        t_span_max_run = msgs[i][0] - msgs[best_start][0] if max_run > 1 else 0

    print("run piu' lunga di valori IDENTICI consecutivi: {} messaggi".format(max_run))
    if t_span_max_run:
        print("   durata di quella run: {:.1f}s".format(t_span_max_run))

    print()
    if distinct_values < len(msgs) * 0.5:
        print("SOSPETTO: molti messaggi ripetono lo stesso valore -> il nodo aruco")
        print("          potrebbe non stare ri-rilevando il marker a ogni frame.")
    else:
        print("OK: i valori cambiano regolarmente, il nodo aruco si aggiorna davvero.")


if __name__ == "__main__":
    main()
