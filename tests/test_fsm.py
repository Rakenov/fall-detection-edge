from core.fsm_fall import FallStateMachine, Features, FsmConfig, SystemState as S

DT = 1 / 15
UP = Features(5.0, 0.0, 0.3)
FALLING = Features(40.0, 0.9, 0.6)
LYING = Features(88.0, 0.0, 3.0)


def run(fsm, feats, t0, seconds):
    outs, t = [], t0
    for _ in range(int(seconds / DT)):
        outs.append(fsm.process(feats, t))
        t += DT
    return outs, t


def test_normal_stays_normal():
    fsm = FallStateMachine()
    outs, _ = run(fsm, UP, 0, 3)
    assert all(o.state is S.NORMAL for o in outs)


def test_full_fall_triggers_alarm_after_window():
    fsm = FallStateMachine()
    t = 0.0
    assert fsm.process(FALLING, t).state is S.DESCENSO
    t += DT
    assert fsm.process(LYING, t).state is S.IMPACTO
    t += DT
    assert fsm.process(LYING, t).state is S.INMOVILIDAD
    outs, _ = run(fsm, LYING, t + DT, 6)
    alarms = [o for o in outs if o.alarm]
    assert len(alarms) == 1                      # una sola vez
    assert 4.9 <= alarms[0].immobility_sec <= 5.3
    assert outs[-1].state is S.ALARMA


def test_standing_up_before_window_cancels_silently():
    fsm = FallStateMachine()
    fsm.process(FALLING, 0.0)
    fsm.process(LYING, DT)
    fsm.process(LYING, 2 * DT)
    outs, t = run(fsm, LYING, 3 * DT, 2.0)
    outs2, _ = run(fsm, UP, t, 1.0)
    assert any(o.cancelled for o in outs2)
    assert not any(o.alarm for o in outs + outs2)
    assert outs2[-1].state is S.NORMAL


def test_controlled_sitting_times_out_to_normal():
    fsm = FallStateMachine()
    fsm.process(Features(10.0, 0.8, 0.4), 0.0)       # Vy alto -> DESCENSO
    assert fsm.state is S.DESCENSO
    outs, _ = run(fsm, Features(10.0, 0.0, 0.4), DT, 3.0)  # nunca θ>60
    assert outs[-1].state is S.NORMAL
    assert not any(o.alarm for o in outs)


def test_recovery_after_alarm_emits_resolved_once():
    fsm = FallStateMachine()
    fsm.process(FALLING, 0.0)
    _, t = run(fsm, LYING, DT, 6.5)
    assert fsm.state is S.ALARMA
    outs, _ = run(fsm, UP, t, 1.0)
    assert sum(o.recovered for o in outs) == 1
    assert outs[-1].state is S.NORMAL


def test_pose_lost_keeps_timer_failsafe():
    """RN-3: perder la pose mientras está en el suelo no reinicia el temporizador."""
    fsm = FallStateMachine()
    fsm.process(FALLING, 0.0)
    fsm.process(LYING, DT)
    fsm.process(LYING, 2 * DT)
    outs, _ = run(fsm, None, 3 * DT, 6.0)
    assert any(o.alarm for o in outs)


def test_partial_recovery_frames_not_enough():
    cfg = FsmConfig(recovery_frames=5)
    fsm = FallStateMachine(cfg)
    fsm.process(FALLING, 0.0)
    fsm.process(LYING, DT)
    fsm.process(LYING, 2 * DT)
    for i in range(3):
        fsm.process(UP, (3 + i) * DT)
    assert fsm.state is S.INMOVILIDAD
    fsm.process(LYING, 6 * DT)          # recaída: el contador se reinicia
    assert fsm.recovery_count == 0
