import numpy as np
from helpers import H, LIE, SIT, STAND, W, blend, make_landmarks
from core.pose_filter import PoseFilter, normalize_position

DT = 1 / 15


def test_standing_pose_features():
    pf = PoseFilter()
    pose = None
    for i in range(5):
        pose = pf.update(make_landmarks(STAND), W, H, i * DT)
    assert pose is not None
    assert pose.theta_deg < 1.0
    assert pose.aspect_ratio < 1.0
    assert abs(pose.vy_norm) < 0.05


def test_lying_pose_features():
    pf = PoseFilter()
    pose = None
    for i in range(5):
        pose = pf.update(make_landmarks(LIE), W, H, i * DT)
    assert 85 <= pose.theta_deg <= 95
    assert pose.aspect_ratio > 1.0


def test_vertical_velocity_detected_on_drop():
    pf = PoseFilter()
    for i in range(3):
        pf.update(make_landmarks(STAND), W, H, i * DT)
    pose = None
    for j in range(8):
        pose = pf.update(make_landmarks(STAND, dy=0.05 * (j + 1)), W, H, (3 + j) * DT)
    assert pose.vy_norm > 0.5


def test_ghost_with_tiny_torso_is_rejected():
    ghost = {11: (0.50, 0.50), 12: (0.51, 0.50), 23: (0.50, 0.52), 24: (0.51, 0.52)}
    pf = PoseFilter()
    assert pf.update(make_landmarks(ghost), W, H, 0.0) is None


def test_low_visibility_without_history_is_rejected():
    pf = PoseFilter()
    assert pf.update(make_landmarks(STAND, vis=0.3), W, H, 0.0) is None


def test_occlusion_is_reconstructed_then_lost():
    pf = PoseFilter(max_gap_frames=10)
    for i in range(5):
        pf.update(make_landmarks(STAND), W, H, i * DT)
    hidden = make_landmarks(STAND, hide=(11, 12))       # hombros ocluidos
    pose = pf.update(hidden, W, H, 5 * DT)
    assert pose is not None and pose.key_reconstructed
    assert pose.reconstructed[11] and pose.reconstructed[12]
    last = pose
    for k in range(6, 20):
        last = pf.update(hidden, W, H, k * DT)
    assert last is None                                 # supera max_gap


def test_normalize_position_centers_hip():
    pts = np.array([[100.0, 100.0], [200.0, 300.0]])
    rel = normalize_position(pts, hip_center=(150, 200), frame_center=(320, 240))
    assert np.allclose(rel[0], [270, 140]) and np.allclose(rel[1], [370, 340])


def test_sit_vs_stand_thigh_ratio():
    pf = PoseFilter()
    for i in range(3):
        stand = pf.update(make_landmarks(STAND), W, H, i * DT)
    pf2 = PoseFilter()
    for i in range(3):
        sit = pf2.update(make_landmarks(SIT), W, H, i * DT)
    assert stand.thigh_ratio > 0.5 > sit.thigh_ratio
