import json

from helpers import H, LIE, SIT, STAND, W, make_landmarks
from core.fsm_fall import SystemState as S
from core.payload import build_fall_payload, format_telegram_message
from core.pose_filter import PoseFilter
from core.posture import Posture, classify_posture

DT = 1 / 15


def pose_of(kind, dx_per_frame=0.0, frames=6):
    pf, p = PoseFilter(), None
    for i in range(frames):
        p = pf.update(make_landmarks(kind, dx=dx_per_frame * i), W, H, i * DT)
    return p


def test_posture_classification():
    assert classify_posture(pose_of(STAND), S.NORMAL) is Posture.DE_PIE
    assert classify_posture(pose_of(SIT), S.NORMAL) is Posture.SENTADO
    assert classify_posture(pose_of(LIE), S.INMOVILIDAD) is Posture.TENDIDO
    assert classify_posture(pose_of(STAND, dx_per_frame=0.02), S.NORMAL) is Posture.CAMINANDO
    assert classify_posture(None, S.NORMAL) is Posture.INDETERMINADO
    assert classify_posture(pose_of(STAND), S.DESCENSO) is Posture.CAYENDO


def test_payload_fields_and_confidence():
    data = json.loads(build_fall_payload("nodo-1", "FALL_DETECTED", "CRITICAL", 5.04,
                                         angle_deg=90.0, location="Dormitorio", event_id="ab12"))
    for key in ("device_id", "timestamp", "event_type", "confidence", "status",
                "fsm_immobility_time_sec"):
        assert key in data
    assert data["confidence"] == 1.0 and data["fsm_immobility_time_sec"] == 5.0
    assert data["location"] == "Dormitorio"


def test_telegram_message_has_time_place_and_escapes_html():
    data = json.loads(build_fall_payload("nodo_<1>", "FALL_DETECTED", "CRITICAL", 5.0,
                                         location="Sala & Comedor"))
    msg = format_telegram_message(data)
    assert "Hora" in msg and "Sala &amp; Comedor" in msg and "nodo_&lt;1&gt;" in msg
    assert format_telegram_message({"event_type": "CAREGIVER_RESPONSE"}) is None
