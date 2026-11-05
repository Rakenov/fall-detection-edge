import os
import urllib.request
import cv2
import mediapipe as mp

# Importación directa desde mediapipe.tasks
BaseOptions = mp.tasks.BaseOptions
PoseLandmarker = mp.tasks.vision.PoseLandmarker
PoseLandmarkerOptions = mp.tasks.vision.PoseLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "pose_landmarker_lite.task")

class CameraInputAdapter:
    def __init__(self, source=0, model_complexity=0):
        """
        source: 0 para webcam o ruta a video (ej. 'data/chute01/cam1.avi')
        model_complexity: Se mantiene por compatibilidad hacia atrás
        """
        self.source = source
        self.cap = cv2.VideoCapture(self.source)

        # Descarga del modelo pose_landmarker_lite (~9 MB) si no existe
        if not os.path.exists(MODEL_PATH):
            print("[*] Descargando modelo ligero MediaPipe Pose (~9 MB)...")
            os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
            urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
            print("[*] Modelo descargado exitosamente.")

        # Opciones del detector de pose
        options = PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=MODEL_PATH),
            running_mode=VisionRunningMode.IMAGE,
            num_poses=1,
            min_pose_detection_confidence=0.75,
            min_pose_presence_confidence=0.75,
            min_tracking_confidence=0.7
        )
        self.detector = PoseLandmarker.create_from_options(options)

    def get_frame_landmarks(self):
        """
        Lee el cuadro, extrae las articulaciones y descarta el buffer en RAM (Privacidad Cero-Disco).
        """
        ret, frame = self.cap.read()
        if not ret:
            return False, None, None

        # Conversión a formato MediaPipe Image
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        # Inferencia local en CPU
        detection_result = self.detector.detect(mp_image)

        # Liberación inmediata de memoria volátil
        del rgb_frame
        del mp_image

        landmarks = None
        if detection_result.pose_landmarks and len(detection_result.pose_landmarks) > 0:
            landmarks = detection_result.pose_landmarks[0]

        return True, landmarks, frame

    def release(self):
        self.cap.release()