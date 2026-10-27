from math import atan2, degrees, sqrt


def point_distance(a, b):
    return sqrt((a["x"] - b["x"]) ** 2 + (a["y"] - b["y"]) ** 2)


def angle_between_vectors(v1, v2):
    dot = v1[0] * v2[0] + v1[1] * v2[1]
    mag = (
        sqrt(v1[0] ** 2 + v1[1] ** 2)
        * sqrt(v2[0] ** 2 + v2[1] ** 2)
    )
    if mag == 0:
        return 0.0
    cosine = max(-1.0, min(1.0, dot / mag))
    return degrees(atan2((v1[0] * v2[1] - v1[1] * v2[0]), dot))


def angle_from_three_points(p1, p2, p3):
    v1 = (p1["x"] - p2["x"], p1["y"] - p2["y"])
    v2 = (p3["x"] - p2["x"], p3["y"] - p2["y"])
    return angle_between_vectors(v1, v2)


def compute_body_angles(landmarks):
    if not landmarks:
        return {}

    needed = {
        "nose": landmarks.get("nose"),
        "left_shoulder": landmarks.get("left_shoulder"),
        "right_shoulder": landmarks.get("right_shoulder"),
        "left_hip": landmarks.get("left_hip"),
        "right_hip": landmarks.get("right_hip"),
        "left_knee": landmarks.get("left_knee"),
        "right_knee": landmarks.get("right_knee"),
        "left_ankle": landmarks.get("left_ankle"),
        "right_ankle": landmarks.get("right_ankle"),
    }

    if any(v is None for v in needed.values()):
        return {}

    return {
        "body_tilt": angle_from_three_points(
            needed["nose"], needed["left_hip"], needed["right_hip"]
        ),
        "left_leg": angle_from_three_points(
            needed["left_hip"], needed["left_knee"], needed["left_ankle"]
        ),
        "right_leg": angle_from_three_points(
            needed["right_hip"], needed["right_knee"], needed["right_ankle"]
        ),
        "left_arm": angle_from_three_points(
            needed["left_shoulder"], needed["left_hip"], needed["left_knee"]
        ),
        "right_arm": angle_from_three_points(
            needed["right_shoulder"], needed["right_hip"], needed["right_knee"]
        ),
    }


def detect_fall_risk(landmarks):
    if not landmarks:
        return 0.0, {}

    angles = compute_body_angles(landmarks)
    if not angles:
        return 0.0, {}

    body_tilt = abs(angles.get("body_tilt", 0.0))
    left_leg = abs(angles.get("left_leg", 90.0))
    right_leg = abs(angles.get("right_leg", 90.0))
    left_arm = abs(angles.get("left_arm", 90.0))
    right_arm = abs(angles.get("right_arm", 90.0))

    horizontal_risk = max(0.0, (90.0 - min(body_tilt, 90.0)) / 90.0)
    leg_risk = max(0.0, (90.0 - min(left_leg, right_leg, 90.0)) / 90.0)
    arm_risk = max(0.0, (90.0 - min(left_arm, right_arm, 90.0)) / 90.0)

    risk_score = min(1.0, 0.55 * horizontal_risk + 0.25 * leg_risk + 0.20 * arm_risk)
    return round(risk_score, 4), angles
