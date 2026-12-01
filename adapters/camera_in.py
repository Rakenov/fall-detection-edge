"""Adaptador de captura + inferencia de pose (RF-01, RF-02, RNF-01, RNF-08).

Cero-Disco: los cuadros viven solo en RAM; rgb/mp_image se destruyen tras la inferencia.
Soporta webcam/archivo (OpenCV) y cámara CSI de Raspberry Pi (picamera2).
"""
import logging
import math
import os
import time
import urllib.request
from dataclasses import dataclass

import cv2
import mediapipe as mp
import numpy as np

log = logging.getLogger(__name__)

BaseOptions = mp.tasks.BaseOptions
PoseLandmarker = mp.tasks.vision.PoseLandmarker
PoseLandmarkerOptions = mp.tasks.vision.PoseLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
             "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task")
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config",
                          "pose_landmarker_lite.task")


@dataclass
class FrameResult:
    ok: bool
    landmarks: list | None
    frame: np.ndarray | None
    timestamp_s: float


class CameraInputAdapter:
    def __init__(self, source=0, use_picamera=False, width=640, height=480, fps=15,
                 min_detection_confidence=0.75, min_presence_confidence=0.75,
                 min_tracking_confidence=0.7, low_light_enhance=True,
                 low_light_threshold=70.0):
        self.source = source
        self.use_picamera = use_picamera
        self.is_live = use_picamera or isinstance(source, int)
        self.width, self.height, self.fps = width, height, fps
        self.low_light_enhance = low_light_enhance
        self.low_light_threshold = low_light_threshold

        self.cap = None
        self._picam = None
        self.video_fps = 25.0
        self._frame_idx = 0
        self._t0 = time.monotonic()
        self._last_ts_ms = -1
        self._open_capture()

        if not os.path.exists(MODEL_PATH):
            log.info("Descargando modelo MediaPipe pose_landmarker_lite (~9 MB)...")
            os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
            urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)

        options = PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=MODEL_PATH),
            running_mode=VisionRunningMode.VIDEO,   # habilita el seguimiento temporal
            num_poses=1,
            min_pose_detection_confidence=min_detection_confidence,
            min_pose_presence_confidence=min_presence_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.detector = PoseLandmarker.create_from_options(options)

        self._gamma_lut = np.array([((i / 255.0) ** 0.6) * 255 for i in range(256)],
                                   dtype=np.uint8)
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

    # ---------------------------------------------------------------- captura
    def _open_capture(self):
        if self.use_picamera:
            from picamera2 import Picamera2  # instalar con: sudo apt install python3-picamera2
            self._picam = Picamera2()
            cfg = self._picam.create_video_configuration(
                main={"size": (self.width, self.height), "format": "RGB888"})
            self._picam.configure(cfg)
            self._picam.start()
            return
        self.cap = cv2.VideoCapture(self.source)
        if not self.cap.isOpened():
            msg = f"No se pudo abrir la fuente de video: {self.source}"
            if not self.is_live:
                raise RuntimeError(msg)
            log.error(msg)
            return
        if self.is_live:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            self.cap.set(cv2.CAP_PROP_FPS, self.fps)
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)   # evita latencia por búfer acumulado
        else:
            fps = float(self.cap.get(cv2.CAP_PROP_FPS))
            self.video_fps = fps if (math.isfinite(fps) and fps > 0) else 25.0

    def _close_capture(self):
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        if self._picam is not None:
            try:
                self._picam.stop()
                self._picam.close()
            finally:
                self._picam = None

    def reopen(self):
        """Reabre la cámara tras una desconexión (RF-12)."""
        log.warning("Reabriendo la fuente de video...")
        self._close_capture()
        self._open_capture()

    # -------------------------------------------------------------- inferencia
    def _enhance(self, bgr):
        """RNF-08: realce de bajo costo (gamma + CLAHE) solo si la escena es oscura."""
        if not self.low_light_enhance:
            return bgr
        mean = cv2.mean(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY))[0]
        if mean >= self.low_light_threshold:
            return bgr
        bgr = cv2.LUT(bgr, self._gamma_lut)
        l, a, b = cv2.split(cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB))
        return cv2.cvtColor(cv2.merge((self._clahe.apply(l), a, b)), cv2.COLOR_LAB2BGR)

    def _timestamp(self):
        if self.is_live:
            return time.monotonic() - self._t0
        ts = self._frame_idx / self.video_fps
        self._frame_idx += 1
        return ts

    def read(self) -> FrameResult:
        if self.use_picamera:
            frame = self._picam.capture_array() if self._picam is not None else None
            ok = frame is not None
        elif self.cap is not None:
            ok, frame = self.cap.read()
        else:
            ok, frame = False, None
        if not ok or frame is None:
            return FrameResult(False, None, None, time.monotonic() - self._t0)

        ts = self._timestamp()
        infer = self._enhance(frame)
        rgb = cv2.cvtColor(infer, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts_ms = max(int(ts * 1000), self._last_ts_ms + 1)   # debe ser estrictamente creciente
        self._last_ts_ms = ts_ms
        result = self.detector.detect_for_video(mp_image, ts_ms)
        del rgb, mp_image, infer                            # Cero-Disco: se libera de inmediato

        landmarks = result.pose_landmarks[0] if result.pose_landmarks else None
        return FrameResult(True, landmarks, frame, ts)

    def release(self):
        self._close_capture()
        try:
            self.detector.close()
        except Exception:
            pass
