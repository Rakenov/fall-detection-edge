import configparser
import time

import cv2

from adapters.camera_in import CameraInput
from adapters.mqtt_out import MqttPublisher
from core.fsm_fall import FallStateMachine
from core.kinematics import detect_fall_risk


def load_config(path="config/settings.ini"):
    config = configparser.ConfigParser()
    config.read(path)
    return config


def main():
    cfg = load_config()

    app_cfg = cfg["app"]
    mqtt_cfg = cfg["mqtt"]
    pose_cfg = cfg["pose"]

    camera = CameraInput(
        camera_index=int(app_cfg["camera_index"]),
        detection_conf=float(pose_cfg["min_detection_confidence"]),
        tracking_conf=float(pose_cfg["min_tracking_confidence"]),
    )

    mqtt = MqttPublisher(
        broker=mqtt_cfg["broker"],
        port=int(mqtt_cfg["port"]),
        topic=mqtt_cfg["topic"],
        client_id=mqtt_cfg["client_id"],
        username=mqtt_cfg.get("username", None) or None,
        password=mqtt_cfg.get("password", None) or None,
    )

    mqtt.connect()

    state_machine = FallStateMachine(
        alert_threshold=float(app_cfg["alert_threshold"]),
        emergency_threshold=float(app_cfg["emergency_threshold"]),
        alert_timeout_seconds=float(app_cfg["alert_timeout_seconds"]),
        emergency_timeout_seconds=float(app_cfg["emergency_timeout_seconds"]),
    )

    fps = int(app_cfg["fps"])
    frame_interval = 1.0 / fps
    last_time = time.time()

    while True:
        frame = camera.read_frame()
        if frame is None:
            break

        landmarks = camera.detect_pose(frame)
        risk_score, angles = detect_fall_risk(landmarks)
        state = state_machine.update(risk_score)

        payload = {
            "timestamp": time.time(),
            "state": state.value,
            "risk_score": risk_score,
            "angles": angles,
            "landmarks_detected": bool(landmarks),
        }
        mqtt.publish_event(payload)

        cv2.putText(
            frame,
            f"State: {state.value}",
            (20, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 0),
            2,
        )
        cv2.putText(
            frame,
            f"Risk: {risk_score:.2f}",
            (20, 60),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 255, 255),
            2,
        )
        cv2.imshow("Fall Detection Edge", frame)

        elapsed = time.time() - last_time
        if elapsed < frame_interval:
            time.sleep(frame_interval - elapsed)
        last_time = time.time()

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    mqtt.disconnect()
    camera.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
