from core.kinematics import KinematicCalculator as K


def test_spine_angle_upright_is_zero():
    assert abs(K.calculate_spine_angle((100, 100), (100, 300))) < 1e-6


def test_spine_angle_horizontal_is_ninety():
    assert abs(K.calculate_spine_angle((100, 300), (300, 300)) - 90.0) < 1e-6


def test_spine_angle_45():
    assert abs(K.calculate_spine_angle((0, 0), (100, 100)) - 45.0) < 1e-6


def test_spine_angle_degenerate():
    assert K.calculate_spine_angle((5, 5), (5, 5)) is None


def test_vertical_velocity():
    assert abs(K.calculate_vertical_velocity(0.8, 0.5, 0.5) - 0.6) < 1e-9
    assert K.calculate_vertical_velocity(0.8, 0.5, 0.0) == 0.0


def test_aspect_ratio():
    assert K.calculate_aspect_ratio([(0, 0), (100, 50)]) == 2.0
    assert K.calculate_aspect_ratio([(0, 0), (50, 100)]) == 0.5
    assert K.calculate_aspect_ratio([(1, 1)]) is None
