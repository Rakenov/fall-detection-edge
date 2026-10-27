import cv2
import mediapipe as mp


class CameraInput:
    def __init__(self, camera_index=0, detection_conf=0.5, tracking_conf=0.5):
        self.cap = cv2.VideoCapture(camera_index)
        self.pose = mp.solutions.pose.Pose(
            static_image_mode=False,
            model_complexity=1,
            smooth_landmarks=True,
            min_detection_confidence=detection_conf,
            min_tracking_confidence=tracking_conf,
        )

    def read_frame(self):
        ok, frame = self.cap.read()
        if not ok:
            return None
        return frame

    def detect_pose(self, frame):
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.pose.process(rgb)

        if not results.pose_landmarks:
            return {}

        landmarks = results.pose_landmarks.landmark
        labels = [
            "nose",
            "left_eye_inner",
            "left_eye",
            "left_eye_outer",
            "right_eye_inner",
            "right_eye",
            "right_eye_outer",
            "left_ear",
            "right_ear",
            "mouth_left",
            "mouth_right",
            "left_shoulder",
            "right_shoulder",
            "left_elbow",
            "right_elbow",
            "left_wrist",
            "right_wrist",
            "left_pinky",
            "right_pinky",
            "left_index",
            "right_index",
            "left_thumb",
            "right_thumb",
            "left_hip",
            "right_hip",
            "left_knee",
            "right_knee",
            "left_ankle",
            "right_ankle",
            "left_heel",
            "right_heel",
            "left_foot_index",
            "right_foot_index",
        ]

        body = {}
        for idx, label in enumerate(labels):
            if idx < len(landmarks):
                lm = landmarks[idx]
                body[label] = {
                    "x": lm.x,
                    "y": lm.y,
                    "z": lm.z,
                    "visibility": getattr(lm, "visibility", 0.0),
                }

        return body

    def release(self):
        self.cap.release()
        cv2.destroyAllWindows()
