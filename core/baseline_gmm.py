"""Línea base clásica: sustracción de fondo GMM + FSM (método de De Miguel et al., 2017).

Diseño del experimento: el frente de percepción es distinto (silueta en vez de esqueleto),
pero la lógica de decisión es LA MISMA FSM con LOS MISMOS umbrales que el sistema propuesto.
Así, las diferencias de velocidad y exactitud se deben únicamente a la etapa de percepción.

Variables obtenidas de la silueta (mayor contorno en movimiento):
  - theta_deg : inclinación del eje mayor (momentos centrales) respecto a la vertical
  - vy_norm   : velocidad vertical del centroide (alturas de cuadro / s)
  - aspect    : ancho / alto de la caja delimitadora
"""
import math

import cv2
import numpy as np

from .fsm_fall import FallStateMachine, Features, FsmConfig, FsmOutput


class GmmFrontEnd:
    def __init__(self, history=500, var_threshold=16.0, min_area_frac=0.01,
                 warmup_frames=30, scale=1.0, learning_rate=0.002, alpha=0.6, beta=0.5):
        self.mog = cv2.createBackgroundSubtractorMOG2(
            history=history, varThreshold=var_threshold, detectShadows=True)
        self.min_area_frac = min_area_frac
        self.warmup = warmup_frames
        self.scale = scale
        # Tasa fija y baja (~1/history): con la automática, un sujeto inmóvil se absorbe
        # al fondo en pocos cuadros y desaparece de la silueta.
        self.lr = learning_rate
        self.alpha, self.beta = alpha, beta
        self._k_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        self._k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        self._frames = 0
        self._cy = None
        self._vy = 0.0
        self._last_t = None

    def update(self, frame_bgr, t):
        """Devuelve Features o None si no hay silueta válida."""
        if self.scale != 1.0:
            frame_bgr = cv2.resize(frame_bgr, None, fx=self.scale, fy=self.scale,
                                   interpolation=cv2.INTER_AREA)
        h, w = frame_bgr.shape[:2]
        gray = cv2.GaussianBlur(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        fg = self.mog.apply(gray, learningRate=self.lr)
        self._frames += 1
        if self._frames <= self.warmup:           # aprendizaje inicial del fondo
            return None

        _, fg = cv2.threshold(fg, 200, 255, cv2.THRESH_BINARY)   # descarta sombras (valor 127)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, self._k_open)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, self._k_close)
        contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            self._cy = None
            return None
        c = max(contours, key=cv2.contourArea)
        if cv2.contourArea(c) < self.min_area_frac * h * w:
            self._cy = None
            return None

        m = cv2.moments(c)
        if m["m00"] < 1e-6:
            return None
        cy = m["m01"] / m["m00"]
        alpha_axis = 0.5 * math.atan2(2.0 * m["mu11"], m["mu20"] - m["mu02"])
        theta = 90.0 - abs(math.degrees(alpha_axis))   # 0° vertical, 90° horizontal
        _, _, bw, bh = cv2.boundingRect(c)
        aspect = bw / max(bh, 1)

        dt = None if self._last_t is None or t <= self._last_t else min(t - self._last_t, 0.5)
        self._last_t = t
        if self._cy is None:
            self._cy, self._vy = cy, 0.0
        else:
            smooth = self.alpha * cy + (1 - self.alpha) * self._cy
            if dt:
                self._vy = self.beta * ((smooth - self._cy) / dt) + (1 - self.beta) * self._vy
            self._cy = smooth
        return Features(theta_deg=theta, vy_norm=self._vy / h, aspect_ratio=aspect)


class GmmDetectionPipeline:
    def __init__(self, fsm_config: FsmConfig | None = None, **front_kwargs):
        self.front = GmmFrontEnd(**front_kwargs)
        self.fsm = FallStateMachine(fsm_config)

    def process(self, frame_bgr, t) -> FsmOutput:
        return self.fsm.process(self.front.update(frame_bgr, t), t)
