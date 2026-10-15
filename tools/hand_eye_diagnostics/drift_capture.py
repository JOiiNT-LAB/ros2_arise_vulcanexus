"""Drift test + registrazione dati grezzi per ristima hand-eye.

Misura quanto "scivola" il marker nel frame base mentre il braccio si muove
(il marker e' fisicamente fermo, quindi deve restare immobile), e salva i
campioni grezzi cosi' che la trasformazione camera-flangia possa essere
ristimata offline senza passare dall'implementazione Tsai-Lenz.
"""

import json
import time

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from tf2_ros import TransformException
from tf2_ros.buffer import Buffer
from tf2_ros.transform_listener import TransformListener

DURATION_S = 40.0
PERIOD_S = 0.5
OUT = "/tmp/handeye_samples.json"


def main():
    rclpy.init()
    node = Node("drift_capture")
    buf = Buffer()
    TransformListener(buf, node)

    marker_cam = {"msg": None}
    node.create_subscription(
        PoseStamped, "/aruco_single/pose",
        lambda m: marker_cam.__setitem__("msg", m), 10)

    samples = []
    marker_in_base = []

    print("registrazione per {:.0f}s - muovi il braccio in freedrive".format(DURATION_S))
    t0 = time.time()
    next_s = t0
    while time.time() - t0 < DURATION_S:
        rclpy.spin_once(node, timeout_sec=0.05)
        if time.time() < next_s:
            continue
        next_s = time.time() + PERIOD_S

        m = marker_cam["msg"]
        if m is None:
            continue
        try:
            ee = buf.lookup_transform("panda_link0", "panda_link8", rclpy.time.Time())
            mb = buf.lookup_transform("panda_link0", "aruco_marker", rclpy.time.Time())
        except TransformException:
            continue

        et, er = ee.transform.translation, ee.transform.rotation
        mt = mb.transform.translation
        mp, mo = m.pose.position, m.pose.orientation

        samples.append({
            "ee_t": [et.x, et.y, et.z],
            "ee_q": [er.x, er.y, er.z, er.w],
            "marker_cam_t": [mp.x, mp.y, mp.z],
            "marker_cam_q": [mo.x, mo.y, mo.z, mo.w],
        })
        marker_in_base.append((mt.x, mt.y, mt.z))
        print("  {:4.1f}s  marker in base: {:+.4f} {:+.4f} {:+.4f}   flangia: {:+.4f} {:+.4f} {:+.4f}".format(
            time.time() - t0, mt.x, mt.y, mt.z, et.x, et.y, et.z))

    if not samples:
        print("NESSUN campione: marker mai visibile.")
        return

    with open(OUT, "w") as f:
        json.dump(samples, f)

    def spread(rows):
        cols = list(zip(*rows))
        return [max(c) - min(c) for c in cols]

    ee_rows = [s["ee_t"] for s in samples]
    ms, fs = spread(marker_in_base), spread(ee_rows)

    print()
    print("campioni: {}  (salvati in {})".format(len(samples), OUT))
    print("escursione FLANGIA : X {:.4f}  Y {:.4f}  Z {:.4f}  m".format(*fs))
    print("escursione MARKER  : X {:.4f}  Y {:.4f}  Z {:.4f}  m".format(*ms))
    print()
    wm, wf = max(ms), max(fs)
    if wf < 0.05:
        print("VERDETTO: braccio mosso troppo poco ({:.0f} mm), rifai.".format(wf * 1000))
    elif wm < 0.005:
        print("VERDETTO: marker fermo entro {:.1f} mm -> calibrazione BUONA.".format(wm * 1000))
    elif wm < 0.010:
        print("VERDETTO: marker entro {:.1f} mm -> accettabile, migliorabile.".format(wm * 1000))
    else:
        print("VERDETTO: marker scivola di {:.1f} mm su {:.0f} mm di movimento".format(
            wm * 1000, wf * 1000))
        print("          -> calibrazione ancora NON buona.")


if __name__ == "__main__":
    main()
