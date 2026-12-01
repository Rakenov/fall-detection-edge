"""Preprocesamiento de pose (sección 2.1.3, RF-02 y RF-03).

- Descarta detecciones sin proporciones humanas (torso < min_torso_length).
- Normaliza la posición respecto a la pelvis (ec. 2.4-2.5).
- Reconstruye articulaciones ocluidas (c_i < umbral) por extrapolación lineal
  causal con la última velocidad conocida (versión en tiempo real de la ec. 2.6,
  que necesitaría un punto futuro t1).
- Entrega las variables θ_torso, V_y y R_aspecto ya calculadas.
"""
import math
from dataclasses import dataclass

import numpy as np

from .kinematics import KinematicCalculator

N_LANDMARKS = 33
L_SH, R_SH, L_HIP, R_HIP, L_KNEE, R_KNEE = 11, 12, 23, 24, 25, 26
KEY_JOINTS = (L_SH, R_SH, L_HIP, R_HIP)


def normalize_position(points, hip_center, frame_center):
    """Ec. 2.4-2.5: resta el desplazamiento global de la pelvis respecto al centro del cuadro."""
    shift = np.asarray(hip_center, dtype=float) - np.asarray(frame_center, dtype=float)
    return np.asarray(points, dtype=float) - shift


@dataclass
class FilteredPose:
    joints: np.ndarray          # (33, 2) en píxeles, ya suavizados
    available: np.ndarray       # (33,) bool: articulación utilizable
    reconstructed: np.ndarray   # (33,) bool: utilizable pero estimada (oclusión)
    theta_deg: float
    vy_norm: float              # velocidad vertical de cadera (alturas de cuadro / s)
    aspect_ratio: float | None
    torso_norm: float
    hip_speed_tl: float         # velocidad horizontal de cadera (torsos / s)
    thigh_ratio: float | None   # |Δy rodilla-cadera| / longitud de torso
    key_reconstructed: bool


class PoseFilter:
    def __init__(self, visibility_threshold=0.5, min_torso_length=0.08,
                 max_gap_frames=10, smoothing_alpha=0.6, velocity_beta=0.5,
                 max_dt=0.5):
        self.vis_thr = visibility_threshold
        self.min_torso = min_torso_length
        self.max_gap = int(max_gap_frames)
        self.alpha = smoothing_alpha
        self.beta = velocity_beta
        self.max_dt = max_dt
        self.reset()

    def reset(self):
        self._pos = np.zeros((N_LANDMARKS, 2))
        self._vel = np.zeros((N_LANDMARKS, 2))
        self._has = np.zeros(N_LANDMARKS, dtype=bool)
        self._gap = np.zeros(N_LANDMARKS, dtype=int)
        self._observed = np.zeros(N_LANDMARKS, dtype=bool)
        self._last_t = None

    def update(self, landmarks, width, height, t):
        """Procesa un cuadro. Devuelve FilteredPose o None si no hay pose humana válida."""
        dt = None
        if self._last_t is not None and t - self._last_t > 0:
            dt = min(t - self._last_t, self.max_dt)
        self._last_t = t

        for i in range(N_LANDMARKS):
            lm = landmarks[i] if (landmarks and i < len(landmarks)) else None
            vis = 0.0
            if lm is not None and lm.visibility is not None:
                vis = float(lm.visibility)

            if lm is not None and vis >= self.vis_thr:
                new = np.array([lm.x * width, lm.y * height], dtype=float)
                if self._has[i] and self._gap[i] <= self.max_gap:
                    smooth = self.alpha * new + (1.0 - self.alpha) * self._pos[i]
                    if dt:
                        v_inst = (smooth - self._pos[i]) / dt
                        self._vel[i] = self.beta * v_inst + (1.0 - self.beta) * self._vel[i]
                    self._pos[i] = smooth
                else:  # primera observación o reaparición tras pérdida larga
                    self._pos[i] = new
                    self._vel[i] = 0.0
                self._has[i] = True
                self._gap[i] = 0
                self._observed[i] = True
            else:
                self._observed[i] = False
                if self._has[i]:
                    self._gap[i] = min(self._gap[i] + 1, 10**6)
                    if self._gap[i] <= self.max_gap and dt:
                        self._pos[i] += self._vel[i] * dt
                        self._vel[i] *= 0.9

        available = self._has & (self._gap <= self.max_gap)
        if not all(available[k] for k in KEY_JOINTS):
            return None

        pos = self._pos
        shoulder = (pos[L_SH] + pos[R_SH]) / 2.0
        hip = (pos[L_HIP] + pos[R_HIP]) / 2.0
        d = hip - shoulder
        torso_px = float(np.hypot(d[0], d[1]))
        torso_norm = math.hypot(d[0] / width, d[1] / height)
        if torso_norm < self.min_torso or torso_px < 1e-6:
            return None

        theta = KinematicCalculator.calculate_spine_angle(shoulder, hip)
        if theta is None:
            return None

        hip_vel = (self._vel[L_HIP] + self._vel[R_HIP]) / 2.0
        vy_norm = float(hip_vel[1] / height)
        hip_speed_tl = float(abs(hip_vel[0]) / torso_px)

        rel = normalize_position(pos, hip, (width / 2.0, height / 2.0))
        aspect = KinematicCalculator.calculate_aspect_ratio(rel[available])

        ratios = []
        for h_i, k_i in ((L_HIP, L_KNEE), (R_HIP, R_KNEE)):
            if available[h_i] and available[k_i]:
                ratios.append(abs(pos[k_i][1] - pos[h_i][1]) / torso_px)
        thigh = float(np.mean(ratios)) if ratios else None

        reconstructed = available & ~self._observed
        return FilteredPose(
            joints=pos.copy(),
            available=available.copy(),
            reconstructed=reconstructed,
            theta_deg=float(theta),
            vy_norm=vy_norm,
            aspect_ratio=aspect,
            torso_norm=float(torso_norm),
            hip_speed_tl=hip_speed_tl,
            thigh_ratio=thigh,
            key_reconstructed=bool(any(not self._observed[k] for k in KEY_JOINTS)),
        )
