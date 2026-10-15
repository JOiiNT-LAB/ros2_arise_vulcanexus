"""Verifica calibrazione hand-eye.

Campiona la posizione del marker ArUco espressa nel frame base del robot
mentre il braccio viene mosso a mano. Il marker e' fisicamente fermo, quindi:

  - calibrazione CORRETTA -> la posizione calcolata resta costante (pochi mm
    di rumore) anche cambiando la configurazione del braccio;
  - calibrazione SBAGLIATA -> la posizione calcolata "scivola" al variare
    del punto di vista, ed e' quell'errore che finisce nelle pose salvate.
"""

import time

import rclpy
from rclpy.node import Node
from tf2_ros import TransformException
from tf2_ros.buffer import Buffer
from tf2_ros.transform_listener import TransformListener

DURATION_S = 40.0
PERIOD_S = 1.0


def main():
    rclpy.init()
    node = Node("marker_drift_check")
    buf = Buffer()
    TransformListener(buf, node)

    marker_samples = []
    flange_samples = []

    header = "{:>5} | {:^32} | {:^32}".format(
        "t", "marker in base (x y z)", "flangia in base (x y z)")
    print(header)
    print("-" * len(header))

    t0 = time.time()
    next_sample = t0
    while time.time() - t0 < DURATION_S:
        rclpy.spin_once(node, timeout_sec=0.1)
        if time.time() < next_sample:
            continue
        next_sample = time.time() + PERIOD_S
        try:
            m = buf.lookup_transform("panda_link0", "aruco_marker", rclpy.time.Time())
            f = buf.lookup_transform("panda_link0", "panda_link8", rclpy.time.Time())
        except TransformException:
            print("{:5.1f} | {:^32} |".format(time.time() - t0, "marker non visibile"))
            continue
        mt, ft = m.transform.translation, f.transform.translation
        marker_samples.append((mt.x, mt.y, mt.z))
        flange_samples.append((ft.x, ft.y, ft.z))
        print("{:5.1f} | {:10.4f} {:10.4f} {:10.4f} | {:10.4f} {:10.4f} {:10.4f}".format(
            time.time() - t0, mt.x, mt.y, mt.z, ft.x, ft.y, ft.z))

    print("-" * len(header))
    if not marker_samples:
        print("NESSUN campione: il marker non e' mai stato visibile.")
        return

    def spread(samples):
        cols = list(zip(*samples))
        return [max(c) - min(c) for c in cols]

    ms, fs = spread(marker_samples), spread(flange_samples)
    print("campioni validi: {}".format(len(marker_samples)))
    print("escursione FLANGIA (quanto hai mosso il braccio):")
    print("   X {:.4f} m   Y {:.4f} m   Z {:.4f} m".format(*fs))
    print("escursione MARKER (dovrebbe essere ~0 se la calibrazione e' buona):")
    print("   X {:.4f} m   Y {:.4f} m   Z {:.4f} m".format(*ms))

    worst_marker = max(ms)
    worst_flange = max(fs)
    print()
    if worst_flange < 0.05:
        print("VERDETTO: braccio mosso troppo poco ({:.3f} m) per concludere. Rifai muovendo di piu'.".format(worst_flange))
    elif worst_marker < 0.01:
        print("VERDETTO: marker stabile entro {:.1f} mm -> calibrazione COERENTE.".format(worst_marker * 1000))
    else:
        print("VERDETTO: marker si sposta di {:.1f} mm muovendo il braccio di {:.0f} mm".format(
            worst_marker * 1000, worst_flange * 1000))
        print("          -> calibrazione hand-eye SOSPETTA, va rifatta.")


if __name__ == "__main__":
    main()
