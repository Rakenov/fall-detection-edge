from helpers import H, LIE, SIT, STAND, W, blend, make_landmarks
from core.config import Settings
from core.fsm_fall import SystemState as S
from core.pipeline import DetectionPipeline

FPS = 15
DT = 1 / FPS


def simulate(seconds_lying, stand_after=0.0):
    pipe = DetectionPipeline.from_settings(Settings.from_dict({}))
    t, events, states = 0.0, [], []
    seq = [make_landmarks(STAND)] * 10
    seq += [make_landmarks(blend(STAND, LIE, k / 5)) for k in range(1, 6)]
    seq += [make_landmarks(LIE)] * int(seconds_lying * FPS)
    seq += [make_landmarks(STAND)] * int(stand_after * FPS)
    for lms in seq:
        r = pipe.process(lms, W, H, t)
        states.append(r.fsm.state)
        if r.fsm.alarm:
            events.append(("alarm", t))
        if r.fsm.recovered:
            events.append(("recovered", t))
        if r.fsm.cancelled:
            events.append(("cancelled", t))
        t += DT
    return events, states


def test_fall_then_stays_down_raises_alarm():
    events, states = simulate(seconds_lying=8)
    assert [e[0] for e in events] == ["alarm"]
    assert S.DESCENSO in states and S.IMPACTO in states and S.INMOVILIDAD in states


def test_fall_then_recovers_after_alarm():
    events, _ = simulate(seconds_lying=7, stand_after=2)
    assert [e[0] for e in events] == ["alarm", "recovered"]


def test_fall_then_gets_up_early_no_alarm():
    events, _ = simulate(seconds_lying=2, stand_after=2)
    assert [e[0] for e in events] == ["cancelled"]


def test_normal_walking_never_triggers():
    pipe = DetectionPipeline.from_settings(Settings.from_dict({}))
    for i in range(300):
        r = pipe.process(make_landmarks(STAND, dx=0.001 * (i % 20)), W, H, i * DT)
        assert r.fsm.state is S.NORMAL


def test_fast_sitting_never_triggers_alarm():
    pipe = DetectionPipeline.from_settings(Settings.from_dict({}))
    seq = [make_landmarks(STAND)] * 10
    seq += [make_landmarks(blend(STAND, SIT, k / 4)) for k in range(1, 5)]   # sentarse en ~0,27 s
    seq += [make_landmarks(SIT)] * (15 * 10)
    for i, lms in enumerate(seq):
        r = pipe.process(lms, W, H, i * DT)
        assert not r.fsm.alarm
    assert r.fsm.state is S.NORMAL
