"""Poses sintéticas (coordenadas normalizadas MediaPipe) para pruebas."""
from dataclasses import dataclass

W, H = 640, 480


@dataclass
class LM:
    x: float = 0.0
    y: float = 0.0
    visibility: float = 0.0


STAND = {0: (0.5, 0.12), 11: (0.45, 0.25), 12: (0.55, 0.25), 23: (0.47, 0.55), 24: (0.53, 0.55),
         25: (0.47, 0.76), 26: (0.53, 0.76), 27: (0.47, 0.95), 28: (0.53, 0.95)}
SIT = {0: (0.5, 0.30), 11: (0.45, 0.43), 12: (0.55, 0.43), 23: (0.47, 0.73), 24: (0.53, 0.73),
       25: (0.70, 0.74), 26: (0.70, 0.75), 27: (0.70, 0.95), 28: (0.70, 0.95)}
LIE = {0: (0.20, 0.80), 11: (0.30, 0.78), 12: (0.30, 0.82), 23: (0.50, 0.78), 24: (0.50, 0.82),
       25: (0.65, 0.80), 26: (0.65, 0.80), 27: (0.80, 0.80), 28: (0.80, 0.80)}


def make_landmarks(pose: dict, dy=0.0, dx=0.0, vis=0.95, hide=()):
    lms = [LM() for _ in range(33)]
    for idx, (x, y) in pose.items():
        v = 0.0 if idx in hide else vis
        lms[idx] = LM(x + dx, y + dy, v)
    return lms


def blend(a: dict, b: dict, k: float):
    return {i: (a[i][0] + (b[i][0] - a[i][0]) * k, a[i][1] + (b[i][1] - a[i][1]) * k) for i in a}
