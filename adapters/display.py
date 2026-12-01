"""Ventana de depuración local (nunca se guarda ni transmite)."""
import cv2

POSE_CONNECTIONS = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24),
                    (23, 24), (23, 25), (25, 27), (24, 26), (26, 28)]
DRAW_JOINTS = (11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)


def _pt(joints, i):
    return int(joints[i][0]), int(joints[i][1])


def draw_skeleton(frame, pose):
    j, ok = pose.joints, pose.available
    for a, b in POSE_CONNECTIONS:
        if ok[a] and ok[b]:
            cv2.line(frame, _pt(j, a), _pt(j, b), (0, 255, 255), 2)
    for i in DRAW_JOINTS:
        if ok[i]:
            color = (0, 165, 255) if pose.reconstructed[i] else (0, 0, 255)  # naranja = estimada
            cv2.circle(frame, _pt(j, i), 4, color, -1)
            cv2.circle(frame, _pt(j, i), 6, (255, 255, 255), 1)


def draw_hud(frame, lines, color):
    for n, text in enumerate(lines):
        cv2.putText(frame, text, (20, 30 + 24 * n), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
