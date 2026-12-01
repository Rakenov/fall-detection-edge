"""Variables cinemáticas del Capítulo II (ecuaciones 2.1, 2.2 y 2.3)."""
import math

import numpy as np


class KinematicCalculator:
    @staticmethod
    def calculate_spine_angle(shoulder, hip):
        """θ_torso (ec. 2.1): ángulo del vector espinal respecto a la VERTICAL.

        0° = erguido, 90° = horizontal. Se usa v = cadera - hombro para que en
        coordenadas de imagen (Y hacia abajo) Δy > 0 cuando la persona está de pie.
        `shoulder` y `hip` deben estar en el mismo espacio métrico (píxeles).
        """
        dx = float(hip[0] - shoulder[0])
        dy = float(hip[1] - shoulder[1])
        norm = math.hypot(dx, dy)
        if norm < 1e-9:
            return None
        return math.degrees(math.acos(max(-1.0, min(1.0, dy / norm))))

    @staticmethod
    def calculate_vertical_velocity(current_y, previous_y, delta_time):
        """V_y (ec. 2.2): diferencia finita hacia atrás. Positivo = descenso."""
        if delta_time <= 0:
            return 0.0
        return float((current_y - previous_y) / delta_time)

    @staticmethod
    def calculate_aspect_ratio(points):
        """R_aspecto (ec. 2.3) = ancho / alto de la caja delimitadora."""
        pts = np.asarray(points, dtype=float)
        if pts.ndim != 2 or len(pts) < 2:
            return None
        w = float(pts[:, 0].max() - pts[:, 0].min())
        h = float(pts[:, 1].max() - pts[:, 1].min())
        if w < 1e-6 and h < 1e-6:
            return None
        return w / max(h, 1e-6)
